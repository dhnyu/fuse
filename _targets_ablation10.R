library(targets)
library(crew)
source('R/ablation10_targets.R')
# Same named controller roles as _targets.R, isolated lifecycle and store.
# Pilot fits both GPUs; only one memory-intensive process group at a time.
controller_05 <- crew_controller_local(name='controller_05',workers=1L)
controller_gpu_02 <- crew_controller_local(name='controller_gpu_02',workers=1L)
tar_option_set(packages=c('yaml','jsonlite'),controller=crew_controller_group(controller_05,controller_gpu_02),error='stop',memory='transient',garbage_collection=TRUE)
source('targets/ablation10.R')
list_ablation10
