# §4.1. Measured model settings and validation statistics.
experimental_results <- function(cfg) {
  root <- result_dir("sec_4_1")
  x <- fread(file.path(cfg$study_root, "validation_summary.csv"))
  stopifnot(setequal(x$model, cfg$models))
  fwrite(x[, .(
    model, parameters, completed_epoch, validation_retrieval_loss,
    mean_source_separation_margin, MRR
  )], file.path(root, "validation.csv"))
  fwrite(
    fread(file.path(cfg$study_root, "model_configuration_matrix.csv")),
    file.path(root, "models.csv")
  )
  training_figures(cfg, root)
  scene_example(cfg, root)
  relation_table(root)
  augmentation_table(root)
  list.files(root, full.names = TRUE)
}
