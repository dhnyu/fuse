# Independent, versioned descriptor-only targets graph. No historical source
# registry changes and no S10/S11/S12 producer or scientific targets imported.
geoext_root <- function() {
  root <- Sys.getenv("FUSE_GEOEXT_ROOT")
  if (!nzchar(root) || !startsWith(root, "/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/geoext_v1/staging/"))
    stop("Set FUSE_GEOEXT_ROOT to the new versioned staging run")
  root
}
geoext_source_paths <- function() c("config/geoext_v1.json", "R/geoext_descriptors.R", "scripts/geoext_worker.R",
  "python/geoext_io.py", "python/geoext_raster.py", "python/geoext_stage1.py", "python/geoext_verify.py",
  "scripts/geoext_phase_a.py", "tests/testthat/test-geoext-descriptors.R", "tests/test_geoext_stage1.py",
  "_targets_geoext.R", "targets/geoext_v1.R", "R/geoext_orchestration.R")
geoext_contract_files <- function() {
  root <- geoext_root()
  files <- file.path(root,c("contract.json","contract_freeze.json","phase_a.json","baseline.json"))
  stopifnot(all(file.exists(files)),digest::digest(files[[1]],algo="sha256",file=TRUE) ==
    digest::digest("config/geoext_v1.json",algo="sha256",file=TRUE))
  files
}
geoext_stage <- function(mode) {
  root <- geoext_root()
  output <- system2("python", c("-B", "python/geoext_stage1.py", mode, shQuote(root)),
    env = c("PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1"),
    stdout = TRUE, stderr = TRUE)
  status <- attr(output,"status")
  cat(paste(output,collapse="\n"),"\n")
  if (!is.null(status) && status != 0L) stop("GeoExt stage failed: ",mode,"\n",paste(tail(output,20),collapse="\n"))
  directory <- if (mode == "accept") jsonlite::read_json(file.path(root,"publication.json"))$accepted_root else
    file.path(root,if (mode == "pilot") "pilot" else "production")
  files <- list.files(directory,full.names=TRUE,recursive=FALSE)
  if (!length(files) || !all(file.exists(files))) stop("GeoExt file outputs missing")
  if (mode == "accept") stopifnot(jsonlite::read_json(file.path(directory,"acceptance.json"))$status == "PASS")
  if (mode == "pilot") stopifnot(jsonlite::read_json(file.path(directory,"receipt.json"))$status == "PASS")
  files
}
