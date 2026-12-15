# §3.3.2. Relational neighborhoods.
build_scene_relations <- function(scene, node_positions, scene_spec, spec, relation_dataset_id, config) {
  classification <- classify_relation_pois(scene, config)
  sn <- scene_sn_edges(scene, classification$state, config)
  containment <- scene_containment_edges(classification, config)
  intersection <- scene_intersection_edges(scene, config)
  connectivity <- scene_connectivity_edges(scene, node_positions, scene_spec, config)
  long <- data.table::rbindlist(list(sn$edges, containment, intersection, connectivity), use.names = TRUE)
  edges <- collapse_relation_edges(long, scene, scene_spec, spec, relation_dataset_id, config)
  list(
    edges = edges, classification = classification,
    sn_candidate_count = sn$candidate_count, sn_retained_selection_count = sn$retained_selection_count
  )
}

classify_relation_pois <- function(scene, config) {
  state <- ifelse(scene$entity_type == "P", "P_out", scene$entity_type)
  host <- data.table::data.table(
    poi_local_entity_id = integer(), host_building_local_entity_id = integer(),
    host_candidate_count = integer(), host_tie = logical()
  )
  p <- which(scene$entity_type == "P")
  b <- which(scene$entity_type == "B")
  if (length(p) && length(b)) {
    candidates <- sf::st_within(scene[p, ], scene[b, ], sparse = TRUE)
    rows <- lapply(seq_along(candidates), function(i) {
      if (!length(candidates[[i]])) {
        return(NULL)
      }
      building <- b[candidates[[i]]]
      area <- scene$observed_area_m2[building]
      order_index <- order(area, scene$source_entity_id[building], scene$local_entity_id[building], method = "radix")
      chosen <- building[order_index[[1L]]]
      minimum <- min(area)
      data.table::data.table(
        poi_local_entity_id = as.integer(scene$local_entity_id[p[[i]]]),
        host_building_local_entity_id = as.integer(scene$local_entity_id[chosen]),
        host_candidate_count = length(building),
        host_tie = sum(abs(area - minimum) <= .Machine$double.eps * max(1, minimum)) > 1L
      )
    })
    host <- data.table::rbindlist(rows)
    if (nrow(host)) state[match(host$poi_local_entity_id, scene$local_entity_id)] <- "P_in"
  }
  list(state = state, host = host)
}

collapse_relation_edges <- function(long, scene, scene_spec, spec, relation_dataset_id, config) {
  if (!nrow(long)) {
    return(relation_empty_output_table())
  }
  value <- long[, .(
    relation_mask = Reduce(bitwOr, unique(as.integer(relation_bit))),
    distance_m = if (any(relation_bit == relation_bit_values(config)[["SN"]])) min(distance_m[relation_bit == relation_bit_values(config)[["SN"]]], na.rm = TRUE) else NA_real_,
    sn_source_rank = if (any(!is.na(sn_source_rank))) min(sn_source_rank, na.rm = TRUE) else NA_integer_,
    sn_destination_rank = if (any(!is.na(sn_destination_rank))) min(sn_destination_rank, na.rm = TRUE) else NA_integer_,
    host_building_local_entity_id = if (any(!is.na(host_building_local_entity_id))) unique(na.omit(host_building_local_entity_id))[[1L]] else NA_integer_,
    shared_original_node_id = if (any(!is.na(shared_original_node_id))) paste(sort(unique(na.omit(shared_original_node_id)), method = "radix"), collapse = "|") else NA_character_
  ), by = .(source_local_entity_id, destination_local_entity_id)]
  meta <- data.table::as.data.table(sf::st_drop_geometry(scene))[, .(local_entity_id, entity_type)]
  value[, source_entity_type := meta$entity_type[match(source_local_entity_id, meta$local_entity_id)]]
  value[, destination_entity_type := meta$entity_type[match(destination_local_entity_id, meta$local_entity_id)]]
  bits <- relation_bit_values(config)
  value[, `:=`(
    scene_id = scene_spec$scene_id, scene_footprint_id = scene_spec$scene_footprint_id, split = scene_spec$split,
    has_sn = bitwAnd(relation_mask, bits[["SN"]]) != 0L,
    has_cnt = bitwAnd(relation_mask, bits[["CNT"]]) != 0L,
    has_wit = bitwAnd(relation_mask, bits[["WIT"]]) != 0L,
    has_int = bitwAnd(relation_mask, bits[["INT"]]) != 0L,
    has_con = bitwAnd(relation_mask, bits[["CON"]]) != 0L,
    directed = bitwAnd(relation_mask, bitwOr(bits[["CNT"]], bits[["WIT"]])) != 0L,
    relation_contract_version = config$scientific$relation_contract_version,
    vector_observation_dataset_id = spec$observation_dataset_id,
    relation_dataset_id = relation_dataset_id, branch_id = spec$branch_id
  )]
  value[, edge_id := vapply(seq_len(.N), function(i) {
    short_hash_id("red_", list(
      scene_id = scene_id[[i]], source_local_entity_id = source_local_entity_id[[i]],
      destination_local_entity_id = destination_local_entity_id[[i]], relation_mask = relation_mask[[i]]
    ))
  }, character(1L))]
  columns <- relation_edge_columns()
  data.table::setcolorder(value, columns)
  data.table::setorder(value, scene_id, source_local_entity_id, destination_local_entity_id, relation_mask)
  value[]
}

