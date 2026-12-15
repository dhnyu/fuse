# §3.1. Observations clipped to the window.
assign_local_entity_ids <- function(membership, config) {
  rank <- setNames(seq_along(config$scientific$local_entity_id$entity_type_rank), unlist(config$scientific$local_entity_id$entity_type_rank))
  value <- data.table::copy(membership)
  value[, type_rank__ := unname(rank[entity_type])]
  data.table::setorder(value, scene_id, type_rank__, source_entity_id)
  value[, local_entity_id := as.integer(seq_len(.N) - 1L), by = scene_id]
  value[, type_rank__ := NULL]
  if (anyDuplicated(value[, .(scene_id, local_entity_id)]) || anyDuplicated(value[, .(scene_id, entity_type, source_entity_id)])) {
    stop("Deterministic local entity ID invariant failed", call. = FALSE)
  }
  value
}

build_role_observations <- function(role, membership, source, scenes, spec, config) {
  observed <- clip_geometry_by_scene(source, membership, scenes, role)
  common <- common_observation_columns(membership, source, observed, scenes, spec, config)
  source_index <- match(membership$source_entity_id, source$source_entity_id)
  source_geometry <- sf::st_geometry(source)[source_index]
  tolerance <- config$scientific$geometry$numerical_tolerance
  if (any(sf::st_is_empty(observed)) || any(!sf::st_is_valid(observed))) {
    stop("Observed geometry is empty or invalid for ", role, call. = FALSE)
  }
  types <- as.character(sf::st_geometry_type(observed))
  expected <- switch(role,
    building = c("POLYGON", "MULTIPOLYGON"),
    road = c("LINESTRING", "MULTILINESTRING"),
    poi = "POINT"
  )
  if (any(!types %in% expected)) stop("Observed geometry family mismatch for ", role, call. = FALSE)
  source_values <- sf::st_drop_geometry(source)[source_index, , drop = FALSE]
  if (identical(role, "building")) {
    source_area <- as.numeric(sf::st_area(source_geometry))
    observed_area <- as.numeric(sf::st_area(observed))
    if (any(observed_area <= 0) || any(observed_area - source_area > pmax(tolerance$area_absolute_m2, source_area * tolerance$measure_relative))) {
      stop("Observed building area invariant failed", call. = FALSE)
    }
    a14 <- as.numeric(source_values$A14)
    unavailable <- is.na(a14) | a14 <= 0
    gross <- a14 * observed_area / source_area
    gross[unavailable] <- NA_real_
    common[, is_clipped := observed_area < source_area - pmax(tolerance$area_absolute_m2, source_area * tolerance$measure_relative)]
    result <- cbind(common[, setdiff(names(common), "observed_geometry"), with = FALSE], data.table::data.table(
      A9 = as.character(source_values$A9), A11 = as.character(source_values$A11),
      A14 = a14, A14_source_state = as.character(source_values$A14_source_state),
      A14_is_unavailable = unavailable, source_area_m2 = source_area,
      observed_area_m2 = observed_area, observed_area_fraction = observed_area / source_area,
      observed_gross_floor_area_m2 = gross
    ))
  } else if (identical(role, "road")) {
    source_length <- as.numeric(sf::st_length(source_geometry))
    observed_length <- as.numeric(sf::st_length(observed))
    if (any(observed_length <= 0) || any(observed_length - source_length > pmax(tolerance$length_absolute_m, source_length * tolerance$measure_relative))) {
      stop("Observed road length invariant failed", call. = FALSE)
    }
    endpoints <- line_endpoint_summary(observed)
    common[, is_clipped := observed_length < source_length - pmax(tolerance$length_absolute_m, source_length * tolerance$measure_relative)]
    source_endpoints <- line_endpoint_summary(source_geometry)
    f_retained <- sqrt((endpoints[, "start_x"] - source_endpoints[, "start_x"])^2 +
      (endpoints[, "start_y"] - source_endpoints[, "start_y"])^2) <= tolerance$coordinate_m
    t_retained <- sqrt((endpoints[, "end_x"] - source_endpoints[, "end_x"])^2 +
      (endpoints[, "end_y"] - source_endpoints[, "end_y"])^2) <= tolerance$coordinate_m
    result <- cbind(common[, setdiff(names(common), "observed_geometry"), with = FALSE], data.table::data.table(
      LANES = as.numeric(source_values$LANES), ROAD_RANK = as.character(source_values$ROAD_RANK),
      ROAD_TYPE = as.character(source_values$ROAD_TYPE), F_NODE = as.character(source_values$F_NODE),
      T_NODE = as.character(source_values$T_NODE), source_length_m = source_length,
      observed_length_m = observed_length,
      observed_start_x_5186 = endpoints[, "start_x"], observed_start_y_5186 = endpoints[, "start_y"],
      observed_end_x_5186 = endpoints[, "end_x"], observed_end_y_5186 = endpoints[, "end_y"],
      observed_endpoint_count = as.integer(endpoints[, "endpoint_count"]),
      source_f_node_endpoint_retained = f_retained, source_t_node_endpoint_retained = t_retained
    ))
  } else {
    common[, is_clipped := FALSE]
    attributes <- observation_source_fields(config, "poi")
    semantic <- data.table::as.data.table(source_values[, attributes, drop = FALSE])
    semantic[, (names(semantic)) := lapply(.SD, as.character)]
    result <- cbind(common[, setdiff(names(common), "observed_geometry"), with = FALSE], semantic)
  }
  result[, observed_geometry := common$observed_geometry]
  data.table::setorder(result, scene_id, local_entity_id)
  result
}

