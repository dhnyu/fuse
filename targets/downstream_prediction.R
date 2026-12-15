list_downstream_prediction <- list(
  tar_target(dp2_sources, c(
    "config/downstream_prediction.yml", "scripts/run_downstream_prediction.py",
    "scripts/run_downstream_spatial.R",
    list.files("R/supplementary", pattern = "[.]R$", full.names = TRUE),
    file.path("python/supplementary", c("downstream_common.py", "downstream_dataset.py",
      "downstream_cv.py", "downstream_prediction.py", "downstream_analysis.py"))
  )),
  tar_target(dp2_source_manifest, {dp2_sources; dp_target_run("source_manifest")}),
  tar_target(dp2_pilots, {dp2_source_manifest; dp_target_run("pilots")}),
  tar_target(dp2_sgis, {dp2_pilots; dp_target_run("sgis")}),
  tar_target(dp2_living, {dp2_sgis; dp_target_run("living")}),
  tar_target(dp2_land, {dp2_living; dp_target_run("land")}),
  tar_target(dp2_lst, {dp2_land; dp_target_run("lst")}),
  tar_target(dp2_dataset, {dp2_lst; dp_target_run("phase2a")}),
  tar_target(dp2_cv, {dp2_dataset; dp_target_run("phase2b")}),
  tar_target(dp2_fit, {dp2_cv; dp_target_run("phase2c")}),
  tar_target(dp2_analysis, {dp2_fit; dp_target_run("analysis")})
)