read_relation_node_positions <- function(road_path, node_ids, chunk_size = 1000L) {
  ids <- sort(unique(as.character(node_ids)), method = "radix")
  ids <- ids[!is.na(ids) & nzchar(ids)]
  if (!length(ids)) {
    return(data.table::data.table(node_id = character(), x = numeric(), y = numeric()))
  }
  chunks <- split(ids, ceiling(seq_along(ids) / as.integer(chunk_size)))
  nodes <- lapply(chunks, function(chunk) {
    sf::st_read(
      road_path,
      query = paste0(
        "SELECT NODE_ID AS node_id, geom FROM nodes WHERE NODE_ID IN (",
        paste(vapply(chunk, sql_string, character(1L)), collapse = ","), ")"
      ),
      quiet = TRUE, stringsAsFactors = FALSE, int64_as_string = TRUE
    )
  })
  nodes <- do.call(rbind, nodes)
  if (sf::st_crs(nodes)$epsg != 5186L || any(sf::st_is_empty(nodes)) || any(!sf::st_is_valid(nodes)) ||
    anyDuplicated(nodes$node_id) || !setequal(nodes$node_id, ids)) {
    stop("Original road-node geometry contract failed", call. = FALSE)
  }
  xy <- sf::st_coordinates(nodes)
  data.table::data.table(node_id = as.character(nodes$node_id), x = xy[, "X"], y = xy[, "Y"])[order(node_id)]
}

relation_bit_values <- function(config) {
  raw <- unlist(config$scientific$relations$bits)
  setNames(bitwShiftL(1L, as.integer(raw)), names(raw))
}

relation_edge_columns <- function() {
  c(
    "scene_id", "scene_footprint_id", "split", "edge_id",
    "source_local_entity_id", "destination_local_entity_id", "source_entity_type", "destination_entity_type",
    "relation_mask", "has_sn", "has_cnt", "has_wit", "has_int", "has_con", "directed",
    "distance_m", "sn_source_rank", "sn_destination_rank", "host_building_local_entity_id",
    "shared_original_node_id", "relation_contract_version", "vector_observation_dataset_id",
    "relation_dataset_id", "branch_id"
  )
}

relation_empty_edges <- function() {
  data.table::data.table(
    source_local_entity_id = integer(), destination_local_entity_id = integer(),
    relation_bit = integer(), distance_m = numeric(), sn_source_rank = integer(),
    sn_destination_rank = integer(), host_building_local_entity_id = integer(),
    shared_original_node_id = character()
  )
}

relation_empty_output_table <- function() {
  value <- data.table::data.table(
    scene_id = character(), scene_footprint_id = character(), split = character(), edge_id = character(),
    source_local_entity_id = integer(), destination_local_entity_id = integer(),
    source_entity_type = character(), destination_entity_type = character(), relation_mask = integer(),
    has_sn = logical(), has_cnt = logical(), has_wit = logical(), has_int = logical(), has_con = logical(), directed = logical(),
    distance_m = numeric(), sn_source_rank = integer(), sn_destination_rank = integer(),
    host_building_local_entity_id = integer(), shared_original_node_id = character(),
    relation_contract_version = character(), vector_observation_dataset_id = character(),
    relation_dataset_id = character(), branch_id = character()
  )
  columns <- relation_edge_columns()
  value[, ..columns]
}

