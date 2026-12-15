library(data.table)
source("R/sec_4_4_model_comparison_and_ablation/comparison.R")
q <- data.table(query = c("a", "b", "c"), descriptor = "A1")
q <- rbind(q[, .(query, descriptor, model = "A", Q = c(1, 2, 8))],
           q[, .(query, descriptor, model = "B", Q = c(2, 0, NA_real_))])
mc <- paired_contrasts(q, list(c("MC", "A", "B")))
stopifnot(mc$matched_n == 2L, mc$median_delta == -0.5)
r <- data.table(model = rep(c("A", "B"), each = 2), mode = "standard",
                query = "q", candidate = c("i", "j", "j", "k"))
stopifnot(agreement(r, 2)$overlap == 0.5)
for (script in Sys.glob("_targets*.R")) {
  graph <- targets::tar_network(script = script, targets_only = TRUE, outdated = FALSE, store = tempfile())
  manifest <- targets::tar_manifest(script = script)
  stopifnot(setequal(graph$vertices$name, manifest$name))
  targets::tar_validate(script = script, store = tempfile())
  cat(script, nrow(manifest), "targets,", nrow(graph$edges), "edges\n")
}

# §4.1. An off-grid center at exactly 50 m belongs to the eligible set.
source("R/sec_4_1_experimental_setup/splits.R")
fixture <- yaml::read_yaml("config/train.yml")
fixture$dataset$centers <- lapply(seq_len(37), function(i) {
  list(center_x = i * 500, center_y = 0, split = if (i <= 32) "training" else if (i <= 34) "validation" else "evaluation")
})
fixture$dataset$centers[[33]]$center_x <- 16050
stopifnot(length(scene_splits(fixture)$centers) == 37)
fixture$dataset$centers[[33]]$center_x <- 16049
stopifnot(inherits(try(scene_splits(fixture), silent = TRUE), "try-error"))
