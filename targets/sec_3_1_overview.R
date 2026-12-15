scene_construction <- list(
  tar_target(spatial_files, training_inputs(), format = "file"),
  tar_target(splits, {spatial_files; scene_splits(yaml::read_yaml("config/train.yml"))}),
  tar_target(scenes, observe_scenes(splits, spatial_files[grepl("/sec_3_[13]_|membership.yml|raster_observation.yml|vector_observation.yml|relation_graph.yml", spatial_files)]),
             format = "file"),
  tar_target(observations, export_scenes(scenes), format = "file"),
  tar_target(new_descriptors, scene_descriptors(scenes, splits$output_root), format = "file")
)
