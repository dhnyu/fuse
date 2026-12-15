# §3.3. Relation sets by ordered entity pair.
relation_table <- function(root) {
  pairs <- yaml::read_yaml("config/relation_graph.yml")$applicability
  rows <- lapply(names(pairs), function(from) {
    targets <- pairs[[from]]
    data.table(
      from = from, to = names(targets),
      relations = vapply(targets, paste, collapse = ", ", FUN.VALUE = "")
    )
  })
  fwrite(rbindlist(rows), file.path(root, "relations.csv"))
}
