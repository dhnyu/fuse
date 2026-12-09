library(targets)
library(crew)
source('R/canonical_pipeline.R')
# Worker count is deliberately bounded during compatibility pilots.
controller_05 <- crew_controller_local(name='controller_05', workers=1L)
controller_gpu_02 <- crew_controller_local(name='controller_gpu_02', workers=1L)
tar_option_set(packages=c('jsonlite','yaml'), controller=crew_controller_group(controller_05,controller_gpu_02), resources=tar_resources(crew=tar_resources_crew(controller='controller_05')), error='stop', memory='transient', garbage_collection=TRUE)
source('targets/canonical_research.R')
list_canonical
