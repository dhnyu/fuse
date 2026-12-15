# Appendix B, Table B.1
contrast_table <- function(cfg, root) {
  x <- as.data.table(do.call(rbind, cfg$contrasts))
  setnames(x, c("contrast", "model_A", "model_B"))
  fwrite(x, file.path(root, "contrasts.csv"))
}
