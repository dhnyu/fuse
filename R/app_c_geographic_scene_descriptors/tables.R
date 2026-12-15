# Appendix C.1
descriptor_table <- function(cfg) {
  paths <- file.path(cfg$descriptor_root, c("descriptors.parquet", "dictionary.json"))
  specs <- jsonlite::read_json(paths[2], simplifyVector = TRUE)
  stopifnot(nrow(specs) == 22, !anyDuplicated(specs$id))
  out <- file.path(result_dir("app_c"), "definitions.csv")
  fwrite(specs[, c("id", "kind", "units", "definition")], out)
  c(paths, out)
}
