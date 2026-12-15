# §3.2.4 and §3.4.2. Area-weighted support.
build_object_raster_context <- function(observations, landcover, dem, vector_dataset_id, raster_dataset_id, config) {
  roles <- c(building = "B", road = "R", poi = "P")
  outputs <- lapply(names(roles), function(role) {
    value <- observations[[role]]
    lc <- summarize_landcover_context(value, landcover, role, config)
    de <- summarize_dem_context(value, dem, role, config)
    dropped <- sf::st_drop_geometry(value)
    result <- data.table::data.table(
      scene_id = as.character(dropped$scene_id), scene_footprint_id = as.character(dropped$scene_footprint_id),
      split = as.character(dropped$split), entity_type = as.character(dropped$entity_type),
      source_entity_id = as.character(dropped$source_entity_id), local_entity_id = as.integer(dropped$local_entity_id),
      vector_observation_dataset_id = vector_dataset_id, raster_observation_dataset_id = raster_dataset_id,
      support_measure_unit = if (role == "building") "m2" else if (role == "road") "m" else "point",
      lc_total_support = lc$total, lc_valid_support = lc$valid, lc_nodata_support = lc$nodata,
      lc_valid_support_ratio = lc$valid_ratio, lc_valid_cell_count = as.integer(lc$valid_cells),
      lc_nodata_cell_count = as.integer(lc$nodata_cells), lc_support_residual = lc$residual,
      dem_total_support = de$total, dem_valid_support = de$valid, dem_nodata_support = de$nodata,
      dem_valid_support_ratio = de$valid_ratio, dem_mean_m = de$mean, dem_sd_m = de$sd,
      dem_valid_cell_count = as.integer(de$valid_cells), dem_nodata_cell_count = as.integer(de$nodata_cells),
      dem_support_residual = de$residual
    )
    support_names <- sprintf("lc_support_%02d", seq_len(ncol(lc$support)))
    fraction_names <- sprintf("lc_fraction_%02d", seq_len(ncol(lc$fraction)))
    result[, (support_names) := data.table::as.data.table(lc$support)]
    result[, (fraction_names) := data.table::as.data.table(lc$fraction)]
    data.table::setorder(result, scene_id, local_entity_id)
    result
  })
  result <- data.table::rbindlist(outputs, use.names = TRUE)
  key <- c("scene_id", "entity_type", "source_entity_id", "local_entity_id")
  if (anyDuplicated(result[, ..key])) stop("Object raster context contains duplicate keys", call. = FALSE)
  result
}

geometry_cell_support <- function(observations, raster, role) {
  if (!nrow(observations)) {
    return(data.table::data.table(ID = integer(), cell = numeric(), value = numeric(), weight = numeric()))
  }
  if ("scene_id" %in% names(observations) && data.table::uniqueN(observations$scene_id) > 1L) {
    groups <- split(seq_len(nrow(observations)), observations$scene_id)
    values <- lapply(groups, function(index) {
      value <- geometry_cell_support(observations[index, ], raster, role)
      if (nrow(value)) value[, ID := as.integer(index[ID])]
      value
    })
    result <- data.table::rbindlist(values, use.names = TRUE)
    data.table::setorder(result, ID, cell)
    return(result)
  }
  box <- sf::st_bbox(observations)
  resolution <- terra::res(raster)
  local_extent <- terra::ext(
    box[["xmin"]] - resolution[[1L]], box[["xmax"]] + resolution[[1L]],
    box[["ymin"]] - resolution[[2L]], box[["ymax"]] + resolution[[2L]]
  )
  raster <- terra::crop(raster, local_extent, snap = "out")
  geometry <- sf::st_geometry(observations)
  if (identical(role, "building")) {
    cells <- sf::st_as_sf(terra::as.polygons(
      raster,
      values = TRUE, aggregate = FALSE, na.rm = FALSE
    ))
    value_column <- setdiff(names(cells), attr(cells, "sf_column"))[[1L]]
    cells$cell <- seq_len(nrow(cells))
    names(cells)[names(cells) == value_column] <- "value"
    entities <- sf::st_sf(ID = seq_len(nrow(observations)), geometry = geometry, crs = 5186L)
    intersections <- suppressWarnings(sf::st_intersection(entities, cells))
    if (!nrow(intersections)) {
      return(data.table::data.table(ID = integer(), cell = numeric(), value = numeric(), weight = numeric()))
    }
    weights <- as.numeric(sf::st_area(intersections))
    keep <- weights > 0
    return(data.table::data.table(
      ID = as.integer(intersections$ID[keep]), cell = as.numeric(intersections$cell[keep]),
      value = as.numeric(intersections$value[keep]), weight = weights[keep]
    ))
  }
  if (identical(role, "road")) {
    pieces <- lapply(seq_along(geometry), function(index) {
      value <- line_cell_support_one(geometry[[index]], raster)
      if (!nrow(value)) {
        return(data.table::data.table(ID = integer(), cell = numeric(), weight = numeric()))
      }
      value[, ID := as.integer(index)]
      value
    })
    result <- data.table::rbindlist(pieces, use.names = TRUE, fill = TRUE)
    if (!nrow(result)) {
      return(data.table::data.table(ID = integer(), cell = numeric(), value = numeric(), weight = numeric()))
    }
    cell_values <- terra::extract(raster, unique(result$cell))[[1L]]
    result[, value := as.numeric(cell_values[match(cell, unique(result$cell))])]
    return(result[, .(ID, cell, value, weight)])
  }
  coordinates <- sf::st_coordinates(geometry)
  cells <- terra::cellFromXY(raster, coordinates[, c("X", "Y"), drop = FALSE])
  values <- terra::extract(raster, cells)[[1L]]
  data.table::data.table(ID = seq_along(geometry), cell = as.numeric(cells), value = as.numeric(values), weight = 1)
}