relation_entity_table <- function(observations) {
  roles <- c(building = "B", road = "R", poi = "P")
  values <- lapply(names(roles), function(role) {
    x <- observations[[role]]
    data.table::data.table(
      scene_id = x$scene_id, scene_footprint_id = x$scene_footprint_id, split = x$split,
      entity_type = roles[[role]], source_entity_id = x$source_entity_id,
      local_entity_id = as.integer(x$local_entity_id),
      observed_area_m2 = if (role == "building") as.numeric(x$observed_area_m2) else NA_real_,
      F_NODE = if (role == "road") as.character(x$F_NODE) else NA_character_,
      T_NODE = if (role == "road") as.character(x$T_NODE) else NA_character_,
      source_f_node_endpoint_retained = if (role == "road") as.logical(x$source_f_node_endpoint_retained) else NA,
      source_t_node_endpoint_retained = if (role == "road") as.logical(x$source_t_node_endpoint_retained) else NA,
      geometry = I(sf::st_geometry(x))
    )
  })
  value <- data.table::rbindlist(values, use.names = TRUE)
  data.table::setorder(value, scene_id, local_entity_id)
  if (anyDuplicated(value[, .(scene_id, local_entity_id)])) stop("I10 local entity IDs are not scene-unique", call. = FALSE)
  value
}

relation_expected_applicability <- function() {
  list(
    B = list(B = c("SN", "INT"), R = c("SN", "INT"), P_in = "CNT", P_out = "SN"),
    R = list(B = c("SN", "INT"), R = c("SN", "INT", "CON"), P_in = character(), P_out = "SN"),
    P_in = list(B = "WIT", R = character(), P_in = character(), P_out = character()),
    P_out = list(B = "SN", R = "SN", P_in = character(), P_out = "SN")
  )
}

relation_scene_sf <- function(entities) {
  geometry <- sf::st_sfc(unclass(entities$geometry), crs = 5186L)
  attributes <- as.data.frame(entities[, !"geometry"])
  sf::st_sf(attributes, observed_geometry = geometry, crs = 5186L)
}

scene_connectivity_edges <- function(scene, node_positions, scene_spec, config) {
  bits <- relation_bit_values(config)
  roads <- which(scene$entity_type == "R")
  if (length(roads) < 2L) {
    return(relation_empty_edges())
  }
  endpoints <- unique(data.table::rbindlist(list(
    data.table::data.table(local_entity_id = scene$local_entity_id[roads], node_id = scene$F_NODE[roads]),
    data.table::data.table(local_entity_id = scene$local_entity_id[roads], node_id = scene$T_NODE[roads])
  )))
  endpoints <- node_positions[endpoints, on = .(node_id)]
  if (anyNA(endpoints$x) || anyNA(endpoints$y)) stop("Road branch has dangling or missing original node position", call. = FALSE)
  endpoints <- endpoints[
    x >= as.numeric(scene_spec$xmin) & x <= as.numeric(scene_spec$xmax) &
      y >= as.numeric(scene_spec$ymin) & y <= as.numeric(scene_spec$ymax)
  ]
  if (!nrow(endpoints)) {
    return(relation_empty_edges())
  }
  pairs <- endpoints[,
    {
      ids <- sort(unique(as.integer(local_entity_id)))
      if (length(ids) < 2L) {
        NULL
      } else {
        combination <- utils::combn(ids, 2L)
        data.table::data.table(first = combination[1L, ], second = combination[2L, ], shared = node_id[[1L]])
      }
    },
    by = node_id
  ]
  if (!nrow(pairs)) {
    return(relation_empty_edges())
  }
  pairs <- pairs[, .(shared_original_node_id = paste(sort(unique(shared), method = "radix"), collapse = "|")), by = .(first, second)]
  make <- function(source, destination) {
    data.table::data.table(
      source_local_entity_id = as.integer(source), destination_local_entity_id = as.integer(destination),
      relation_bit = bits[["CON"]], distance_m = NA_real_, sn_source_rank = NA_integer_, sn_destination_rank = NA_integer_,
      host_building_local_entity_id = NA_integer_, shared_original_node_id = pairs$shared_original_node_id
    )
  }
  data.table::rbindlist(list(make(pairs$first, pairs$second), make(pairs$second, pairs$first)))
}

