contrastive_learning <- list(
  tar_target(training_data, {spatial_files; run_model("prepare.py", observations[1])}, format = "file"),
  tar_target(checkpoint, run_model("train.py", training_data[1]), format = "file", resources = gpu_job),
  tar_target(validation_results, jsonlite::read_json(checkpoint[1])$best),
  tar_target(embeddings, run_model("infer.py", checkpoint[1]), format = "file", resources = gpu_job)
)