line_cell_support_one <- function(geometry, raster) {
  resolution <- terra::res(raster)
  source_extent <- terra::ext(raster)
  result <- list()
  position <- 0L
  for (part in line_segment_groups(geometry)) {
    if (nrow(part) < 2L) next
    for (index in seq_len(nrow(part) - 1L)) {
      start <- part[index, ]
      end <- part[index + 1L, ]
      delta <- end - start
      length_m <- sqrt(sum(delta^2))
      if (length_m == 0) next
      breaks <- c(0, 1)
      if (delta[["X"]] != 0) {
        lower <- ceiling((min(start[["X"]], end[["X"]]) - terra::xmin(source_extent)) / resolution[[1L]])
        upper <- floor((max(start[["X"]], end[["X"]]) - terra::xmin(source_extent)) / resolution[[1L]])
        if (lower <= upper) {
          k <- seq.int(lower, upper)
          breaks <- c(breaks, (terra::xmin(source_extent) + k * resolution[[1L]] - start[["X"]]) / delta[["X"]])
        }
      }
      if (delta[["Y"]] != 0) {
        lower <- ceiling((min(start[["Y"]], end[["Y"]]) - terra::ymin(source_extent)) / resolution[[2L]])
        upper <- floor((max(start[["Y"]], end[["Y"]]) - terra::ymin(source_extent)) / resolution[[2L]])
        if (lower <= upper) {
          k <- seq.int(lower, upper)
          breaks <- c(breaks, (terra::ymin(source_extent) + k * resolution[[2L]] - start[["Y"]]) / delta[["Y"]])
        }
      }
      breaks <- sort(unique(pmax(0, pmin(1, breaks[is.finite(breaks) & breaks >= 0 & breaks <= 1]))))
      intervals <- diff(breaks)
      if (!length(intervals)) next
      middle <- (head(breaks, -1L) + tail(breaks, -1L)) / 2
      xy <- cbind(start[["X"]] + middle * delta[["X"]], start[["Y"]] + middle * delta[["Y"]])
      cells <- terra::cellFromXY(raster, xy)
      keep <- !is.na(cells) & intervals > 0
      if (any(keep)) {
        position <- position + 1L
        result[[position]] <- data.table::data.table(cell = as.numeric(cells[keep]), weight = intervals[keep] * length_m)
      }
    }
  }
  if (!length(result)) {
    return(data.table::data.table(cell = numeric(), weight = numeric()))
  }
  data.table::rbindlist(result)[, .(weight = sum(weight)), by = cell]
}

line_segment_groups <- function(geometry) {
  coordinates <- sf::st_coordinates(geometry)
  if (!nrow(coordinates)) {
    return(list())
  }
  groups <- intersect(c("L1", "L2", "L3"), colnames(coordinates))
  if (!length(groups)) {
    return(list(coordinates[, c("X", "Y"), drop = FALSE]))
  }
  group <- interaction(as.data.frame(coordinates[, groups, drop = FALSE]), drop = TRUE, lex.order = TRUE)
  lapply(split(seq_len(nrow(coordinates)), group), function(index) coordinates[index, c("X", "Y"), drop = FALSE])
}

