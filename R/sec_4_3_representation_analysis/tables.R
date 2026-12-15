# §4.3.2. Primary support is all ten observations, partial support is sensitivity only.
fm_similarity <- function(path, root) {
  q <- as.data.table(arrow::read_parquet(path))[model == "FM"]
  stats <- q[is.finite(Q), .(
    n = .N, lower = quantile(Q, .25), upper = quantile(Q, .75),
    median_Q = median(Q), below_one = mean(Q < 1)
  ), by = .(mode, descriptor)]
  matched <- dcast(q, query + descriptor ~ mode, value.var = "Q")
  paired <- matched[is.finite(standard) & is.finite(nonlocal),
    .(n = .N, standard = median(standard), nonlocal = median(nonlocal)),
    by = descriptor
  ]
  fwrite(stats, file.path(root, "FM_Q.csv"))
  fwrite(paired, file.path(root, "matched.csv"))
  fwrite(
    q[, .(partial_median = median(partial_Q, na.rm = TRUE), js_median = median(js_Q, na.rm = TRUE)), by = .(mode, descriptor)],
    file.path(root, "partial.csv")
  )
  stats
}