scene_containment_edges <- function(classification, config) {
  host <- classification$host
  if (!nrow(host)) {
    return(relation_empty_edges())
  }
  bits <- relation_bit_values(config)
  data.table::rbindlist(list(
    data.table::data.table(
      source_local_entity_id = host$host_building_local_entity_id,
      destination_local_entity_id = host$poi_local_entity_id,
      relation_bit = bits[["CNT"]], distance_m = NA_real_, sn_source_rank = NA_integer_, sn_destination_rank = NA_integer_,
      host_building_local_entity_id = host$host_building_local_entity_id, shared_original_node_id = NA_character_
    ),
    data.table::data.table(
      source_local_entity_id = host$poi_local_entity_id,
      destination_local_entity_id = host$host_building_local_entity_id,
      relation_bit = bits[["WIT"]], distance_m = NA_real_, sn_source_rank = NA_integer_, sn_destination_rank = NA_integer_,
      host_building_local_entity_id = host$host_building_local_entity_id, shared_original_node_id = NA_character_
    )
  ))
}

scene_intersection_edges <- function(scene, config) {
  bits <- relation_bit_values(config)
  physical <- which(scene$entity_type %in% c("B", "R"))
  if (length(physical) < 2L) {
    return(relation_empty_edges())
  }
  hits <- sf::st_intersects(scene[physical, ], scene[physical, ], sparse = TRUE)
  pair <- data.table::rbindlist(lapply(seq_along(hits), function(i) {
    destination <- hits[[i]][hits[[i]] > i]
    if (!length(destination)) {
      return(NULL)
    }
    data.table::data.table(first = physical[[i]], second = physical[destination])
  }))
  if (!nrow(pair)) {
    return(relation_empty_edges())
  }
  first <- as.integer(scene$local_entity_id[pair$first])
  second <- as.integer(scene$local_entity_id[pair$second])
  make <- function(source, destination) {
    data.table::data.table(
      source_local_entity_id = source, destination_local_entity_id = destination,
      relation_bit = bits[["INT"]], distance_m = NA_real_, sn_source_rank = NA_integer_, sn_destination_rank = NA_integer_,
      host_building_local_entity_id = NA_integer_, shared_original_node_id = NA_character_
    )
  }
  data.table::rbindlist(list(make(first, second), make(second, first)))
}

