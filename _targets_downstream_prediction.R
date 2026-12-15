library(targets)
library(crew)
source("R/supplementary/downstream_prediction_targets.R")
tar_option_set(
  controller = crew_controller_local(name = "prediction", workers = 1L),
  resources = tar_resources(crew = tar_resources_crew(controller = "prediction")),
  packages = c("yaml", "jsonlite", "digest"),
  format = "file"
)
source("targets/downstream_prediction.R")
list_downstream_prediction
