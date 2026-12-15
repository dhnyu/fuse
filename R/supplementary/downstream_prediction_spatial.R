# Supplementary Phase 2A: dissertation §4.1 500m windows; user §§7–13.
# Extensive sum = sum(intersection/source area * released count).
# Intensive mean = sum(valid intersection * value)/sum(valid intersection).
suppressPackageStartupMessages({
  library(sf)
  library(terra)
  library(data.table)
  library(arrow)
  library(Matrix)
  library(jsonlite)
  library(yaml)
})
setDTthreads(1)
source("R/supplementary/downstream_prediction_runtime.R")
dp_config <- function() yaml::read_yaml("config/downstream_prediction.yml")
dp_write <- function(d, p) {
  dir.create(dirname(p), recursive = TRUE, showWarnings = FALSE)
  q <- paste0(p, ".staging")
  arrow::write_parquet(as.data.frame(d), q)
  stopifnot(nrow(arrow::read_parquet(q)) == nrow(d))
  file.rename(q, p)
  p
}
dp_json <- function(x, p) {
  dir.create(dirname(p), recursive = TRUE, showWarnings = FALSE)
  q <- paste0(p, ".staging")
  write_json(x, q, auto_unbox = TRUE, pretty = TRUE, null = "null")
  file.rename(q, p)
  p
}
dp_scene <- function(root, pilot = FALSE) {
  d <- fread(file.path(root, "manifest/scenes.csv"))
  if (pilot) d <- d[seq(1, .N, length.out = 90)]
  poly <- function(x, y) st_polygon(list(rbind(c(x - 250, y - 250), c(x + 250, y - 250), c(x + 250, y + 250), c(x - 250, y + 250), c(x - 250, y - 250))))
  s <- st_sf(scene_id = d$scene_id, geometry = st_sfc(Map(poly, d$center_x, d$center_y), crs = 5186))
  stopifnot(all(st_is_valid(s)), all(abs(as.numeric(st_area(s)) - 250000) < 1e-6))
  s
}
dp_grid <- function(s, path, out, label, workers) {
  cached <- file.path(out, "source_support", paste0(label, ".parquet"))
  if (file.exists(cached)) {
    return(as.data.table(read_parquet(cached)))
  }
  g <- st_read(path, wkt_filter = st_as_text(st_transform(st_as_sfc(st_bbox(s)), 5179)), quiet = TRUE, options = "ENCODING=UTF-8")
  stopifnot(st_crs(g)$epsg == 5179, all(st_is_valid(g)))
  g$source_id <- as.character(g$SPO_NO_CD)
  hash <- vapply(st_as_binary(st_geometry(g)), digest::digest, character(1), algo = "xxhash64")
  dt <- data.table(id = g$source_id, h = hash)
  stopifnot(dt[, uniqueN(h), by = id][, max(V1)] == 1)
  ndups <- sum(duplicated(g$source_id))
  g <- g[!duplicated(g$source_id), "source_id"]
  g <- st_transform(g, st_crs(s))
  g$source_area <- as.numeric(st_area(g))
  chunks <- split(seq_len(nrow(s)), ceiling(seq_len(nrow(s)) / 300))
  res <- parallel::mclapply(chunks, function(idx) {
    z <- suppressWarnings(st_intersection(s[idx, ], g))
    z$overlap_area <- as.numeric(st_area(z))
    as.data.table(st_drop_geometry(z))[overlap_area > 1e-8]
  }, mc.cores = workers)
  stopifnot(!any(vapply(res, inherits, logical(1), "try-error")))
  d <- rbindlist(res)
  area <- d[, .(source_domain_area = sum(overlap_area)), by = scene_id]
  area[, difference := source_domain_area - 250000]
  # Report original support gaps, do not silently expand tolerance or values.
  dp_write(area, file.path(out, "qc", paste0(label, "_area.parquet")))
  dp_json(list(rows = nrow(g), identical_duplicates_removed = ndups, max_area_discrepancy = max(abs(area$difference)), invalid_geometries = 0), file.path(out, "qc", paste0(label, "_geometry.json")))
  d[, `:=`(source_family = label, valid_support = NA, missing_support = NA)]
  if (label == "living_population") {
    suffix <- c(aa = "00", ab = "25", ba = "50", bb = "75")
    b <- substring(d$source_id, 3)
    d[, grid_id := paste0(substr(source_id, 1, 2), substr(b, 1, 2), suffix[substr(b, 3, 4)], substr(b, 5, 6), suffix[substr(b, 7, 8)])]
    stopifnot(!anyNA(d$grid_id))
  } else {
    d[, grid_id := source_id]
  }
  dp_write(d, cached)
  d
}
dp_read_cp <- function(f, select = NULL) {
  d <- fread(f, select = select, colClasses = "character", encoding = "unknown", showProgress = FALSE)
  for (j in seq_along(d)) set(d, j = j, value = iconv(d[[j]], from = "CP949", to = "UTF-8"))
  setnames(d, iconv(names(d), from = "CP949", to = "UTF-8"))
  d
}
dp_sgis <- function(s, out, workers) {
  base <- "/mnt/hdd002/dhnyu/fusedata/downstream_data/grid_statistics"
  g <- dp_grid(s, file.path(base, "빈격자(100m).shp"), out, "sgis", workers)
  spec <- data.table(target_id = c("total_population", "households", "housing_units", "establishments", "workers"), code = c("to_in_001", "to_ga_001", "to_ho_001", "to_fa_010", "to_em_020"), stem = c("인구", "가구", "주택", "사업체", "종사자"))
  results <- list()
  audit <- list()
  for (k in seq_len(nrow(spec))) {
    sp <- spec[k]
    f <- file.path(base, paste0("2024년_", sp$stem, "_다사_100M.csv")) # Headerless source: retain the first row.
    d <- fread(f, header = FALSE, colClasses = "character", showProgress = FALSE)
    setnames(d, c("year", "source_id", "code", "raw_value"))
    d[, source_id := iconv(source_id, from = "CP949", to = "UTF-8")]
    d <- d[code == sp$code]
    stopifnot(!anyDuplicated(d$source_id), all(d$year == "2024"))
    d[, value := suppressWarnings(as.numeric(raw_value))]
    d[!is.finite(value) | value < 0, value := NA_real_]
    z <- merge(g, d[, .(source_id, value, raw_value)], by = "source_id", all.x = TRUE)
    z[, `:=`(valid_support = is.finite(value), missing_support = !is.finite(value), missing_type = fifelse(is.na(raw_value), "omitted_source_cell", fifelse(!is.finite(value), "suppressed_or_invalid", "observed")))]
    dp_write(z, file.path(out, "source_support", paste0(sp$target_id, ".parquet")))
    q <- z[, .(value = if (any(is.finite(value))) sum(value * overlap_area / source_area, na.rm = TRUE) else NA_real_, valid_area = sum(overlap_area[is.finite(value)]), domain_area = sum(overlap_area), valid_observation_count = sum(is.finite(value)), expected_observation_count = .N), by = scene_id]
    q[, `:=`(target_id = sp$target_id, spatial_coverage_full_window = valid_area / 250000, spatial_coverage_eligible_domain = valid_area / domain_area, temporal_coverage = NA_real_)]
    q[, eligible := is.finite(value) & spatial_coverage_eligible_domain >= .9 & abs(domain_area - 250000) <= .1]
    q[, missing_reason := fifelse(eligible, "", fifelse(domain_area <= 0, "outside_source_domain", fifelse(abs(domain_area - 250000) > .1, "source_geometry_gap", fifelse(!is.finite(value), "omitted_source_cell", "insufficient_spatial_coverage"))))]
    # Independent scalar oracle for evenly spaced scenes.
    for (id in q$scene_id[seq(1, nrow(q), length.out = min(10, nrow(q)))]) {
      a <- z[scene_id == id]
      v <- if (all(is.na(a$value))) NA_real_ else sum(a$value * a$overlap_area / a$source_area, na.rm = TRUE)
      stopifnot(isTRUE(all.equal(q[scene_id == id, value], v, tolerance = 1e-10)))
    }
    results[[k]] <- q
    audit[[k]] <- data.table(target_id = sp$target_id, raw_rows = nrow(d), explicit_zero = sum(d$value == 0, na.rm = TRUE), unavailable = sum(!is.finite(d$value)), eligible = sum(q$eligible))
  }
  dp_write(rbindlist(audit), file.path(out, "qc/sgis_source_validation.parquet"))
  dp_write(rbindlist(results), file.path(out, "targets/sgis.parquet"))
}
dp_holidays <- function() as.Date(c("2025-01-01", "2025-01-27", "2025-01-28", "2025-01-29", "2025-01-30", "2025-03-01", "2025-03-03", "2025-05-05", "2025-05-06", "2025-06-03", "2025-06-06", "2025-08-15", "2025-10-03", "2025-10-05", "2025-10-06", "2025-10-07", "2025-10-08", "2025-10-09", "2025-12-25"))
dp_class <- function(date, hour) paste0(ifelse(as.integer(format(date, "%u")) >= 6 | date %in% dp_holidays(), "weekend", "weekday"), "_", ifelse(hour >= 9 & hour <= 18, "daytime", "nighttime"))
dp_living <- function(s, out, workers, pilot) {
  base <- "/mnt/hdd002/dhnyu/fusedata/downstream_data/livingpopulation"
  g <- dp_grid(s, file.path(base, "빈격자(250m).shp"), out, "living_population", workers)
  src <- sort(unique(g$grid_id))
  si <- match(g$scene_id, s$scene_id)
  gi <- match(g$grid_id, src)
  W <- sparseMatrix(i = si, j = gi, x = g$overlap_area / g$source_area, dims = c(nrow(s), length(src)))
  A <- sparseMatrix(i = si, j = gi, x = g$overlap_area, dims = dim(W))
  domain <- as.vector(rowSums(A))
  files <- sort(Sys.glob(file.path(base, "250_LOCAL_RESD_2025*.csv")))
  dates <- as.Date(substr(basename(files), 16, 23), "%Y%m%d")
  stopifnot(length(files) == 365, !anyDuplicated(dates), identical(as.character(dates), as.character(seq(as.Date("2025-01-01"), as.Date("2025-12-31"), by = "day"))))
  if (pilot) {
    files <- files[c(1, 180, 365)]
    dates <- dates[c(1, 180, 365)]
  }
  expected <- data.table(date = rep(dates, each = 24), hour = rep(0:23, length(dates)))
  expected[, target_id := dp_class(date, hour)]
  expected <- expected[, .N, by = target_id]
  day <- function(k) {
    file <- files[k]
    date <- dates[k]
    tag <- format(date, "%Y%m%d")
    p <- file.path(out, "coverage/living_days", paste0(tag, ".parquet"))
    if (file.exists(p)) {
      return(p)
    }
    raw <- dp_read_cp(file, 1:5)
    setnames(raw, c("date", "hour", "admin", "grid_id", "raw_value"))
    raw[, `:=`(grid_id = trimws(grid_id), hour = as.integer(trimws(hour)))]
    stopifnot(all(raw$date == tag), all(raw$hour %in% 0:23))
    total <- nrow(raw)
    raw <- raw[grid_id %chin% src]
    raw[, value := suppressWarnings(as.numeric(raw_value))]
    z <- raw[, .(value = if (all(is.finite(value) & value >= 0)) sum(value) else NA_real_, raw_rows = .N, invalid_components = sum(!is.finite(value) | value < 0)), by = .(grid_id, hour)]
    v <- matrix(0, length(src), 24)
    ok <- matrix(0, length(src), 24)
    ii <- cbind(match(z$grid_id, src), z$hour + 1)
    valid <- is.finite(z$value)
    v[ii[valid, , drop = FALSE]] <- z$value[valid]
    ok[ii[valid, , drop = FALSE]] <- 1
    sums <- as.matrix(W %*% v)
    areas <- as.matrix(A %*% ok)
    cov <- areas / domain
    allowed <- cov >= .9 & domain > 0 & abs(domain - 250000) <= .1
    q <- rbindlist(lapply(unique(dp_class(date, 0:23)), function(cl) {
      cols <- which(dp_class(date, 0:23) == cl)
      n <- rowSums(allowed[, cols, drop = FALSE])
      data.table(scene_id = s$scene_id, target_id = cl, value_sum = rowSums(sums[, cols, drop = FALSE] * allowed[, cols, drop = FALSE]), valid_hours = n, expected_hours = length(cols), coverage_sum = rowSums(cov[, cols, drop = FALSE]), accepted_coverage_sum = rowSums(cov[, cols, drop = FALSE] * allowed[, cols, drop = FALSE]))
    }))
    q[, date := tag]
    dp_write(q, p)
    dp_write(data.table(scene_id = rep(s$scene_id, times = 24), hour = rep(0:23, each = nrow(s)), spatial_coverage = as.vector(cov), valid = as.vector(allowed)), file.path(out, "coverage/living_hours", paste0(tag, ".parquet")))
    dp_write(z[, .(grid_id, hour, valid_support = is.finite(value), raw_rows, invalid_components)], file.path(out, "source_support/living_availability", paste0(tag, ".parquet")))
    dp_json(list(date = tag, raw_rows = total, relevant_rows = nrow(raw), grid_hours = nrow(z), duplicate_rows = sum(z$raw_rows - 1), invalid_components = sum(z$invalid_components)), file.path(out, "qc/living_days", paste0(tag, ".json")))
    p
  }
  paths <- parallel::mclapply(seq_along(files), day, mc.cores = workers)
  stopifnot(!any(vapply(paths, inherits, logical(1), "try-error")))
  all <- rbindlist(lapply(paths, function(p) as.data.table(read_parquet(p))))
  q <- all[, .(value = if (sum(valid_hours) > 0) sum(value_sum) / sum(valid_hours) else NA_real_, valid_observation_count = sum(valid_hours), expected_observation_count = sum(expected_hours), spatial_coverage_full_window = sum(coverage_sum) / sum(expected_hours), spatial_coverage_eligible_domain = if (sum(valid_hours) > 0) sum(accepted_coverage_sum) / sum(valid_hours) else NA_real_), by = .(scene_id, target_id)]
  q[, temporal_coverage := valid_observation_count / expected_observation_count]
  q[, eligible := is.finite(value) & temporal_coverage >= .9]
  q[, missing_reason := fifelse(eligible, "", "insufficient_temporal_coverage")]
  fwrite(expected, file.path(out, "qc/living_expected_hours.csv"))
  dp_write(q, file.path(out, "targets/living_population.parquet"))
}
dp_lst <- function(s, out, workers, pilot) {
  base <- "/mnt/hdd002/dhnyu/fusedata/downstream_data/ECOSTRESS"
  files <- sort(Sys.glob(file.path(base, "*_LST_2025*.tif")))
  stopifnot(length(files) == 79)
  if (pilot) files <- files[c(1, 40, 79)]
  r <- rast(files[1])
  sv <- vect(st_transform(s, crs(r)))
  sa <- as.numeric(st_area(st_transform(s, crs(r))))
  qpath <- file.path(out, "source_support/lst_pixels.parquet")
  if (file.exists(qpath)) {
    g <- as.data.table(read_parquet(qpath))
  } else {
    # All 79 rasters have the same native grid; calculate exact support once.
    mask <- r
    values(mask) <- 1
    ex <- as.data.table(extract(mask, sv, exact = TRUE, cells = TRUE))
    g <- ex[, .(scene_id = s$scene_id[ID], scene_row = ID, source_id = as.character(cell), cell, overlap_area = fraction * prod(res(r)), source_area = prod(res(r)), source_family = "ECOSTRESS", valid_support = NA, missing_support = NA)]
    g <- g[overlap_area > 0 & !is.na(cell)]
    dp_write(g, qpath)
  }
  A <- sparseMatrix(i = g$scene_row, j = g$cell, x = g$overlap_area, dims = c(nrow(s), ncell(r)))
  one <- function(f) {
    tag <- strsplit(strsplit(basename(f), "_LST_", fixed = TRUE)[[1]][2], "_aid", fixed = TRUE)[[1]][1]
    p <- file.path(out, "coverage/lst_acquisitions", paste0(tag, ".parquet"))
    if (file.exists(p)) {
      return(p)
    }
    rr <- rast(f)
    qr <- rast(sub("_LST_", "_QC_", f))
    cr <- rast(sub("_LST_", "_cloud_", f))
    stopifnot(compareGeom(r, rr, qr, cr, stopOnError = FALSE))
    v <- values(rr, mat = FALSE)
    qa <- values(qr, mat = FALSE)
    cl <- values(cr, mat = FALSE)
    ok <- is.finite(v) & v >= 150 & v <= 1310.7 & !is.na(qa) & as.integer(qa) %% 4 == 0 & !is.na(cl) & cl == 0
    v[!ok] <- 0
    area <- as.vector(A %*% as.numeric(ok))
    num <- as.vector(A %*% v)
    cov <- area / sa
    q <- data.table(scene_id = s$scene_id, value = ifelse(area > 0, num / area, NA), spatial_coverage = cov, accepted = area > 0 & cov >= .5, acquisition = tag, quarter = (as.integer(substr(tag, 5, 6)) - 1) %/% 3 + 1)
    dp_write(q, p)
    dp_write(data.table(cell = which(ok), source_id = paste0(tag, ":", which(ok)), acquisition = tag, valid_support = TRUE), file.path(out, "source_support/lst_availability", paste0(tag, ".parquet")))
    p
  }
  paths <- parallel::mclapply(files, one, mc.cores = workers, mc.preschedule = FALSE)
  stopifnot(!any(vapply(paths, inherits, logical(1), "try-error")))
  d <- rbindlist(lapply(paths, function(p) as.data.table(read_parquet(p))))
  q <- d[, .(value = if (any(accepted)) mean(value[accepted]) else NA_real_, valid_observation_count = sum(accepted), expected_observation_count = .N, quarter_count = uniqueN(quarter[accepted]), spatial_coverage_full_window = mean(spatial_coverage), spatial_coverage_eligible_domain = if (any(accepted)) mean(spatial_coverage[accepted]) else NA_real_), by = scene_id]
  q[, `:=`(target_id = "ecostress_lst", temporal_coverage = valid_observation_count / expected_observation_count)]
  q[, eligible := is.finite(value) & valid_observation_count >= 12 & quarter_count == 4]
  q[, missing_reason := fifelse(eligible, "", fifelse(valid_observation_count < 12, "insufficient_acquisitions", "missing_quarter"))]
  dp_write(q, file.path(out, "targets/ecostress_lst.parquet"))
}
dp_land <- function(s, out, workers, pilot) {
  base <- "/mnt/hdd002/dhnyu/fusedata/downstream_data/official_landvalue"
  path <- file.path(base, "AL_D150_11_20260526.shp")
  p <- dp_runtime_time("land_read", st_read(path, query = "SELECT A0 FROM AL_D150_11_20260526", wkt_filter = st_as_text(if (pilot) st_union(s) else st_as_sfc(st_bbox(s))), quiet = TRUE), out)
  p$source_id <- as.character(p$A0)
  stopifnot(!anyDuplicated(p$source_id))
  prepared <- dp_runtime_time("land_feature_geometry", dp_prepare_parcels(p[, "source_id"], st_crs(s), workers), out)
  p <- prepared$data[, "source_id"]
  invalid_count <- prepared$invalid
  v <- dp_read_cp(file.path(base, "AL_D151_11_20260526.csv"))
  setnames(v, c("고유번호", "공시지가", "기준연도"), c("source_id", "raw_value", "year"))
  stopifnot(!anyDuplicated(v$source_id), all(v$year == "2026"))
  v[, value := suppressWarnings(as.numeric(raw_value))]
  v[!is.finite(value) | value <= 0, value := NA_real_]
  p$value <- v$value[match(p$source_id, v$source_id)]
  p$source_area <- as.numeric(st_area(p))
  dp_json(list(relevant_parcels = nrow(p), invalid_repaired = invalid_count, missing_or_nonpositive = sum(!is.finite(p$value)), duplicate_ids = 0, price_year = 2026, overlap_policy = "exclude affected scene if excess>0.1m2; no arbitrary price winner"), file.path(out, "qc/land_source.json"))
  incidence <- dp_runtime_time("land_spatial_index", st_intersects(s, p), out)
  chunks <- split(seq_len(nrow(s)), ceiling(seq_len(nrow(s)) / 150))
  one <- function(k) {
    pout <- file.path(out, "targets/land_chunks", sprintf("%03d.parquet", k))
    if (file.exists(pout)) {
      return(pout)
    }
    setDTthreads(1L)
    candidates <- sort(unique(unlist(incidence[chunks[[k]]])))
    z <- suppressWarnings(st_intersection(s[chunks[[k]], ], p[candidates, ]))
    z$overlap_area <- as.numeric(st_area(z))
    z <- z[z$overlap_area > 1e-8, ]
    g <- as.data.table(st_drop_geometry(z))
    g[, `:=`(source_family = "land_value", parcel_id = source_id, valid_support = is.finite(value), missing_support = !is.finite(value))]
    dp_write(g, file.path(out, "source_support/land_chunks", sprintf("%03d.parquet", k)))
    rows <- lapply(s$scene_id[chunks[[k]]], function(id) {
      a <- z[z$scene_id == id, ]
      if (!nrow(a)) {
        return(data.table(scene_id = id, value = NA_real_, domain_area = 0, valid_area = 0, overlap_excess = 0, valid_observation_count = 0, expected_observation_count = 0))
      }
      area <- as.numeric(st_area(st_union(a)))
      ok <- is.finite(a$value)
      va <- if (any(ok)) as.numeric(st_area(st_union(a[ok, ]))) else 0
      data.table(scene_id = id, value = if (any(ok)) weighted.mean(a$value[ok], a$overlap_area[ok]) else NA_real_, domain_area = area, valid_area = va, overlap_excess = sum(a$overlap_area) - area, valid_observation_count = sum(ok), expected_observation_count = nrow(a))
    })
    q <- rbindlist(rows)
    q[, `:=`(target_id = "official_land_value", spatial_coverage_full_window = valid_area / 250000, spatial_coverage_eligible_domain = ifelse(domain_area > 0, valid_area / domain_area, NA), temporal_coverage = NA_real_)]
    q[, eligible := is.finite(value) & value > 0 & spatial_coverage_eligible_domain >= .9 & overlap_excess <= .1]
    q[, missing_reason := fifelse(eligible, "", fifelse(domain_area == 0, "outside_source_domain", fifelse(overlap_excess > .1, "ambiguous_parcel_overlap", "insufficient_spatial_coverage")))]
    dp_write(q, pout)
  }
  paths <- parallel::mclapply(seq_along(chunks), one, mc.cores = workers, mc.preschedule = FALSE)
  stopifnot(!any(vapply(paths, inherits, logical(1), "try-error")))
  dp_write(rbindlist(lapply(paths, function(p) as.data.table(read_parquet(p)))), file.path(out, "targets/official_land_value.parquet"))
}
dp_spatial_run <- function(stage, pilot = FALSE) {
  cfg <- dp_config()
  root <- cfg$output_root
  out <- file.path(root, if (pilot) "resources/pilot_a" else "phase2a")
  for (d in c("targets", "source_support", "coverage", "qc")) dir.create(file.path(out, d), recursive = TRUE, showWarnings = FALSE)
  s <- dp_scene(root, pilot)
  workers <- if (pilot) 1L else cfg$workers
  start <- proc.time()
  result <- switch(stage,
    sgis = dp_sgis(s, out, workers),
    living = dp_living(s, out, workers, pilot),
    land = dp_land(s, out, workers, pilot),
    lst = dp_lst(s, out, workers, pilot)
  )
  dp_json(list(stage = stage, pilot = pilot, scene_count = nrow(s), workers = workers, threads = 1, seconds = unname((proc.time() - start)[["elapsed"]]), output = result), file.path(out, "qc", paste0(stage, "_execution.json")))
  result
}
