# Explicit opt-in pilot profiles; default thesis profile starts no raw/GPU jobs.
list_producers <- list(
 tar_target(producer_config_file, producer_config_path,format='file'),
 tar_target(producer_output_root,producer_config$output_root),
 tar_target(producer_config, producer_settings(producer_config_file)),
 tar_target(producer_python, canonical_config('config/thesis_pipeline.yml')$python)
)
if (canonical_profile=='raw-pilot') list_producers <- c(list_producers,list(
 tar_target(producer_geo_config,producer_config[c('output_root','raw')]),
 tar_target(producer_scene_config,producer_config[c('output_root','raw','scene')]),
 tar_target(producer_raw_source,producer_raw_input(producer_geo_config),format='file'),
 tar_target(producer_geo_sources,producer_converter_sources(producer_geo_config),format='file'),
 tar_target(producer_geographic,producer_raw(producer_geo_config,producer_raw_source,producer_geo_sources),format='file'),
 tar_target(producer_scenes,producer_road_scenes(producer_scene_config,producer_geographic),format='file')
))
if (canonical_profile=='augmentation-pilot') list_producers <- c(list_producers,list(
 tar_target(producer_augmentation_config,producer_config[c('output_root','augmentation')]),
 tar_target(producer_augmentation_sources,c('python/canonical_producers.py','python/augmentation_bank.py','python/augmentation_rng.py','config/p4_deterministic_augmentation.yml'),format='file'),
 tar_target(producer_augmentation_inputs,producer_bank_inputs(producer_augmentation_config),format='file'),
 tar_target(producer_bank,{producer_augmentation_inputs; canonical_run('bank',list(config=producer_augmentation_config,sources=producer_augmentation_sources),producer_python)},format='file')
))
if (canonical_profile %in% c('train','resume')) list_producers <- c(list_producers,list(
 tar_target(producer_training_config,producer_config[c('output_root','training')]),
 tar_target(producer_training_sources,c(canonical_source_files(c('canonical_training')),'python/canonical_pipeline.py','config/training.yml','config/model_inputs.yml','config/ablation10.yml'),format='file'),
 tar_target(producer_training_inputs,c(canonical_prepared_manifests()[1:3],file.path(yaml::read_yaml('config/ablation10.yml')$s10_root,'model_manifest.json')),format='file'),
 tar_target(producer_inference_config,producer_config$inference),
 tar_target(producer_retrieval_config,producer_config$retrieval),
 tar_target(producer_original_inputs,producer_original_input_files(producer_inference_config),format='file'),
 tar_target(producer_inference_sources,canonical_source_files(c('canonical_inference')),format='file'),
 tar_target(producer_visualization_config,producer_config$visualization),
 tar_target(producer_outputs,canonical_run('outputs',list(retrieval=producer_retrieval,output_root=producer_output_root,visualization=producer_visualization_config,sources=producer_evaluation_sources),producer_python),format='file'),
 tar_target(producer_evaluation_sources,'python/canonical_evaluation.py',format='file'),
 tar_target(producer_embeddings,{producer_original_inputs;canonical_run('infer',list(selected=producer_checkpoint[[1]],output_root=producer_output_root,sources=producer_inference_sources,inference=producer_inference_config),producer_python)},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(producer_retrieval,{producer_evaluation_sources;canonical_run('retrieval',list(adopted=producer_embeddings[[1]],output_root=producer_output_root,retrieval=producer_retrieval_config,validate_reference=FALSE),producer_python)},format='file'),
 tar_target(producer_checkpoint,{producer_training_inputs; canonical_run('train',list(config=producer_training_config,mode=canonical_profile,sources=producer_training_sources),producer_python)},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02')))
))

if (canonical_profile=='descriptors') list_producers <- c(list_producers,list(
 tar_target(producer_descriptor_config,producer_config[c('output_root','descriptors')]),
 tar_target(producer_descriptor_sources,c(canonical_source_files(c('s11_descriptors')),'python/canonical_producers.py','R/scene_descriptors.R','R/s11_p3_reader.R','scripts/s11_descriptor_worker.R'),format='file'),
 tar_target(producer_descriptor_inputs,producer_descriptor_input_files(producer_descriptor_config),format='file'),
 tar_target(producer_descriptors,{producer_descriptor_inputs;canonical_run('descriptors',list(config=producer_descriptor_config,sources=producer_descriptor_sources),producer_python)},format='file')
))
