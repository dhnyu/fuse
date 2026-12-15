# §3.1. Shared scene IDs for vectors, rasters and §3.3 relations.
observe_scenes <- function(config, sources) {
  state <- membership_thread_state()
  on.exit(restore_membership_threads(state), add = TRUE)
  set_membership_threads(1L)
  paths <- yaml::read_yaml("config/research_paths.yml")
  manifest <- jsonlite::read_json(paths$inputs$study_manifest)
  stopifnot(manifest$status == "PASS", config$width_m %in% 500, length(config$centers) > 0)
  for (role in c("building", "road", "poi", "landcover", "dem")) {
    record <- manifest$outputs[[role]]
    stopifnot(identical(record$path, paths$inputs[[role]]), identical(sha256_file(record$path), record$sha256))
  }
  binding <- list(config = config, inputs = manifest$outputs, sources = as.list(tools::md5sum(sources)))
  key <- digest::digest(binding, algo = "sha256")
  root <- file.path(config$output_root, "geographic", key)
  dir.create(root, recursive = TRUE, showWarnings = FALSE)
  final <- file.path(root, "observations.rds")
  if (file.exists(final)) {
    return(final)
  }
  centers <- config$centers
  records <- lapply(centers, function(c) {
    stopifnot(c$split %in% c("training", "validation", "evaluation"), is.finite(c$center_x), is.finite(c$center_y))
    id <- c$scene_id
    if (is.null(id)) id <- short_hash_id("scene_", list(center = c(c$center_x, c$center_y), width = config$width_m, dataset = config$dataset_id))
    list(
      scene_id = id, scene_footprint_id = paste0(id, "_footprint"), split = c$split, xmin = c$center_x - config$width_m / 2,
      xmax = c$center_x + config$width_m / 2, ymin = c$center_y - config$width_m / 2, ymax = c$center_y + config$width_m / 2
    )
  })
  spec <- list(
    scenes = records, branch_id = key, scope_id = config$dataset_id, scene_index_id = key,
    membership_dataset_id = key, observation_dataset_id = key, membership_contract = list(version = "1.0.0"), sources = list()
  )
  scenes <- membership_scene_sf(spec)
  mc <- list(scientific = yaml::read_yaml("config/membership.yml"))
  oc <- list(scientific = yaml::read_yaml("config/vector_observation.yml"))
  rc <- list(scientific = yaml::read_yaml("config/raster_observation.yml"))
  relc <- list(scientific = yaml::read_yaml("config/relation_graph.yml"))
  for (role in c("building", "road", "poi")) {
    definition <- mc$scientific$sources[[role]]
    spec$sources[[role]] <- list(
      path = paths$inputs[[role]], layer = definition$source_layer,
      source_id_column = definition$source_id_column, entity_type = c(building = "B", road = "R", poi = "P")[[role]],
      source_artifact_id = manifest$outputs[[role]]$sha256
    )
  }
  candidate <- lapply(names(spec$sources), function(role) {
    v <- read_membership_candidates(spec$sources[[role]], scenes)
    validate_membership_candidates(v, role, mc$scientific$geometry_policy)
    v
  })
  names(candidate) <- names(spec$sources)
  memberships <- data.table::rbindlist(lapply(names(candidate), function(role) exact_membership_pairs(scenes, candidate[[role]], role, spec)))
  members <- assign_local_entity_ids(memberships, oc)
  observed <- lapply(names(candidate), function(role) {
    rows <- members[entity_type == spec$sources[[role]]$entity_type]
    source <- read_source_entities_by_id(spec$sources[[role]], rows$source_entity_id, observation_source_fields(oc, role))
    build_role_observations(role, rows, source, scenes, spec, oc)
  })
  names(observed) <- names(candidate)
  sf_observed <- lapply(observed, function(value) {
    geometry <- sf::st_as_sfc(structure(value$observed_geometry, class = "WKB"), crs = 5186)
    value <- data.table::copy(value)
    value[, observed_geometry := NULL]
    sf::st_sf(value, geometry = geometry)
  })
  lc <- terra::rast(paths$inputs$landcover)
  dem <- terra::rast(paths$inputs$dem)
  stopifnot(terra::crs(lc, describe = TRUE)$code == "5186", terra::crs(dem, describe = TRUE)$code == "5186")
  context <- build_object_raster_context(sf_observed, lc, dem, key, key, rc)
  landcover <- lapply(records, function(scene) scene_landcover_observation(lc, scene, rc))
  elevation <- lapply(records, function(scene) scene_dem_observation(dem, scene, rc))
  entities <- relation_entity_table(sf_observed)
  node_ids <- unique(c(entities$F_NODE, entities$T_NODE))
  node_ids <- node_ids[!is.na(node_ids)]
  nodes <- read_relation_node_positions(paths$inputs$road, node_ids)
  relations <- lapply(records, function(scene) build_scene_relations(relation_scene_sf(entities[scene_id == scene$scene_id]), nodes, scene, spec, key, relc)$edges)
  edges <- data.table::rbindlist(relations)
  topology <- topology_rows(sf_observed$road, nodes, list(sources = list(road = list(sha256 = manifest$outputs$road$sha256)), branch_id = key), key, list(config = relc$scientific))
  counts <- members[, .N, by = .(scene_id, entity_type)]
  stopifnot(
    !anyDuplicated(members[, .(scene_id, local_entity_id)]), all(c("B", "R", "P") %in% members$entity_type),
    nrow(context) == nrow(members), all(vapply(landcover, function(x) identical(dim(x$composition), c(22L, 100L, 100L)), logical(1)))
  )
  # Persist numeric arrays/grid bounds only, never live terra external pointers.
  for (i in seq_along(landcover)) {
    landcover[[i]]$target <- NULL
    elevation[[i]]$target <- NULL
  }
  payload <- list(
    binding = binding, scenes = scenes, scene_records = records, membership = members, observed = observed,
    object_environment = context, relations = edges, topology = topology, landcover = landcover, dem = elevation,
    scope = "preprocessed-source execution; geographic observations; no prepared/training acceptance"
  )
  stage <- file.path(root, "observations.stage.rds")
  saveRDS(payload, stage)
  stopifnot(nrow(readRDS(stage)$membership) == nrow(members))
  stopifnot(file.rename(stage, final))
  final
}
