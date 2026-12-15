# Computational helpers only: unchanged per-feature GEOS/PROJ operations.
dp_runtime_time <- function(label, expr, out) {
  t <- proc.time()
  value <- force(expr)
  dt <- proc.time() - t
  dir.create(file.path(out, "qc/runtime"), recursive = TRUE, showWarnings = FALSE)
  dp_json(list(operation = label, elapsed = unname(dt[3]), cpu = unname(sum(dt[c(1, 2, 4, 5)])), time = as.character(Sys.time())), file.path(out, "qc/runtime", paste0(label, ".json")))
  value
}
dp_prepare_parcels <- function(p, crs, workers = 24L) {
  chunks <- split(seq_len(nrow(p)), ceiling(seq_len(nrow(p)) / 1000L))
  one <- function(ix) {
    data.table::setDTthreads(1L)
    q <- p[ix, ]
    bad <- !sf::st_is_valid(q)
    stopifnot(!anyNA(bad))
    if (any(bad)) sf::st_geometry(q)[bad] <- sf::st_geometry(sf::st_make_valid(q[bad, ]))
    q <- sf::st_transform(q, crs)
    stopifnot(all(sf::st_is_valid(q)))
    q$source_area <- as.numeric(sf::st_area(q))
    list(data = q, invalid = sum(bad))
  }
  pieces <- parallel::mclapply(chunks, one, mc.cores = workers, mc.preschedule = FALSE)
  stopifnot(!any(vapply(pieces, inherits, logical(1), "try-error")))
  list(data = do.call(rbind, lapply(pieces, `[[`, "data")), invalid = sum(vapply(pieces, `[[`, integer(1), "invalid")))
}
