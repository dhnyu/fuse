# §4.2. Validate the published scene IDs against freshly ranked candidates.
plot_retrieval_cases <- function(rankings) {
  root <- result_dir("sec_4_2")
  r <- as.data.table(arrow::read_parquet(rankings))[model == "FM"]
  best <- r[rank == 1]
  save_plot(root, "rank1", ggplot(
    melt(best, measure.vars = c("distance", "cosine")),
    aes(value, fill = mode)
  ) +
    geom_histogram(bins = 50) +
    facet_wrap(variable ~ mode, scales = "free"))
  folder <- file.path(path.expand(study_config()$materials), "figures/assets/spatial-scene-retrieval")
  groups <- jsonlite::read_json(file.path(folder, "layout.json"))$groups
  for (g in groups) {
    panels <- lapply(g$panels, function(p) {
      if (p$scene_id != p$query_scene_id) {
        stopifnot(nrow(r[query == p$query_scene_id & candidate == p$scene_id]) > 0)
      }
      list(label = p$label, map = p$source_map, strip = p$processed_strip, metric_text = p$metric_text)
    })
    panel_sheet(file.path(root, paste0(g$file_id, ".pdf")), folder, panels, 3)
  }
  list.files(root, full.names = TRUE)
}
