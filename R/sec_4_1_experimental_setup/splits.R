# §4.1.1. New studies provide explicit centers and split assignments.
scene_splits <- function(cfg) {
  d <- cfg$dataset
  if (is.character(d$centers)) {
    centers <- data.table::as.data.table(arrow::read_parquet(d$centers,
      col_select = c("scene_id", "center_x", "center_y", "split", "epsg", "width_m", "height_m")))
    stopifnot(all(centers$epsg == d$crs), !anyDuplicated(centers$scene_id),
              all(centers$width_m == d$width_m), all(centers$height_m == d$width_m))
    d$centers <- lapply(seq_len(nrow(centers)), function(i) list(scene_id = centers$scene_id[i], center_x = centers$center_x[i], center_y = centers$center_y[i], split = centers$split[i]))
  } else {
    centers <- data.table::rbindlist(d$centers)
  }
  counts <- table(centers$split)
  train <- centers[split == "training"]
  held_out <- centers[split != "training"]
  for (i in seq_len(nrow(train))) {
    distance2 <- (held_out$center_x - train$center_x[i])^2 + (held_out$center_y - train$center_y[i])^2
    if (any(distance2 < 50^2)) stop("Held-out center too close to training center")
  }
  stopifnot(
    d$crs == 5186, d$width_m == 500,
    !anyDuplicated(centers[, .(center_x, center_y)]),
    counts[["training"]] >= 32,
    counts[["validation"]] >= cfg$training$validation_scenes,
    counts[["evaluation"]] >= cfg$inference$scenes
  )
  c(d[c("dataset_id", "width_m", "centers")], list(output_root = cfg$output_root))
}
