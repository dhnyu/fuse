# §3.1. Membership in the observation window.
empty_membership_table <- function() {
  data.frame(
    scene_id = character(), scene_footprint_id = character(), split = character(),
    entity_type = character(), source_entity_id = character(), source_layer = character(),
    membership_predicate_version = character(), branch_id = character(),
    source_artifact_id = character(), scene_index_id = character(), scope_id = character(),
    stringsAsFactors = FALSE
  )
}

exact_membership_pairs <- function(scenes, entities, role, spec) {
  if (!nrow(entities)) {
    return(empty_membership_table())
  }
  # DE-9IM interior/interior contact is equivalent to positive retained area
  # for polygons and positive retained length for lines against a polygon scene.
  hits <- if (identical(role, "poi")) {
    sf::st_intersects(scenes, entities)
  } else {
    sf::st_relate(scenes, entities, pattern = "T********")
  }
  scene_index <- rep(seq_along(hits), lengths(hits))
  entity_index <- unlist(hits, use.names = FALSE)
  if (!length(entity_index)) {
    return(empty_membership_table())
  }
  source <- spec$sources[[role]]
  result <- data.frame(
    scene_id = scenes$scene_id[scene_index],
    scene_footprint_id = scenes$scene_footprint_id[scene_index],
    split = scenes$split[scene_index],
    entity_type = source$entity_type,
    source_entity_id = entities$source_entity_id[entity_index],
    source_layer = source$layer,
    membership_predicate_version = spec$membership_contract$version,
    branch_id = spec$branch_id,
    source_artifact_id = source$source_artifact_id,
    scene_index_id = spec$scene_index_id,
    scope_id = spec$scope_id,
    stringsAsFactors = FALSE
  )
  result <- result[order(result$scene_id, result$entity_type, result$source_entity_id, method = "radix"), , drop = FALSE]
  rownames(result) <- NULL
  if (anyDuplicated(result[c("scene_id", "entity_type", "source_entity_id")])) {
    stop("Duplicate exact membership row in ", role, call. = FALSE)
  }
  result
}

membership_scene_sf <- function(spec) {
  records <- spec$scenes
  geometry <- lapply(records, function(x) {
    sf::st_polygon(list(matrix(c(
      x$xmin, x$ymin, x$xmax, x$ymin, x$xmax, x$ymax,
      x$xmin, x$ymax, x$xmin, x$ymin
    ), ncol = 2L, byrow = TRUE)))
  })
  sf::st_sf(
    scene_id = vapply(records, `[[`, character(1L), "scene_id"),
    scene_footprint_id = vapply(records, `[[`, character(1L), "scene_footprint_id"),
    split = vapply(records, `[[`, character(1L), "split"),
    geometry = sf::st_sfc(geometry, crs = 5186L)
  )
}

membership_thread_state <- function() {
  variables <- c(native_thread_environment_variables(), "ARROW_NUM_THREADS")
  list(environment = Sys.getenv(variables, unset = NA_character_), data_table = data.table::getDTthreads())
}

proc_io_snapshot <- function() {
  path <- "/proc/self/io"
  if (!file.exists(path)) {
    return(list(read_bytes = NA_real_, write_bytes = NA_real_))
  }
  lines <- readLines(path, warn = FALSE)
  value <- function(key) as.numeric(sub("^[^:]+:[[:space:]]*", "", grep(paste0("^", key, ":"), lines, value = TRUE)))
  list(read_bytes = value("read_bytes"), write_bytes = value("write_bytes"))
}

proc_max_rss_kb <- function() {
  lines <- readLines("/proc/self/status", warn = FALSE)
  line <- grep("^VmHWM:", lines, value = TRUE)
  if (!length(line)) {
    return(NA_real_)
  }
  as.numeric(gsub("[^0-9]", "", line[[1L]]))
}

read_membership_candidates <- function(source, scenes) {
  id <- gsub('"', '""', source$source_id_column, fixed = TRUE)
  layer <- gsub('"', '""', source$layer, fixed = TRUE)
  filter <- sf::st_as_text(sf::st_union(sf::st_geometry(scenes)))
  query <- sprintf('SELECT "%s" AS source_entity_id, geom FROM "%s"', id, layer)
  value <- sf::st_read(source$path, query = query, wkt_filter = filter, quiet = TRUE, stringsAsFactors = FALSE)
  value$source_entity_id <- as.character(value$source_entity_id)
  value
}

restore_membership_threads <- function(state) {
  missing <- names(state$environment)[is.na(state$environment)]
  present <- state$environment[!is.na(state$environment)]
  if (length(missing)) Sys.unsetenv(missing)
  if (length(present)) do.call(Sys.setenv, as.list(present))
  data.table::setDTthreads(state$data_table)
  invisible(NULL)
}

set_membership_threads <- function(threads = 1L) {
  threads <- assert_positive_integer(threads, "membership threads")
  variables <- c(native_thread_environment_variables(), "ARROW_NUM_THREADS")
  do.call(Sys.setenv, as.list(setNames(rep(as.character(threads), length(variables)), variables)))
  data.table::setDTthreads(threads)
  invisible(threads)
}

validate_membership_candidates <- function(value, role, geometry_policy) {
  if (!nrow(value)) {
    return(list(invalid = 0L, empty = 0L, geometry_collection = 0L))
  }
  if (anyNA(value$source_entity_id) || any(!nzchar(value$source_entity_id)) || anyDuplicated(value$source_entity_id)) {
    stop("Missing or duplicate source ID in ", role, " candidate set", call. = FALSE)
  }
  empty <- sf::st_is_empty(value)
  valid <- sf::st_is_valid(value)
  types <- as.character(sf::st_geometry_type(value))
  collection <- types == "GEOMETRYCOLLECTION"
  if (any(empty) || any(!valid) || any(collection)) {
    stop(sprintf(
      "Unsupported %s candidate geometry: empty=%d invalid=%d collection=%d",
      role, sum(empty), sum(!valid), sum(collection)
    ), call. = FALSE)
  }
  allowed <- switch(role,
    building = c("POLYGON", "MULTIPOLYGON"),
    road = c("LINESTRING", "MULTILINESTRING"),
    poi = c("POINT", "MULTIPOINT")
  )
  if (any(!types %in% allowed)) stop("Unexpected ", role, " geometry type", call. = FALSE)
  list(invalid = 0L, empty = 0L, geometry_collection = 0L)
}
