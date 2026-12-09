library(targets)
library(crew)
source('R/canonical_pipeline.R')
canonical_profile <- Sys.getenv('FUSE_PROFILE','thesis')
canonical_config_path <- Sys.getenv('FUSE_CONFIG','config/thesis_pipeline.yml')
stopifnot(canonical_profile %in% c('thesis','validation','raw-pilot','augmentation-pilot','train','resume','descriptors'))
producer_config_path <- Sys.getenv('FUSE_PRODUCER_CONFIG','config/producer_pilot.yml')
source('R/canonical_producers.R')
source('R/scene_index_support.R')
source('R/vector_observations.R')
# Worker count is deliberately bounded during compatibility pilots.
controller_05 <- crew_controller_local(name='controller_05', workers=1L)
controller_gpu_02 <- crew_controller_local(name='controller_gpu_02', workers=1L)
tar_option_set(packages=c('jsonlite','yaml'), controller=crew_controller_group(controller_05,controller_gpu_02), resources=tar_resources(crew=tar_resources_crew(controller='controller_05')), error='stop', memory='transient', garbage_collection=TRUE)
if (canonical_profile %in% c('thesis','validation')) {
 source('targets/canonical_research.R')
 list_canonical
} else {
 source('targets/canonical_producers.R')
 list_producers
}
