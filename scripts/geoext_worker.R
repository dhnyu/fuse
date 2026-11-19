#!/usr/bin/env Rscript
# Arrow transport is lossless; one pure computation per original scene.
args <- commandArgs(trailingOnly = TRUE)
source("R/geoext_descriptors.R")
data.table::setDTthreads(1L)
directory <- args[[1]]
contract <- jsonlite::read_json(args[[2]], simplifyVector = FALSE)
read <- function(name) as.data.frame(arrow::read_parquet(file.path(directory, paste0(name, ".parquet"))))
tables <- lapply(c("nodes", "edges", "B", "R", "P", "context"), read)
names(tables) <- c("nodes", "edges", "B", "R", "P", "context")
ids <- jsonlite::read_json(file.path(directory, "selection.json"), simplifyVector = TRUE)$scene_ids
raster <- jsonlite::read_json(file.path(directory, "raster.json"), simplifyVector = FALSE)
indices <- lapply(tables, function(x) split(seq_len(nrow(x)), x$scene_id))
results <- lapply(ids, function(sid) {
  rows <- Map(function(x, ind) x[ind[[sid]], , drop = FALSE], tables, indices)
  g <- geoext_graph(rows$nodes, rows$edges, unlist(contract$channels))
  a <- geoext_attributes(rows$B, rows$P, lapply(contract$poi_vocabularies, unlist))
  c <- geoext_context(rows$context, rows$nodes, raster[[sid]]$scene_mean)
  g$qc$B_clipped <- sum(rows$B$is_clipped); g$qc$R_clipped <- sum(rows$R$is_clipped)
  list(scene_id = sid, descriptors = c(g$descriptors, a$descriptors, c$descriptors),
       qc = c(g$qc, a$qc, list(entity_context = c$qc)))
})
jsonlite::write_json(results, args[[3]], auto_unbox = TRUE, null = "null", na = "null", digits = 17)