scene_sn_edges <- function(scene, state, config, candidate_block_size = 128L) {
  bits <- relation_bit_values(config)
  radius <- as.numeric(config$scientific$sn$radius_m)
  top_k <- as.integer(config$scientific$sn$top_k)
  tolerance <- as.numeric(config$scientific$sn$distance_tie_tolerance_m)
  selected <- list()
  candidate_count <- 0L
  position <- 0L
  for (source_state in c("B", "R", "P_in", "P_out")) {
    source <- which(state == source_state)
    destination <- which(state %in% sn_eligible_destination_states(source_state))
    if (!length(source) || !length(destination)) next
    blocks <- split(source, ceiling(seq_along(source) / as.integer(candidate_block_size)))
    for (block in blocks) {
      nearby <- sf::st_is_within_distance(scene[block, ], scene[destination, ], dist = radius, sparse = TRUE)
      destination_by_source <- lapply(seq_along(block), function(i) {
        value <- destination[nearby[[i]]]
        value[value != block[[i]]]
      })
      candidate_lengths <- lengths(destination_by_source)
      candidate_count <- candidate_count + sum(candidate_lengths)
      flat_destination <- unlist(destination_by_source, use.names = FALSE)
      flat_distance <- if (length(flat_destination)) {
        as.numeric(sf::st_distance(
          scene[rep(block, candidate_lengths), ], scene[flat_destination, ],
          by_element = TRUE
        ))
      } else {
        numeric()
      }
      cursor <- 0L
      for (i in seq_along(block)) {
        destination_index <- destination_by_source[[i]]
        if (!length(destination_index)) next
        positions <- seq.int(cursor + 1L, cursor + length(destination_index))
        distance <- flat_distance[positions]
        cursor <- cursor + length(destination_index)
        keep <- is.finite(distance) & distance <= radius
        destination_index <- destination_index[keep]
        distance <- distance[keep]
        if (!length(destination_index)) next
        distance_key <- round(distance / tolerance) * tolerance
        ordering <- order(distance_key, scene$local_entity_id[destination_index], method = "radix")
        ordering <- head(ordering, top_k)
        position <- position + 1L
        selected[[position]] <- data.table::data.table(
          source_local_entity_id = as.integer(scene$local_entity_id[block[[i]]]),
          destination_local_entity_id = as.integer(scene$local_entity_id[destination_index[ordering]]),
          distance_m = distance[ordering], sn_rank = seq_along(ordering)
        )
      }
    }
  }
  selected <- data.table::rbindlist(selected)
  if (!nrow(selected)) {
    return(list(edges = relation_empty_edges(), candidate_count = candidate_count, retained_selection_count = 0L))
  }
  selected[, pair_min := pmin(source_local_entity_id, destination_local_entity_id)]
  selected[, pair_max := pmax(source_local_entity_id, destination_local_entity_id)]
  pairs <- unique(selected[, .(pair_min, pair_max)])
  distance <- selected[, .(distance_m = min(distance_m)), by = .(pair_min, pair_max)]
  pairs <- distance[pairs, on = .(pair_min, pair_max)]
  forward <- selected[, .(pair_min, pair_max, selected_source = source_local_entity_id, sn_rank)]
  make_direction <- function(source, destination) {
    value <- data.table::data.table(
      pair_min = pairs$pair_min, pair_max = pairs$pair_max,
      source_local_entity_id = source, destination_local_entity_id = destination
    )
    source_rank <- forward[value, on = .(pair_min, pair_max, selected_source = source_local_entity_id), sn_rank]
    destination_rank <- forward[value, on = .(pair_min, pair_max, selected_source = destination_local_entity_id), sn_rank]
    data.table::data.table(
      source_local_entity_id = source, destination_local_entity_id = destination,
      relation_bit = bits[["SN"]], distance_m = pairs$distance_m,
      sn_source_rank = as.integer(source_rank), sn_destination_rank = as.integer(destination_rank),
      host_building_local_entity_id = NA_integer_, shared_original_node_id = NA_character_
    )
  }
  edges <- data.table::rbindlist(list(
    make_direction(pairs$pair_min, pairs$pair_max),
    make_direction(pairs$pair_max, pairs$pair_min)
  ))
  list(edges = edges, candidate_count = candidate_count, retained_selection_count = nrow(selected))
}

sn_eligible_destination_states <- function(source_state) {
  switch(source_state,
    B = c("B", "R", "P_out"),
    R = c("B", "R", "P_out"),
    P_in = character(),
    P_out = c("B", "R", "P_out"),
    character()
  )
}

observed_vertex_index <- function(geometry, x, y, tolerance) {
  coordinates <- sf::st_coordinates(geometry)
  if (!nrow(coordinates)) {
    return(NA_integer_)
  }
  distance <- sqrt((coordinates[, "X"] - x)^2 + (coordinates[, "Y"] - y)^2)
  if (min(distance) > tolerance) NA_integer_ else as.integer(which.min(distance) - 1L)
}

