# GeoExt V1: current dissertation scene construction, object attributes,
# heterogeneous spatial relations and environmental encoders. Frozen contract:
# config/geoext_v1.json. This module never mutates accepted observations.
geoext_record <- function(value, total, valid = total, reason = NULL,
                          numerator = NULL, denominator = NULL) {
  if (is.null(value) && is.null(reason)) stop("Undefined descriptor without reason")
  if (!is.null(value) && (!is.null(reason) || any(!is.finite(value)))) stop("Invalid descriptor value")
  list(value = unname(value), total_count = as.integer(total), valid_count = as.integer(valid),
       null_reason = reason, numerator = numerator, denominator = denominator)
}

geoext_graph <- function(nodes, edges, channels) {
  ids <- nodes$local_entity_id; types <- nodes$entity_type; n <- length(ids)
  stopifnot(!anyDuplicated(ids), all(types %in% c("B", "R", "P")))
  a <- edges$source_local_entity_id; b <- edges$destination_local_entity_id
  mask <- as.integer(edges$relation_mask)
  src <- match(a, ids); dst <- match(b, ids)
  key <- paste(a, b, sep = ":"); rev <- match(paste(b, a, sep = ":"), key)
  if (anyNA(src) || anyNA(dst) || anyNA(rev) || anyDuplicated(key) || any(a == b) ||
      anyNA(mask) || any(mask <= 0 | mask > 31)) stop("Invalid graph identity/mask/reciprocal")
  has <- function(bit) bitwAnd(mask, bit) != 0L
  if (any(bitwAnd(mask, 25L) != bitwAnd(mask[rev], 25L)) ||
      any(has(2L) != (bitwAnd(mask[rev], 4L) != 0L)) ||
      any(has(4L) != (bitwAnd(mask[rev], 2L) != 0L))) stop("Inverse relation mismatch")
  if (any(has(2L) & !(types[src] == "B" & types[dst] == "P")) ||
      any(has(4L) & !(types[src] == "P" & types[dst] == "B")) ||
      any(has(8L) & !(types[src] %in% c("B", "R") & types[dst] %in% c("B", "R"))) ||
      any(has(16L) & !(types[src] == "R" & types[dst] == "R"))) stop("Inapplicable graph relation")
  host_poi <- b[has(2L)]; host_b <- a[has(2L)]
  if (anyDuplicated(host_poi)) stop("Multiple hosts for one contained POI")
  if (any(has(1L) & (a %in% host_poi | b %in% host_poi))) stop("Contained POI has SN")
  role <- types; role[role == "P"] <- "Pout"; role[ids %in% host_poi] <- "Pin"
  # Exactly one unordered geographic pair; CNT/WIT are one host event.
  keep <- a < b; u <- src[keep]; v <- dst[keep]; um <- mask[keep]
  E <- sum(keep); degree <- tabulate(c(u, v), nbins = n)
  stopifnot(sum(degree) == nrow(edges), 2 * E == nrow(edges))
  components <- function(indices, left, right) {
    if (!length(indices)) return(c(count = 0L, largest = 0L))
    g <- igraph::make_empty_graph(length(indices), directed = FALSE)
    if (length(left)) g <- igraph::add_edges(g, as.vector(rbind(match(left, indices), match(right, indices))))
    cc <- igraph::components(g)$csize
    c(count = length(cc), largest = max(cc))
  }
  cc <- components(seq_len(n), u, v)
  roads <- which(types == "R"); con <- bitwAnd(um, 16L) != 0L
  cr <- components(roads, u[con], v[con])
  out <- list(); add <- function(k, value) out[[paste0("geoext_v1.", k)]] <<- value
  counts <- as.list(table(factor(role, levels = c("B", "R", "Pout", "Pin"))))
  names(counts) <- c("B", "R", "Pout", "Pin")
  event_counts <- list()
  for (ch in channels) {
    parts <- strsplit(ch, "_", fixed = TRUE)[[1]]; r <- parts[1]; t1 <- parts[2]; t2 <- parts[3]
    bit <- switch(r, SN = 1L, INT = 8L, CON = 16L)
    matching <- (role[u] == t1 & role[v] == t2) | (role[u] == t2 & role[v] == t1)
    m <- sum(matching & bitwAnd(um, bit) != 0L)
    n1 <- counts[[t1]]; n2 <- counts[[t2]]
    eligible <- n1 > 0 && n2 > 0; den <- if (t1 == t2) n1 else n1 + n2
    add(paste0("relation_endpoint_intensity.", ch), geoext_record(
      if (eligible) 2 * m / den else NULL, den, if (eligible) den else 0L,
      if (!eligible) "absent_endpoint_type" else NULL, 2 * m, den))
    event_counts[[ch]] <- list(m = m, n_a = n1, n_b = n2,
      possible_pairs = if (t1 == t2) n1 * (n1 - 1) / 2 else n1 * n2)
  }
  add("union_degree_sd", geoext_record(if (n >= 2) sqrt(mean((degree - mean(degree))^2)) else NULL,
      n, if (n >= 2) n else 0L, if (n < 2) "insufficient_objects" else NULL,
      if (n) sum((degree - mean(degree))^2) else 0, n))
  add("union_isolated_fraction", geoext_record(if (n) mean(degree == 0) else NULL, n, n,
      if (!n) "empty_scene" else NULL, sum(degree == 0), n))
  add("union_lcc_fraction", geoext_record(if (n) cc['largest'] / n else NULL, n, n,
      if (!n) "empty_scene" else NULL, unname(cc['largest']), n))
  nr <- length(roads)
  add("road_con_lcc_fraction", geoext_record(if (nr) cr['largest'] / nr else NULL, nr, nr,
      if (!nr) "absent_endpoint_type" else NULL, unname(cr['largest']), nr))
  np <- sum(types == "P"); M <- length(host_poi)
  add("poi_contained_fraction", geoext_record(if (np) M / np else NULL, np, np,
      if (!np) "absent_endpoint_type" else NULL, M, np))
  h <- tabulate(match(host_b, ids[types == "B"]), nbins = sum(types == "B"))
  same <- sum(h * (h - 1))
  add("contained_poi_same_host_probability", geoext_record(if (M >= 2) same / (M * (M - 1)) else NULL,
      M, if (M >= 2) M else 0L, if (M < 2) "insufficient_contained_pois" else NULL, same, M * (M - 1)))
  # Even if not promoted, preserve INT RR count and both asymmetric overlaps as QC.
  rr <- types[u] == "R" & types[v] == "R"; inter <- bitwAnd(um, 8L) != 0L
  qc <- list(N = n, E = E, B = sum(types == "B"), R = nr, P = np, Pout = counts$Pout, Pin = M,
    union_degree_sum = sum(degree), union_degree_max = max(c(0, degree)), union_components = unname(cc['count']),
    union_largest_component = unname(cc['largest']), con_components = unname(cr['count']), con_largest_component = unname(cr['largest']),
    cnt_count = M, wit_count = sum(has(4L)), sn_events = sum(bitwAnd(um, 1L) != 0L),
    int_events = sum(inter), con_events = sum(con), host_count = sum(h > 0),
    same_host_numerator = same, INT_R_R_count = sum(rr & inter), CON_R_R_count = sum(con),
    INT_R_R_without_CON = sum(rr & inter & !con), CON_R_R_without_INT = sum(con & !inter),
    endpoint_events = event_counts)
  list(descriptors = out, qc = qc)
}

