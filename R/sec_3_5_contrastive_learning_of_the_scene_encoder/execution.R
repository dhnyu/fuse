# §3.5. The Python process returns its output paths, including the actual payloads.
training_inputs <- function() {
  cfg <- yaml::read_yaml("config/train.yml")
  inputs <- yaml::read_yaml("config/research_paths.yml")$inputs
  configs <- c(
    "train", "research_paths", "membership", "vector_observation",
    "raster_observation", "relation_graph", "models",
    "training", "model_inputs", "augmentation"
  )
  c(
    unlist(inputs[c("building", "road", "poi", "landcover", "dem", "study_manifest")]),
    if (is.character(cfg$dataset$centers)) cfg$dataset$centers,
    cfg$categories, cfg$descriptor_dictionary, paste0("config/", configs, ".yml"),
    list.files(c("R", "python"),
      pattern = "[.](R|py)$", full.names = TRUE,
      recursive = TRUE
    ) |> grep(pattern = "/sec_3_|/sec_4_1_", value = TRUE)
  )
}

run_model <- function(module, input) {
  main <- file.path("python/sec_3_5_contrastive_learning_of_the_scene_encoder", module)
  paths <- system2(Sys.which("python"), shQuote(c(main, "config/train.yml", input)),
    stdout = TRUE, env = c(
      "PYTHONPATH=python", "OMP_NUM_THREADS=1",
      "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1"
    )
  )
  if (!is.null(attr(paths, "status")) || !length(paths) || !all(file.exists(paths))) {
    stop("Failed model step ", module, " ", paste(tail(paths), collapse = " "))
  }
  paths
}
