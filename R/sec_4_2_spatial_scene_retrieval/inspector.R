# §4.2. Standalone query lookup. The full published map viewer runs separately.
retrieval_browser <- function(rankings) {
  root <- result_dir("inspector")
  x <- as.data.table(arrow::read_parquet(rankings))[model == "FM"]
  ids <- unique(x$query)
  out <- file.path(root, "index.html")
  writeLines(c(
    '<!doctype html><meta charset="utf-8"><title>FM retrieval</title>',
    "<style>body{font:16px system-ui;margin:4%}pre{line-height:1.6}</style>",
    '<h1>FM retrieval</h1><select id="query"></select><pre id="result"></pre><script>',
    paste0("const rows=", jsonlite::toJSON(x, digits = 6), ";"),
    'const q=document.querySelector("select"), output=document.querySelector("pre");
    for(const id of new Set(rows.map(r=>r.query)))q.add(new Option(id,id));
    function show(){output.textContent="Mode       Rank    Candidate                       Cosine    Distance (m)\\n"+
    rows.filter(r=>r.query===q.value).map(r=>[r.mode.padEnd(10),String(r.rank).padEnd(7),
      r.candidate,r.cosine.toFixed(5),r.distance.toFixed(1)].join("  ")).join("\\n")}
    q.onchange=show; show()</script>'
  ), out)
  out
}
