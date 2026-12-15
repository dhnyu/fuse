# Orchestration only; supplementary research has no maintenance/training deps.
dp_target_run <- function(stage) {
  cfg <- yaml::read_yaml("config/downstream_prediction.yml")
  log <- file.path(cfg$output_root, "logs", paste0("target_", stage, ".log"))
  status <- system2(Sys.which("python"), c("scripts/run_downstream_prediction.py", stage), stdout = log, stderr = log, env = c("OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "BLIS_NUM_THREADS=1", "PYTHONPATH=python"))
  if (status != 0L) stop("Downstream stage failed: ", stage, "; see ", log)
  p <- file.path(cfg$output_root, "manifest", paste0(stage, ".json"))
  stopifnot(file.exists(p))
  m <- jsonlite::read_json(p, simplifyVector = TRUE)
  if (is.data.frame(m$files)) for (i in seq_len(nrow(m$files))) stopifnot(file.exists(m$files$path[i]), digest::digest(file = m$files$path[i], algo = "sha256") == m$files$sha256[i])
  c(p, if (is.data.frame(m$files)) m$files$path else character())
}
