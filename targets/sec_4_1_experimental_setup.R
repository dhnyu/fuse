experimental_setup <- list(
  tar_target(study_files, study_inputs(), format = "file"),
  tar_target(setup_results, {study_files; experimental_results(study_config())}, format = "file")
)
