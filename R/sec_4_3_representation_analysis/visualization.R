# §4.3.1–3. Coordinates and descriptor rows are aligned by ID.
plot_representation <- function(space, descriptors, similarity, variogram) {
  root <- result_dir("sec_4_3")
  stats <- fm_similarity(similarity, root)
  save_plot(root, "FM_top10_random", ggplot(stats, aes(median_Q, descriptor, colour = mode)) +
    geom_vline(xintercept = 1, linetype = 2) +
    geom_pointrange(aes(xmin = lower, xmax = upper), position = position_dodge(.5)))
  coords <- as.data.table(arrow::read_parquet(space[1]))
  save_plot(root, "sensitivity", ggplot(coords, aes(u, v)) +
    geom_point(size = .1) +
    facet_wrap(~run, scales = "free"))
  d <- as.data.table(arrow::read_parquet(descriptors[1]))
  fm <- merge(coords[run == "reference"], d, by = "scene_id")
  features <- c("building_coverage", "road_orientation_dispersion", "mean_relational_degree", "poi_density")
  for (field in features) {
    save_plot(root, field, ggplot(fm, aes(u, v, colour = .data[[field]])) +
      geom_point(size = .25) + scale_colour_viridis_c() + coord_equal())
  }
  for (field in c("building_use_composition", "landcover_composition")) {
    dominant <- vapply(fm[[field]], function(x) {
      if (!length(x) || all(is.na(x))) return(NA_integer_)
      which.max(x) - 1L
    }, integer(1))
    fm[, category := factor(dominant)]
    save_plot(root, field, ggplot(fm, aes(u, v, colour = category)) +
      geom_point(size = .3) + labs(colour = "Dictionary index (0-based)") + guides(colour = guide_legend(ncol = 4)), 14, 10)
  }
  # Same rank-based hue disk for both projections.
  dx <- (frank(fm$u) - 1) / (nrow(fm) - 1) - .5
  dy <- (frank(fm$v) - 1) / (nrow(fm) - 1) - .5
  radius <- sqrt(2 * (dx^2 + dy^2))
  fm[, colour := hsv((atan2(dy, dx) / (2*pi) + .08) %% 1, .92 * radius, .94 - .22 * radius + .06 * dy)]
  folder <- study_config()$illustrations
  cases <- jsonlite::read_json(file.path(folder, "manifests/scene_selection_publication_manifest.json"),
                               simplifyVector = TRUE)$scenes
  selected <- fm[match(cases$scene_id, scene_id)]
  stopifnot(!anyNA(selected$scene_id))
  selected[, label := cases$label]
  for (view in c("seoul", "projection")) {
    axes <- if (view == "seoul") aes(center_x, center_y) else aes(u, v)
    save_plot(root, view, ggplot(fm, axes) +
      geom_point(aes(colour = colour), size = .5) + scale_colour_identity() +
      geom_label(data = selected, aes(label = label), size = 3) + coord_equal())
  }
  maps <- lapply(cases$label, function(id) list(label = id, map = paste0(id, ".png")))
  panel_sheet(file.path(root, "examples.pdf"), file.path(folder, "scene_maps"), maps, 4)
  bins <- fread(variogram[1])
  cloud <- arrow::read_parquet(variogram[2])
  save_plot(root, "variogram", ggplot(cloud, aes(distance, semivariance)) +
    geom_point(alpha = .04, size = .25) +
    geom_line(data = bins, colour = "#c84232", linewidth = 1))
  list.files(root, full.names = TRUE)
}
