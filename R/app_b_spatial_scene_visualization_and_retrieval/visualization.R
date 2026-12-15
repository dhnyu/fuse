# Appendix B. The 24 published examples are fixed, not a fresh random sample.
appendix_retrieval <- function(rankings) {
  root <- result_dir("app_b")
  cfg <- study_config()
  folder <- file.path(path.expand(cfg$materials), "figures/assets/spatial-scene-retrieval")
  legend <- list.files(file.path(folder, "legends"), pattern = "svg$", full.names = TRUE)
  pdf(file.path(root, "legends.pdf"))
  tryCatch(for (path in legend) {
    grid::grid.newpage()
    grid::grid.raster(png::readPNG(rsvg::rsvg_png(path, width = 1000), native = TRUE))
  }, finally = dev.off())
  for (start in seq(1, 24, 6)) {
    panels <- list()
    for (i in start:(start + 5)) {
      for (j in 1:3) {
        prefix <- sprintf("f3-r%02dc%d-", i, j)
        panels[[length(panels) + 1]] <- list(
          label = c(paste("D", i), "Rank 1", "Rank 2")[j],
          map = paste0(prefix, "map.png"), strip = paste0(prefix, "strip.svg"), metric_text = ""
        )
      }
    }
    panel_sheet(
      file.path(root, paste0("cases_", start, ".pdf")),
      file.path(folder, "additional-nonlocal"), panels, 3
    )
  }
  contrast_table(cfg, root)
  list.files(root, full.names = TRUE)
}