geoext_attributes <- function(B, P, vocabularies) {
  out <- list(); qc <- list()
  g <- B$observed_gross_floor_area_m2
  known <- is.finite(B$A14) & B$A14 > 0 & !B$A14_is_unavailable
  if (any(!is.finite(B$source_area_m2) | B$source_area_m2 <= 0 | !is.finite(B$observed_area_m2) |
          B$observed_area_m2 <= 0 | B$observed_area_m2 > B$source_area_m2 + 1e-4)) stop("GFA area support")
  if (any(known & (!is.finite(g) | g <= 0)) || any(!known & !is.na(g)) ||
      any(abs(g[known] - B$A14[known] * B$observed_area_m2[known] / B$source_area_m2[known]) >
          1e-6 + 1e-10 * abs(g[known]))) stop("Observed GFA scaling/unavailable mismatch")
  out[['geoext_v1.building_gfa_log_mean']] <- geoext_record(if (any(known)) mean(log1p(g[known])) else NULL,
    nrow(B), sum(known), if (!any(known)) "no_known_gfa" else NULL,
    sum(log1p(g[known])), sum(known))
  qc$gfa_known <- sum(known); qc$gfa_missing <- sum(!known)
  paths <- list()
  for (level in 1:6) {
    codes <- lapply(seq_len(level), function(k) as.character(P[[paste0("CLASS_L", k, "_CODE")]]))
    states <- lapply(seq_len(level), function(k) as.character(P[[paste0("CLASS_L", k, "_STATE")]]))
    path <- if (nrow(P)) do.call(paste, c(codes, sep = "/")) else character()
    missing <- if (nrow(P)) Reduce(`|`, lapply(seq_len(level), function(k)
      is.na(codes[[k]]) | !nzchar(codes[[k]]) | is.na(states[[k]]) | states[[k]] != "VALUE")) else logical()
    good <- !missing & path %in% vocabularies[[level]]
    # Full-path membership enforces hierarchy compatibility in the official dictionary.
    counts <- tabulate(match(path[good], vocabularies[[level]]), nbins = length(vocabularies[[level]]))
    paths[[level]] <- list(known = sum(good), missing = sum(missing), unknown = sum(!missing & !good), counts = counts)
  }
  c3 <- paths[[3]]$counts; ng <- sum(c3)
  out[['geoext_v1.poi_l3_composition']] <- geoext_record(if (ng) c3 / ng else NULL, nrow(P), ng,
    if (!ng) "no_known_category_path" else NULL, ng, ng)
  qc$poi_path_support <- lapply(paths, function(x) x[c('known', 'missing', 'unknown')])
  qc$poi_L3_counts <- c3
  list(descriptors = out, qc = qc)
}

