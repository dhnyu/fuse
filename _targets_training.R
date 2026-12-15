library(targets)
library(crew)
tar_source(c("R/sec_3_1_overview", "R/sec_3_3_encoders_for_geospatial_entities",
             "R/sec_3_5_contrastive_learning_of_the_scene_encoder",
             "R/sec_4_1_experimental_setup/splits.R",
             "R/app_c_geographic_scene_descriptors/descriptors.R"))
cpu <- crew_controller_local(name = "cpu", workers = as.integer(Sys.getenv("FUSE_WORKERS","1")))
gpu <- crew_controller_local(name = "gpu", workers = 1L)
tar_option_set(controller = crew_controller_group(cpu, gpu), packages = "data.table",
               resources = tar_resources(crew = tar_resources_crew(controller = "cpu")))
gpu_job <- tar_resources(crew = tar_resources_crew(controller = "gpu"))
source("targets/sec_3_1_overview.R")
source("targets/sec_3_5_contrastive_learning_of_the_scene_encoder.R")
c(scene_construction, contrastive_learning)