object_total_support <- function(observations, role) {
  if (identical(role, "building")) {
    return(as.numeric(observations$observed_area_m2))
  }
  if (identical(role, "road")) {
    return(as.numeric(observations$observed_length_m))
  }
  rep(1, nrow(observations))
}

scene_dem_observation <- function(source, scene, config) {
  target <- scene_local_raster(scene, config$scientific$scene_level$dem$grid_shape)
  local <- terra::crop(source, terra::ext(target), snap = "out")
  valid_source <- terra::ifel(is.na(local), 0, 1)
  mean_raster <- terra::resample(local, target, method = "average", threads = FALSE)
  valid_raster <- terra::resample(valid_source, target, method = "average", threads = FALSE)
  value <- terra::as.matrix(mean_raster, wide = TRUE)
  valid <- terra::as.matrix(valid_raster, wide = TRUE)
  valid[valid < 0] <- 0
  valid[valid > 1] <- 1
  fill <- as.numeric(config$scientific$scene_level$dem$invalid_value_fill)
  value[valid <= 0 | is.na(value)] <- fill
  valid_values <- value[valid > 0]
  list(
    value = value, valid_support_ratio = valid, valid_mask = valid > 0,
    minimum_m = if (length(valid_values)) min(valid_values) else NA_real_,
    maximum_m = if (length(valid_values)) max(valid_values) else NA_real_,
    mean_m = if (length(valid_values)) mean(valid_values) else NA_real_,
    sd_m = if (length(valid_values) > 1L) stats::sd(valid_values) else 0,
    nodata_cell_count = sum(valid <= 0), target = target
  )
}

scene_landcover_observation <- function(source, scene, config) {
  class_codes <- as.integer(unlist(config$scientific$scene_level$landcover$class_codes))
  target <- scene_local_raster(scene, config$scientific$scene_level$landcover$grid_shape)
  local <- terra::crop(source, terra::ext(target), snap = "out")
  observed_codes <- sort(unique(terra::values(local, mat = FALSE)))
  observed_codes <- observed_codes[!is.na(observed_codes)]
  unknown <- setdiff(as.integer(observed_codes), class_codes)
  if (length(unknown)) stop("Unknown land-cover category code: ", paste(unknown, collapse = ", "), call. = FALSE)
  valid_source <- terra::ifel(is.na(local), 0, 1)
  class_layers <- lapply(class_codes, function(code) terra::ifel(is.na(local), 0, terra::ifel(local == code, 1, 0)))
  stack <- c(do.call(c, class_layers), valid_source)
  names(stack) <- c(sprintf("class_%02d", class_codes), "valid_support_ratio")
  transferred <- terra::resample(stack, target, method = "average", threads = FALSE)
  values <- terra::as.array(transferred)
  support <- aperm(values[, , seq_along(class_codes), drop = FALSE], c(3, 1, 2))
  valid <- values[, , length(class_codes) + 1L]
  support[support < 0] <- 0
  support[support > 1] <- 1
  valid[valid < 0] <- 0
  valid[valid > 1] <- 1
  composition <- support
  for (index in seq_along(class_codes)) {
    composition[index, , ] <- ifelse(valid > 0, support[index, , ] / valid, 0)
  }
  sums <- apply(composition, c(2, 3), sum)
  tolerance <- as.numeric(config$scientific$numerical_tolerance$scene_composition_absolute)
  if (any(abs(sums[valid > 0] - 1) > tolerance) || any(composition < -tolerance) || any(composition > 1 + tolerance)) {
    stop("Scene land-cover composition invariant failed", call. = FALSE)
  }
  list(
    composition = composition, valid_support_ratio = valid, valid_mask = valid > 0,
    histogram = apply(support, 1L, sum), unknown_category_count = length(unknown),
    nodata_cell_count = sum(valid <= 0), target = target
  )
}

scene_local_raster <- function(scene, shape) {
  terra::rast(
    nrows = as.integer(shape[[1L]]), ncols = as.integer(shape[[2L]]),
    xmin = as.numeric(scene$xmin), xmax = as.numeric(scene$xmax),
    ymin = as.numeric(scene$ymin), ymax = as.numeric(scene$ymax), crs = "EPSG:5186"
  )
}

