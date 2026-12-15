# §4.4.1–2
plot_comparison <- function(root, overlap, delta, medians, ranks) {
  folder <- file.path(path.expand(study_config()$materials), "figures/assets/ten-model-comparison/poi-panels")
  cases <- jsonlite::read_json(file.path(folder, "layout.json"))$queries
  for (id in names(cases)) {
    panels <- cases[[id]]$panels
    query_id <- panels[[1]]$scene_id
    best <- ranks[query == query_id & mode == "nonlocal" & rank == 1]
    stopifnot(setequal(vapply(panels[-1], function(p) p$scene_id, ""), best$candidate))
    panel_sheet(file.path(root, paste0("case_", id, ".pdf")), folder, panels, 4)
  }
  labels <- theme(axis.text.x = element_text(angle = 45, hjust = 1))
  save_plot(root, "agreement", ggplot(overlap, aes(a, b, fill = overlap)) +
    geom_tile() +
    facet_wrap(~mode) +
    scale_fill_viridis_c() +
    labels, 14, 7)
  save_plot(root, "model_Q", ggplot(medians, aes(model, descriptor, fill = median_Q)) +
    geom_tile() +
    scale_fill_viridis_c() +
    labels, 11, 8)
  save_plot(root, "paired_difference", ggplot(delta, aes(contrast, descriptor, fill = median_delta)) +
    geom_tile() +
    scale_fill_gradient2(midpoint = 0), 10, 7)
  list.files(root, pattern = "pdf$", full.names = TRUE)
}
