# Shared by §§4.2, 4.4 and Appendix B. Compose the original maps with their POI strips.
panel_sheet <- function(path, folder, panels, columns) {
  rows <- ceiling(length(panels) / columns)
  pdf(path, width = columns * 2.6, height = rows * 3.6)
  on.exit(dev.off())
  for (i in seq_along(panels)) {
    p <- panels[[i]]
    grid::pushViewport(grid::viewport(
      x = ((i - 1) %% columns + .5) / columns, y = 1 - ((i - 1) %/% columns + .5) / rows,
      width = 1 / columns, height = 1 / rows))
    grid::grid.text(p$label, y = .96, gp = grid::gpar(fontsize = 10))
    map <- file.path(folder, p$map)
    img <- if (endsWith(map, "png")) png::readPNG(map, native = TRUE) else
      png::readPNG(rsvg::rsvg_png(map, width = 700), native = TRUE)
    grid::grid.raster(img, y = .58, width = .92)
    if (is.null(p$strip)) {
      grid::popViewport()
      next
    }
    strip <- rsvg::rsvg_png(file.path(folder, p$strip), width = 700)
    grid::grid.raster(png::readPNG(strip, native = TRUE), y = .17, width = .92, height = .10)
    grid::grid.text(p$metric_text, y = .055, gp = grid::gpar(fontsize = 8))
    grid::popViewport()
  }
  path
}
