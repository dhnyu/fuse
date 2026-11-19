library(targets)
library(crew)
source("R/geoext_orchestration.R")
# Pilot measured resource policy: a single shard/R child at a time, threads=1.
# Dedicated controller and external store: historical targets stay untouched.
workers <- as.integer(Sys.getenv("FUSE_GEOEXT_WORKERS","1"))
stopifnot(workers == 1L)
controller_05 <- crew_controller_local(name="controller_05",workers=workers)
tar_option_set(packages=c("jsonlite","digest"),controller=controller_05,error="stop",
               memory="transient",garbage_collection=TRUE)
geoext_cpu <- tar_resources(crew=tar_resources_crew(controller="controller_05"))
source("targets/geoext_v1.R")
list_geoext_v1