geoext_context <- function(context, nodes, scene_mean) {
  if (anyDuplicated(context$local_entity_id) || !setequal(context$local_entity_id, nodes$local_entity_id) ||
      !identical(context$entity_type, nodes$entity_type[match(context$local_entity_id, nodes$local_entity_id)])) stop("Context/node inventory")
  out <- list(); qc <- list()
  for (t in c("B", "R", "P")) {
    x <- context[context$entity_type == t, , drop = FALSE]; n <- nrow(x)
    f <- as.matrix(x[, sprintf("lc_fraction_%02d", 1:22), drop = FALSE])
    w <- x$lc_valid_support_ratio; dw <- x$dem_valid_support_ratio
    # Accepted float64 area/length reconciliation may exceed unity by machine
    # roundoff. Use the frozen fraction tolerance without altering cached values.
    if (any(!is.finite(w) | w < 0 | w > 1 + 1e-6) || any(!is.finite(dw) | dw < 0 | dw > 1 + 1e-6)) stop("Entity raster support")
    use <- w > 0
    if (any(!is.finite(f)) || any(f < 0 | f > 1 + 1e-6) ||
        any(abs(rowSums(f)[use] - 1) > 1e-6) || any(f[!use, , drop = FALSE] != 0)) stop("Entity LC fraction vector")
    out[[paste0('geoext_v1.entity_landcover_composition.', t)]] <- geoext_record(
      if (any(use)) colMeans(f[use, , drop = FALSE]) else NULL, n, sum(use),
      if (!n) "absent_endpoint_type" else if (!any(use)) "no_valid_raster_support" else NULL, sum(use), sum(use))
    use_dem <- dw > 0
    if (any(use_dem & !is.finite(x$dem_mean_m)) || any(!use_dem & !is.na(x$dem_mean_m))) stop("Entity DEM support/value")
    good <- any(use_dem) && !is.null(scene_mean)
    out[[paste0('geoext_v1.entity_elevation_contrast.', t)]] <- geoext_record(
      if (good) mean(x$dem_mean_m[use_dem]) - scene_mean else NULL, n, sum(use_dem),
      if (!n) "absent_endpoint_type" else if (!good) "no_valid_raster_support" else NULL, if (any(use_dem)) sum(x$dem_mean_m[use_dem]) else 0, sum(use_dem))
    qc[[t]] <- list(lc_valid = sum(use), dem_valid = sum(use_dem), lc_partial = sum(w > 0 & w < 1 - 1e-6),
      dem_partial = sum(dw > 0 & dw < 1 - 1e-6), lc_support_sum = sum(w), dem_support_sum = sum(dw))
  }
  list(descriptors = out, qc = qc)
}