clip_geometry_by_scene <- function(source, membership, scenes, role) {
  source_index <- match(membership$source_entity_id, source$source_entity_id)
  if (anyNA(source_index)) stop("Membership source geometry lookup failed for ", role, call. = FALSE)
  output <- vector("list", nrow(membership))
  for (scene_id in unique(membership$scene_id)) {
    rows <- which(membership$scene_id == scene_id)
    footprint <- sf::st_geometry(scenes)[match(scene_id, scenes$scene_id)]
    geometry <- sf::st_geometry(source)[source_index[rows]]
    if (identical(role, "poi")) {
      output[rows] <- as.list(geometry)
    } else {
      clipped <- suppressWarnings(sf::st_intersection(geometry, footprint))
      if (length(clipped) != length(rows)) stop("Clipping result cardinality changed for ", role, call. = FALSE)
      output[rows] <- lapply(clipped, if (role == "building") polygonal_only else lineal_only)
    }
  }
  sf::st_sfc(output, crs = 5186L)
}

common_observation_columns <- function(membership, source, observed_geometry, scenes, spec, config) {
  source_index <- match(membership$source_entity_id, source$source_entity_id)
  scene_index <- match(membership$scene_id, scenes$scene_id)
  source_geometry <- sf::st_geometry(source)[source_index]
  source_wkb <- geometry_wkb(source_geometry)
  observed_wkb <- geometry_wkb(observed_geometry)
  centers <- geometry_bbox_centers(observed_geometry)
  scene_centers <- geometry_bbox_centers(sf::st_geometry(scenes)[scene_index])
  data.table::data.table(
    scene_id = membership$scene_id,
    scene_footprint_id = membership$scene_footprint_id,
    split = membership$split,
    entity_type = membership$entity_type,
    source_entity_id = membership$source_entity_id,
    local_entity_id = as.integer(membership$local_entity_id),
    source_artifact_id = membership$source_artifact_id,
    membership_dataset_id = spec$membership_dataset_id,
    observation_contract_version = config$scientific$observation_contract_version,
    source_geometry_fingerprint = wkb_fingerprint(source_wkb),
    observed_geometry_fingerprint = wkb_fingerprint(observed_wkb),
    source_geometry_wkb = unclass(source_wkb),
    scene_center_x_5186 = scene_centers[, "x"],
    scene_center_y_5186 = scene_centers[, "y"],
    observed_center_x_5186 = centers[, "x"],
    observed_center_y_5186 = centers[, "y"],
    relative_center_x_m = centers[, "x"] - scene_centers[, "x"],
    relative_center_y_m = centers[, "y"] - scene_centers[, "y"],
    source_coordinate_count = geometry_coordinate_count(source_geometry),
    observed_coordinate_count = geometry_coordinate_count(observed_geometry),
    source_component_count = geometry_component_count(source_geometry),
    observed_component_count = geometry_component_count(observed_geometry),
    source_hole_count = geometry_hole_count(source_geometry),
    observed_hole_count = geometry_hole_count(observed_geometry),
    is_clipped = wkb_fingerprint(source_wkb) != wkb_fingerprint(observed_wkb),
    observed_geometry = unclass(observed_wkb)
  )
}

