# §4.4.2. Overlap divides by k, not by the size of the union.
agreement <- function(r, k) {
  pairs <- combn(unique(r$model), 2, simplify = FALSE)
  rbindlist(lapply(pairs, function(pair) {
    x <- r[model == pair[1], .(mode, query, candidate)]
    y <- r[model == pair[2], .(mode, query, candidate)]
    hits <- merge(x, y, by = names(x))[, .(hits = .N), by = mode]
    totals <- x[, .(total = uniqueN(query) * k), by = mode]
    hits[totals, on = "mode", .(a = pair[1], b = pair[2], mode, overlap = fcoalesce(hits, 0L) / total)]
  }))
}

paired_contrasts <- function(q, contrasts) {
  rbindlist(lapply(contrasts, function(pair) {
    x <- q[model == pair[2], .(query, descriptor, a = Q)]
    y <- q[model == pair[3], .(query, descriptor, b = Q)]
    matched <- merge(x, y, by = c("query", "descriptor"))
    matched[is.finite(a) & is.finite(b),
      .(contrast = pair[1], matched_n = .N, median_delta = median(b - a)),
      by = descriptor
    ]
  }))
}
