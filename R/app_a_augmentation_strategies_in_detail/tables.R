augmentation_table <- function(root) {
  profiles <- yaml::read_yaml("config/augmentation.yml")$profiles
  fwrite(rbindlist(profiles), file.path(root, "augmentation.csv"))
}
