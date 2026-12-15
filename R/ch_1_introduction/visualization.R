# Chapter 1 uses the manuscript's illustrated example.
scene_example <- function(cfg, root) {
  image <- file.path(path.expand(cfg$materials), "figures/assets/spatial-scene-example-figure.png")
  stopifnot(file.copy(image, root))
}
