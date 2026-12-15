# Render the actual declarations without touching any research store.
library(targets)
library(visNetwork)
source("R/common/analysis.R")
root <- result_dir("networks")
for (script in Sys.glob("_targets*.R")) {
  graph <- tar_network(script = script, targets_only = TRUE, outdated = FALSE, store = tempfile())
  nodes <- data.frame(id = graph$vertices$name, label = graph$vertices$name)
  stopifnot(setequal(nodes$id, tar_manifest(script = script)$name))
  edges <- graph$edges[, c("from", "to")]
  widget <- visNetwork(nodes, edges, main = script) |>
    visNodes(shape = "box") |>
    visEdges(arrows = "to") |>
    visHierarchicalLayout(direction = "LR", levelSeparation = 270)
  path <- file.path(root, sub("[.]R$", ".html", script))
  htmlwidgets::saveWidget(widget, path, selfcontained = TRUE)
  html <- paste(readLines(path, warn = FALSE), collapse = "")
  stopifnot(all(vapply(nodes$id, grepl, logical(1), x = html, fixed = TRUE)))
  message(path)
}