topology_rows <- function(roads, node_positions, branch, dataset_id, spec_cfg) {
  if (nrow(roads)) {
    rows <- data.table::rbindlist(lapply(seq_len(nrow(roads)), function(i) {
      road <- roads[i, ]
      ids <- c(as.character(road$F_NODE), as.character(road$T_NODE))
      positions <- node_positions[match(ids, node_id)]
      geometry <- sf::st_geometry(road)[[1L]]
      observed_wkb <- geometry_wkb(sf::st_sfc(geometry, crs = 5186L))[[1L]]
      mapping <- vapply(seq_along(ids), function(j) observed_vertex_index(geometry, positions$x[[j]], positions$y[[j]], spec_cfg$config$topology$vertex_tolerance_m), integer(1L))
      retained <- c(as.logical(road$source_f_node_endpoint_retained), as.logical(road$source_t_node_endpoint_retained))
      data.table::data.table(
        scene_id = road$scene_id, road_id = road$source_entity_id, road_local_entity_id = as.integer(road$local_entity_id),
        source_road_link_id = road$source_entity_id, road_type = road$ROAD_TYPE, road_hierarchy = road$ROAD_RANK,
        source_node_ids = paste(ids, collapse = "|"), source_node_offsets = "0|2", source_node_offset_start = 0L, source_node_offset_end = 2L,
        source_node_position = 0:1, source_node_id = ids, source_node_order = c("F", "T"), source_node_x_5186 = positions$x, source_node_y_5186 = positions$y,
        source_node_vertex_index = 0:1, observed_geometry_vertex_index = mapping, endpoint_internal_flag = "terminal",
        retained_visible_flag = retained, clipping_induced_endpoint_flag = !retained, chain_length = 2L,
        source_geometry_wkb = road$source_geometry_wkb, observed_geometry_wkb = list(observed_wkb, observed_wkb),
        topology_provenance = "seoul_R.gpkg:links(F_NODE,T_NODE)+nodes(NODE_ID)", source_identity_hash = branch$sources$road$sha256,
        topology_dataset_id = dataset_id, branch_id = branch$branch_id
      )
    }), use.names = TRUE)
    offsets <- unique(rows[, .(scene_id, road_local_entity_id, chain_length)])[order(scene_id, road_local_entity_id)]
    offsets[, source_node_offset_start := cumsum(data.table::shift(chain_length, fill = 0L)), by = scene_id]
    offsets[, source_node_offset_end := source_node_offset_start + chain_length]
    rows[, c("source_node_offset_start", "source_node_offset_end") := NULL]
    rows <- merge(
      rows,
      offsets[, .(scene_id, road_local_entity_id, source_node_offset_start, source_node_offset_end)],
      by = c("scene_id", "road_local_entity_id"),
      all.x = TRUE,
      sort = FALSE
    )
    rows[, source_node_offsets := paste(source_node_offset_start, source_node_offset_end, sep = "|")]
    data.table::setorder(rows, scene_id, road_local_entity_id, source_node_position)
  } else {
    rows <- data.table::data.table(
      scene_id = character(), road_id = character(), road_local_entity_id = integer(), source_road_link_id = character(),
      road_type = character(), road_hierarchy = character(), source_node_ids = character(), source_node_offsets = character(), source_node_offset_start = integer(),
      source_node_offset_end = integer(), source_node_position = integer(), source_node_id = character(), source_node_order = character(), source_node_x_5186 = numeric(),
      source_node_y_5186 = numeric(), source_node_vertex_index = integer(), observed_geometry_vertex_index = integer(), endpoint_internal_flag = character(),
      retained_visible_flag = logical(), clipping_induced_endpoint_flag = logical(), chain_length = integer(), source_geometry_wkb = list(), observed_geometry_wkb = list(),
      topology_provenance = character(), source_identity_hash = character(), topology_dataset_id = character(), branch_id = character()
    )
  }
  validate_topology_table(rows)
  rows
}

validate_topology_table <- function(rows) {
  required <- c(
    "scene_id", "road_local_entity_id", "source_node_position", "source_node_id",
    "source_node_offset_start", "source_node_offset_end", "chain_length", "road_type",
    "road_hierarchy", "source_node_x_5186", "source_node_y_5186"
  )
  if (!all(required %in% names(rows))) stop("P2 topology fields are incomplete", call. = FALSE)
  if (!nrow(rows)) {
    return(invisible(TRUE))
  }
  failures <- c(
    anyNA(rows[, ..required]), anyDuplicated(rows[, .(scene_id, road_local_entity_id, source_node_position)]) > 0L,
    any(rows$chain_length < 2L), any(rows$source_node_position < 0L | rows$source_node_position >= rows$chain_length),
    any(rows$source_node_offset_end - rows$source_node_offset_start != rows$chain_length),
    any(!is.finite(rows$source_node_x_5186) | !is.finite(rows$source_node_y_5186))
  )
  chain <- rows[, .(
    rows = .N, positions = data.table::uniqueN(source_node_position),
    minimum = min(source_node_position), maximum = max(source_node_position)
  ),
  by = .(scene_id, road_local_entity_id, chain_length)
  ]
  failures <- c(failures, any(chain$rows != chain$chain_length | chain$positions != chain$chain_length |
    chain$minimum != 0L | chain$maximum != chain$chain_length - 1L))
  if (any(failures)) stop("P2 source topology chain failed", call. = FALSE)
  invisible(TRUE)
}