geometry_bbox_centers <- function(geometry) {
  if (!length(geometry)) {
    value <- matrix(numeric(), nrow = 0L, ncol = 2L)
    colnames(value) <- c("x", "y")
    return(value)
  }
  value <- t(vapply(geometry, function(x) {
    box <- sf::st_bbox(x)
    c(x = (box[["xmin"]] + box[["xmax"]]) / 2, y = (box[["ymin"]] + box[["ymax"]]) / 2)
  }, numeric(2L)))
  colnames(value) <- c("x", "y")
  value
}

geometry_component_count <- function(geometry) {
  vapply(geometry, function(x) {
    type <- as.character(sf::st_geometry_type(x))
    if (type %in% c("MULTIPOLYGON", "MULTILINESTRING", "MULTIPOINT")) length(x) else 1L
  }, integer(1L))
}

geometry_coordinate_count <- function(geometry) {
  vapply(geometry, function(x) {
    if (sf::st_is_empty(x)) {
      return(0L)
    }
    nrow(sf::st_coordinates(x))
  }, integer(1L))
}

geometry_hole_count <- function(geometry) {
  vapply(geometry, function(x) {
    type <- as.character(sf::st_geometry_type(x))
    if (type == "POLYGON") {
      return(max(length(x) - 1L, 0L))
    }
    if (type == "MULTIPOLYGON") {
      return(sum(vapply(x, function(p) max(length(p) - 1L, 0L), integer(1L))))
    }
    0L
  }, integer(1L))
}

geometry_wkb <- function(geometry) {
  sf::st_as_binary(geometry, EWKB = FALSE, endian = "little")
}

line_endpoint_summary <- function(geometry) {
  if (!length(geometry)) {
    result <- matrix(numeric(), nrow = 0L, ncol = 5L)
    colnames(result) <- c("start_x", "start_y", "end_x", "end_y", "endpoint_count")
    return(result)
  }
  values <- lapply(geometry, function(x) {
    coordinates <- sf::st_coordinates(x)
    if (!nrow(coordinates)) {
      return(c(NA_real_, NA_real_, NA_real_, NA_real_, 0))
    }
    group_columns <- intersect(c("L1", "L2", "L3"), colnames(coordinates))
    if (length(group_columns)) {
      group <- interaction(as.data.frame(coordinates[, group_columns, drop = FALSE]), drop = TRUE, lex.order = TRUE)
      parts <- split(seq_len(nrow(coordinates)), group)
    } else {
      parts <- list(seq_len(nrow(coordinates)))
    }
    endpoints <- do.call(rbind, lapply(parts, function(index) coordinates[c(index[[1L]], tail(index, 1L)), c("X", "Y"), drop = FALSE]))
    c(endpoints[1, 1], endpoints[1, 2], endpoints[nrow(endpoints), 1], endpoints[nrow(endpoints), 2], nrow(endpoints))
  })
  result <- do.call(rbind, values)
  colnames(result) <- c("start_x", "start_y", "end_x", "end_y", "endpoint_count")
  result
}

lineal_only <- function(geometry) {
  type <- as.character(sf::st_geometry_type(geometry))
  if (type == "LINESTRING" || type == "MULTILINESTRING") {
    return(geometry)
  }
  extracted <- suppressWarnings(sf::st_collection_extract(sf::st_sfc(geometry, crs = 5186L), "LINESTRING"))
  if (!length(extracted)) {
    return(sf::st_linestring())
  }
  if (length(extracted) == 1L) extracted[[1L]] else sf::st_multilinestring(lapply(extracted, unclass))
}

