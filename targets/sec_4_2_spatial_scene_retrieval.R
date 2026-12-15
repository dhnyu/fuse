spatial_scene_retrieval <- list(
  tar_target(rankings, {
    study_files
    run_analysis("python/sec_4_2_spatial_scene_retrieval/retrieval.py", "rankings.parquet")
  }, format = "file"),
  tar_target(retrieval_cases, plot_retrieval_cases(rankings), format = "file"),
  tar_target(inspector, retrieval_browser(rankings), format = "file")
)
