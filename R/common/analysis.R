# §§4.1–4.4. A fresh directory keeps earlier published results intact.
study_config <- function() yaml::read_yaml("config/study.yml")

result_dir <- function(section) {
  root <- file.path(study_config()$output_root, section)
  dir.create(root, recursive = TRUE, showWarnings = FALSE)
  path <- tempfile("run_", tmpdir = root)
  if (!dir.create(path)) stop("Cannot create ", path)
  path
}

run_analysis <- function(script, files, inputs = character()) {
  paths <- file.path(result_dir(basename(dirname(script))), files)
  args <- c(script, "config/study.yml", inputs, paths)
  status <- system2(Sys.which("python"), shQuote(args),
                    env = c("OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
                            "MKL_NUM_THREADS=1", "NUMBA_NUM_THREADS=1"))
  if (status != 0 || !all(file.exists(paths))) stop("Failed to produce ", script)
  paths
}

study_inputs <- function() {
  cfg <- study_config()
  root <- cfg$study_root
  c("config/study.yml", "config/augmentation.yml", "config/relation_graph.yml", list.files("python", pattern = "[.]py$", recursive = TRUE,
                                   full.names = TRUE) |> grep(pattern = "/sec_4_", value = TRUE),
    file.path(root, c("scene_ids.csv", "validation_summary.csv", "model_configuration_matrix.csv")),
    file.path(root, cfg$models, "embeddings.npy"), file.path(root, cfg$models, "embeddings.json"),
    file.path(cfg$illustrations, "manifests/scene_selection_publication_manifest.json"),
    list.files(file.path(cfg$illustrations,"scene_maps"), pattern = "png$", full.names = TRUE),
    cfg$cloud, file.path(cfg$descriptor_root, c("dictionary.json", "descriptors.parquet")),
    list.files(path.expand(cfg$materials), recursive = TRUE, full.names = TRUE,
               pattern = "[.](json|typ|svg|png)$"))
}

save_plot <- function(root, name, plot, width = 9, height = 6) {
  path <- file.path(root, paste0(name, ".pdf"))
  ggsave(path, plot + theme_minimal(base_size = 11), width = width, height = height)
  path
}
