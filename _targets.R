library(targets)
library(crew)
source("R/common/analysis.R")
source("R/common/panels.R")
tar_source(list.files("R", pattern = "^(sec_4_|app_|ch_1_|sec_3_3)", full.names = TRUE) |>
             lapply(list.files, pattern = "[.]R$", full.names = TRUE) |> unlist())
cpu <- crew_controller_local(name = "analysis", workers = as.integer(Sys.getenv("FUSE_WORKERS", "1")))
tar_option_set(controller = cpu, packages = c("data.table", "ggplot2"),
               resources = tar_resources(crew = tar_resources_crew(controller = "analysis")))

# The existing embeddings are the starting point. No training imports.
source("targets/sec_4_1_experimental_setup.R")
source("targets/sec_4_2_spatial_scene_retrieval.R")
source("targets/sec_4_3_representation_analysis.R")
source("targets/sec_4_4_model_comparison_and_ablation.R")
source("targets/app_b_spatial_scene_visualization_and_retrieval.R")
source("targets/app_c_geographic_scene_descriptors.R")
c(experimental_setup, spatial_scene_retrieval, representation_analysis,
  model_comparison, retrieval_appendix, geographic_descriptors)
