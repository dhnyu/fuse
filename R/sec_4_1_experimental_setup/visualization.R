# §4.1.4. Read the actual plotted measurements from the reduced manuscript.
training_figures <- function(cfg, root) {
  folder <- file.path(path.expand(cfg$materials), "figures")
  curves <- readLines(file.path(folder, "training-convergence-graph.typ"))
  points <- function(key) {
    start <- grep(paste0("let ", key, " = "), curves)
    block <- curves[(start + 1):length(curves)]
    rows <- block[seq_len(which(trimws(block) == ")")[1] - 1)]
    fread(text = paste(gsub("[() ]|,$", "", trimws(rows)), collapse = "\n"), header = FALSE)
  }
  training <- setnames(points("training-data"), c("epoch", "training_loss"))
  validation <- setnames(points("validation-data"), c("epoch", "validation_loss", "margin"))
  series <- rbind(melt(training, "epoch"), melt(validation, "epoch"))
  save_plot(root, "convergence", ggplot(series, aes(epoch, value)) +
    geom_line() +
    facet_wrap(~variable, scales = "free_y"))
  raw <- paste(readLines(file.path(folder, "hyperparameter-study-graph.typ")), collapse = " ")
  blocks <- strsplit(raw, "let data-")[[1]][-1]
  data <- rbindlist(lapply(blocks, function(block) {
    pattern <- "\\[([^]]+)\\],\\s*([0-9.]+),\\s*([0-9.]+),\\s*(true|false)"
    rows <- regmatches(block, gregexpr(pattern, block, perl = TRUE))[[1]]
    data.table(
      parameter = sub(" .*", "", block), level = sub(pattern, "\\1", rows, perl = TRUE),
      loss = as.numeric(sub(pattern, "\\2", rows, perl = TRUE)),
      margin = as.numeric(sub(pattern, "\\3", rows, perl = TRUE))
    )
  }))
  stopifnot(nrow(data) >= 11)
  save_plot(root, "hyperparameters", ggplot(melt(data, c("parameter", "level")), aes(level, value)) +
    geom_point() +
    facet_grid(variable ~ parameter, scales = "free") +
    theme(axis.text.x = element_text(angle = 45, hjust = 1)), 12, 6)
}