observation_source_fields <- function(config, role) {
  unlist(config$scientific$attributes[[role]]$preserved)
}

polygonal_only <- function(geometry) {
  type <- as.character(sf::st_geometry_type(geometry))
  if (type == "POLYGON" || type == "MULTIPOLYGON") {
    return(geometry)
  }
  extracted <- suppressWarnings(sf::st_collection_extract(sf::st_sfc(geometry, crs = 5186L), "POLYGON"))
  if (!length(extracted)) {
    return(sf::st_polygon())
  }
  if (length(extracted) == 1L) extracted[[1L]] else sf::st_multipolygon(lapply(extracted, unclass))
}

read_source_entities_by_id <- function(source, ids, fields = character(), chunk_size = 1000L) {
  ids <- unique(as.character(ids))
  ids <- ids[order(ids, method = "radix")]
  if (!length(ids)) {
    attributes <- as.data.frame(setNames(rep(list(character()), length(fields)), fields), stringsAsFactors = FALSE)
    empty <- sf::st_sf(cbind(data.frame(source_entity_id = character()), attributes), geometry = sf::st_sfc(crs = 5186L))
    return(empty)
  }
  fields <- unique(as.character(fields))
  select <- c(
    paste0(sql_identifier(source$source_id_column), " AS source_entity_id"),
    vapply(fields, sql_identifier, character(1L)),
    "geom"
  )
  chunks <- split(ids, ceiling(seq_along(ids) / as.integer(chunk_size)))
  values <- lapply(chunks, function(chunk) {
    query <- paste0(
      "SELECT ", paste(select, collapse = ", "), " FROM ", sql_identifier(source$layer),
      " WHERE ", sql_identifier(source$source_id_column), " IN (",
      paste(vapply(chunk, sql_string, character(1L)), collapse = ","), ")"
    )
    sf::st_read(source$path, query = query, quiet = TRUE, stringsAsFactors = FALSE, int64_as_string = TRUE)
  })
  value <- do.call(rbind, values)
  value$source_entity_id <- as.character(value$source_entity_id)
  if (nrow(value) != length(ids) || anyDuplicated(value$source_entity_id) || !setequal(value$source_entity_id, ids)) {
    stop("Source ID lookup was incomplete or duplicated for ", source$role, call. = FALSE)
  }
  value[order(value$source_entity_id, method = "radix"), , drop = FALSE]
}

sql_identifier <- function(x) paste0('"', gsub('"', '""', x, fixed = TRUE), '"')

sql_string <- function(x) paste0("'", gsub("'", "''", x, fixed = TRUE), "'")

wkb_fingerprint <- function(wkb) {
  vapply(wkb, digest::digest, character(1L), algo = "sha256", serialize = FALSE)
}

write_standard_geoparquet <- function(value, path, config) {
  intermediate <- tempfile(fileext = ".wkb.parquet", tmpdir = dirname(path))
  on.exit(if (file.exists(intermediate)) unlink(intermediate), add = TRUE)
  arrow::write_parquet(
    value, intermediate,
    compression = config$scientific$writer$compression,
    use_dictionary = TRUE, chunk_size = as.integer(config$scientific$writer$row_group_size)
  )
  args <- c(
    config$writer_file, "write", "--input", intermediate, "--output", path,
    "--geometry-column", config$scientific$writer$primary_geometry_column,
    "--epsg", as.character(config$scientific$processing_epsg),
    "--compression", config$scientific$writer$compression,
    "--row-group-size", as.character(config$scientific$writer$row_group_size)
  )
  output <- system2(research_python_executable(), args, stdout = TRUE, stderr = TRUE)
  status <- attr(output, "status") %||% 0L
  if (status != 0L || !length(output)) stop("GeoParquet writer failed: ", paste(output, collapse = " | "), call. = FALSE)
  jsonlite::fromJSON(tail(output, 1L), simplifyVector = FALSE)
}
