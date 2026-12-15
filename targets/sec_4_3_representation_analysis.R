representation_analysis <- list(
  tar_target(similarity, {
    descriptors
    run_analysis("python/sec_4_3_representation_analysis/similarity.py", "query_similarity.parquet", rankings)
  }, format = "file"),
  tar_target(embedding_space, {
    study_files
    run_analysis("python/sec_4_3_representation_analysis/embedding_space.py",
                 c("coordinates.parquet", "moran.csv", "sensitivity.csv"))
  }, format = "file"),
  tar_target(variogram, {
    study_files
    run_analysis("python/sec_4_3_representation_analysis/variogram.py",
                 c("bins.csv", "cloud.parquet"))
  }, format = "file"),
  tar_target(representation_results,
             plot_representation(embedding_space, descriptors, similarity, variogram), format = "file")
)
