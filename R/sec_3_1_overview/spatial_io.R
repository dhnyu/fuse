# §3.1. Source geometry and raster I/O.
`%||%` <- function(x, y) if (is.null(x) || !length(x)) y else x

assert_positive_integer <- function(value, label) {
  integer <- suppressWarnings(as.integer(value))
  if (length(value) != 1L || is.na(integer) ||
    !identical(as.character(integer), as.character(value)) || integer < 1L) {
    stop(label, " must be a positive integer", call. = FALSE)
  }
  integer
}

kst_now <- function() {
  format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z", tz = "Asia/Seoul")
}

native_thread_environment_variables <- function() {
  c(
    "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS",
    "GDAL_NUM_THREADS", "ARROW_NUM_THREADS"
  )
}

canonical_json <- function(value) {
  jsonlite::toJSON(value, auto_unbox = TRUE, null = "null", digits = NA, pretty = FALSE)
}

canonical_sha256 <- function(value) {
  digest::digest(canonical_json(value), algo = "sha256", serialize = FALSE)
}

research_python_executable <- function() {
  rscript <- Sys.which("Rscript")
  adjacent <- if (nzchar(rscript)) file.path(dirname(normalizePath(rscript)), "python") else ""
  candidates <- c(file.path(dirname(dirname(R.home())), "bin", "python"), adjacent, Sys.which("python"))
  candidates <- candidates[nzchar(candidates) & file.exists(candidates)]
  if (!length(candidates)) stop("Python executable is unavailable", call. = FALSE)
  normalizePath(candidates[[1L]], mustWork = TRUE)
}

short_hash_id <- function(prefix, value, characters = 24L) {
  paste0(prefix, substr(canonical_sha256(value), 1L, as.integer(characters)))
}

write_json_file <- function(value, path) {
  jsonlite::write_json(
    value, path,
    auto_unbox = TRUE, pretty = TRUE, null = "null", digits = NA
  )
  path
}

quote_command <- function(command, args = character()) {
  paste(c(shQuote(command), vapply(args, shQuote, character(1L))), collapse = " ")
}

run_command <- function(command, args = character(), env = character(), capture = FALSE) {
  cat(sprintf("[%s] RUN %s\n", kst_now(), quote_command(command, args)))
  started <- Sys.time()
  safe_args <- vapply(args, shQuote, character(1L))
  output <- if (capture) {
    system2(command, args = safe_args, env = env, stdout = TRUE, stderr = TRUE)
  } else {
    system2(command, args = safe_args, env = env, stdout = "", stderr = "")
  }
  status <- if (capture) attr(output, "status") %||% 0L else output
  elapsed <- as.numeric(difftime(Sys.time(), started, units = "secs"))
  cat(sprintf("[%s] EXIT status=%d elapsed_sec=%.3f command=%s\n", kst_now(), status, elapsed, command))
  if (!identical(as.integer(status), 0L)) {
    detail <- if (capture) paste(output, collapse = "\n") else ""
    stop("Command failed: ", quote_command(command, args), "\n", detail, call. = FALSE)
  }
  if (capture) output else invisible(list(status = 0L, elapsed_sec = elapsed))
}

sha256_file <- function(path) {
  output <- run_command("sha256sum", path, capture = TRUE)
  strsplit(output[[1L]], "[[:space:]]+")[[1L]][[1L]]
}
