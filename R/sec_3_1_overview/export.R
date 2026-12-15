# §3.1. Materialize observations for Python.
export_scenes <- function(files) {
  bundle <- readRDS(files)
  export_id <- digest::digest(list(geographic = sha256_file(files), implementation = body(export_scenes)), algo = "sha256")
  root <- file.path(dirname(files), "p3_members", export_id)
  marker <- file.path(root, "export.json")
  if (file.exists(marker)) {
    accepted <- jsonlite::read_json(marker)
    stopifnot(accepted$status == "complete")
    for (f in accepted$files) stopifnot(file.exists(f$path), identical(sha256_file(f$path), f$sha256))
    return(c(marker, vapply(accepted$files, `[[`, character(1), "path")))
  }
  dir.create(file.path(root, "vector"), recursive = TRUE, showWarnings = FALSE)
  dir.create(file.path(root, "raster"), showWarnings = FALSE)
  dir.create(file.path(root, "relations"), showWarnings = FALSE)
  dir.create(file.path(root, "topology"), showWarnings = FALSE)
  oc <- list(scientific = yaml::read_yaml("config/vector_observation.yml"), writer_file = "python/sec_3_1_overview/write_geoparquet.py")
  for (role in names(bundle$observed)) write_standard_geoparquet(bundle$observed[[role]], file.path(root, "vector", paste0(role, "_observed.parquet")), oc)
  arrow::write_parquet(bundle$object_environment, file.path(root, "raster", "object_raster_context.parquet"))
  arrow::write_parquet(bundle$relations, file.path(root, "relations", "relation_edges.parquet"))
  arrow::write_parquet(bundle$topology, file.path(root, "topology", "source_topology.parquet"))
  rows <- data.table::rbindlist(lapply(seq_along(bundle$scene_records), function(i) {
    s <- bundle$scene_records[[i]]
    data.table::as.data.table(c(s, list(zarr_index = as.integer(i - 1), lc_height = 100L, lc_width = 100L, dem_height = 17L, dem_width = 17L, row_order = "north_to_south", column_order = "west_to_east", lc_pixel_width_m = (s$xmax - s$xmin) / 100, lc_pixel_height_m = -(s$ymax - s$ymin) / 100, dem_pixel_width_m = (s$xmax - s$xmin) / 17, dem_pixel_height_m = -(s$ymax - s$ymin) / 17)))
  }))
  arrow::write_parquet(rows, file.path(root, "raster", "scene_raster_index.parquet"))
  for (i in seq_along(bundle$landcover)) {
    directory <- file.path(root, "raster", paste0("raw_", i - 1))
    dir.create(directory, showWarnings = FALSE)
    lc <- bundle$landcover[[i]]
    de <- bundle$dem[[i]]
    for (name in c("composition", "valid_support_ratio", "valid_mask")) write_raw_array(lc[[name]], file.path(directory, paste0("lc_", name, ".bin")), if (name == "valid_mask") "uint8" else "float32")
    for (name in c("value", "valid_support_ratio", "valid_mask")) write_raw_array(de[[name]], file.path(directory, paste0("dem_", name, ".bin")), if (name == "valid_mask") "uint8" else "float32")
  }
  write_json_file(list(status = "complete", geographic_sha256 = sha256_file(files), root = root, scenes = bundle$scene_records, width_m = bundle$binding$config$width_m, files = lapply(list.files(root, recursive = TRUE, full.names = TRUE), function(p) list(path = p, sha256 = sha256_file(p)))), paste0(marker, ".stage"))
  stopifnot(file.rename(paste0(marker, ".stage"), marker))
  c(marker, list.files(root, recursive = TRUE, full.names = TRUE))
}
