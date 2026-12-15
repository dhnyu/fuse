compare_models <- function(rankings, similarity) {
  root <- result_dir("sec_4_4")
  cfg <- study_config()
  r <- as.data.table(arrow::read_parquet(rankings))
  q <- as.data.table(arrow::read_parquet(similarity))[mode == "nonlocal"]
  overlap <- agreement(r[rank <= cfg$retrieval$top_k], cfg$retrieval$top_k)
  delta <- paired_contrasts(q, cfg$contrasts)
  medians <- q[, .(median_Q = median(Q, na.rm = TRUE)), by = .(model, descriptor)]
  files <- file.path(root, c("agreement.csv", "paired_delta_Q.csv", "model_Q.csv"))
  fwrite(overlap, files[1])
  fwrite(delta, files[2])
  fwrite(medians, files[3])
  c(files, plot_comparison(root, overlap, delta, medians, r))
}