summarize_dem_context <- function(observations, raster, role, config) {
  support <- geometry_cell_support(observations, raster, role)
  total <- object_total_support(observations, role)
  valid <- support[!is.na(value)]
  summary <- valid[,
    {
      weight_sum <- sum(weight)
      mean_value <- sum(weight * value) / weight_sum
      list(valid = weight_sum, mean = mean_value, sd = sqrt(sum(weight * (value - mean_value)^2) / weight_sum), valid_cells = .N)
    },
    by = ID
  ]
  output <- data.table::data.table(ID = seq_len(nrow(observations)), total = total)
  output <- summary[output, on = "ID"]
  output[is.na(valid), `:=`(valid = 0, valid_cells = 0L)]
  all_support <- support[, .(cell_support = sum(weight)), by = ID]
  output[, measured := 0]
  output[all_support, on = "ID", measured := i.cell_support]
  tolerance <- pmax(
    if (role == "building") as.numeric(config$scientific$numerical_tolerance$support_absolute_polygon_m2) else if (role == "road") as.numeric(config$scientific$numerical_tolerance$support_absolute_line_m) else 0,
    total * as.numeric(config$scientific$numerical_tolerance$support_relative)
  )
  failed <- which(abs(output$measured - total) > tolerance)
  if (length(failed)) {
    stop(
      "DEM object support does not preserve observed geometry measure for ", role,
      "; count=", length(failed), "; max_residual=", max(abs(output$measured[failed] - total[failed])),
      "; example_source_id=", observations$source_entity_id[failed[[1L]]],
      call. = FALSE
    )
  }
  output[, residual := measured - total]
  output[measured > 0, valid := valid * total / measured]
  output[, `:=`(
    nodata = pmax(total - valid, 0), valid_ratio = ifelse(total > 0, valid / total, 0),
    nodata_cells = tabulate(support[is.na(value), ID], nbins = nrow(observations))
  )]
  output
}

summarize_landcover_context <- function(observations, raster, role, config) {
  support <- geometry_cell_support(observations, raster, role)
  total <- object_total_support(observations, role)
  class_codes <- as.integer(unlist(config$scientific$scene_level$landcover$class_codes))
  unknown <- unique(support$value[!is.na(support$value) & !support$value %in% class_codes])
  if (length(unknown)) stop("Unknown object land-cover category code", call. = FALSE)
  valid <- support[!is.na(value)]
  aggregated <- valid[, .(class_support = sum(weight)), by = .(ID, value)]
  matrix_support <- matrix(0, nrow = nrow(observations), ncol = length(class_codes))
  if (nrow(aggregated)) matrix_support[cbind(aggregated$ID, match(as.integer(aggregated$value), class_codes))] <- aggregated$class_support
  valid_support <- rowSums(matrix_support)
  all_support <- support[, .(cell_support = sum(weight)), by = ID]
  measured <- numeric(nrow(observations))
  measured[all_support$ID] <- all_support$cell_support
  tolerance <- pmax(
    if (role == "building") as.numeric(config$scientific$numerical_tolerance$support_absolute_polygon_m2) else if (role == "road") as.numeric(config$scientific$numerical_tolerance$support_absolute_line_m) else 0,
    total * as.numeric(config$scientific$numerical_tolerance$support_relative)
  )
  failed <- which(abs(measured - total) > tolerance)
  if (length(failed)) {
    stop(
      "Land-cover object support does not preserve observed geometry measure for ", role,
      "; count=", length(failed), "; max_residual=", max(abs(measured[failed] - total[failed])),
      "; example_source_id=", observations$source_entity_id[failed[[1L]]],
      call. = FALSE
    )
  }
  residual <- measured - total
  scale <- ifelse(measured > 0, total / measured, 1)
  matrix_support <- matrix_support * scale
  valid_support <- rowSums(matrix_support)
  fractions <- matrix_support
  positive <- valid_support > 0
  fractions[positive, ] <- fractions[positive, , drop = FALSE] / valid_support[positive]
  nodata <- pmax(total - valid_support, 0)
  list(
    support = matrix_support, fraction = fractions, total = total, valid = valid_support, nodata = nodata,
    valid_ratio = ifelse(total > 0, valid_support / total, 0),
    valid_cells = tabulate(valid$ID, nbins = nrow(observations)),
    nodata_cells = tabulate(support[is.na(value), ID], nbins = nrow(observations)),
    residual = residual, unknown_count = length(unknown)
  )
}

write_raw_array <- function(value, path, dtype = "float32") {
  permutation <- rev(seq_along(dim(value)))
  flattened <- as.vector(aperm(value, permutation))
  connection <- file(path, open = "wb")
  on.exit(close(connection), add = TRUE)
  if (identical(dtype, "uint8")) {
    writeBin(as.raw(as.integer(flattened)), connection, endian = "little")
  } else {
    writeBin(as.numeric(flattened), connection, size = 4L, endian = "little")
  }
  invisible(path)
}
