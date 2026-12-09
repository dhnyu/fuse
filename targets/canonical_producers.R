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
 tar_target(producer_augmentation_sources,c('python/canonical_pipeline.py','python/canonical_producers.py','python/augmentation_bank.py','python/augmentation_rng.py','config/p4_deterministic_augmentation.yml'),format='file'),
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

# Thesis 3.2–3.5: actual P3 observations -> fresh bank -> fresh tensors -> DDP.
# Fixed P5 validation queries and parent training-only resources are explicit inputs.
# CPU controller: one worker x one internal thread; GPU: one job x two ranks.
if (canonical_profile=='e2e') list_producers <- c(list_producers,list(
 tar_target(e2e_observation_config,list(output_root=producer_config$output_root,scene=producer_config$scene,augmentation=producer_config$augmentation[c('plan','scenes')],training=producer_config$training['validation_scenes'],evaluation_scenes=producer_config$inference$scenes)),
 tar_target(e2e_augmentation_config,producer_config[c('output_root','augmentation')]),
 tar_target(e2e_training_config,producer_config[c('output_root','training')]),
 tar_target(e2e_inference_config,producer_config$inference),
 tar_target(e2e_retrieval_config,producer_config$retrieval),
 tar_target(e2e_visualization_config,producer_config$visualization),
 tar_target(e2e_observation_sources,canonical_source_files('canonical_prepared'),format='file'),
 tar_target(e2e_augmentation_sources,c('python/canonical_pipeline.py','python/canonical_producers.py','python/augmentation_bank.py','python/augmentation_rng.py','config/p4_deterministic_augmentation.yml'),format='file'),
 tar_target(e2e_training_sources,c(canonical_source_files('canonical_training'),'config/training.yml','config/model_inputs.yml','config/ablation10.yml'),format='file'),
 tar_target(e2e_inference_sources,canonical_source_files('canonical_inference'),format='file'),
 tar_target(e2e_evaluation_sources,c('python/canonical_pipeline.py','python/canonical_evaluation.py'),format='file'),
 tar_target(e2e_observation_inputs,producer_e2e_input_files(e2e_observation_config),format='file'),
 tar_target(e2e_descriptor_config,producer_config[c('output_root','descriptors')]),
 tar_target(e2e_descriptor_sources,c(canonical_source_files('s11_descriptors'),'python/canonical_producers.py','R/scene_descriptors.R','R/s11_p3_reader.R','scripts/s11_descriptor_worker.R'),format='file'),
 tar_target(e2e_descriptor_inputs,producer_descriptor_input_files(e2e_descriptor_config),format='file'),
 tar_target(e2e_descriptors,{e2e_descriptor_inputs;canonical_run('descriptors',list(config=e2e_descriptor_config,observations=e2e_observations[[1]],sources=e2e_descriptor_sources),producer_python)},format='file'),
 tar_target(e2e_prepared_inputs,producer_e2e_input_files(e2e_observation_config,'prepare'),format='file'),
 tar_target(e2e_bank_inputs,producer_bank_inputs(e2e_augmentation_config),format='file'),
 tar_target(e2e_observations,{e2e_observation_inputs;canonical_run('observations',list(config=e2e_observation_config,sources=e2e_observation_sources),producer_python)},format='file'),
 tar_target(e2e_bank,{e2e_bank_inputs;canonical_run('bank',list(config=e2e_augmentation_config,observations=e2e_observations[[1]],regenerate=FALSE,sources=e2e_augmentation_sources),producer_python)},format='file'),
 tar_target(e2e_prepared,{e2e_prepared_inputs;canonical_run('prepare',list(output_root=producer_output_root,observations=e2e_observations[[1]],bank=e2e_bank[[1]],sources=e2e_observation_sources),producer_python)},format='file'),
 tar_target(e2e_checkpoint,canonical_run('train',list(config=e2e_training_config,prepared=e2e_prepared[[1]],mode=Sys.getenv('FUSE_TRAIN_MODE','train'),sources=e2e_training_sources),producer_python),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(e2e_embeddings,canonical_run('infer',list(selected=e2e_checkpoint[[1]],output_root=producer_output_root,inference=e2e_inference_config,sources=e2e_inference_sources),producer_python),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(e2e_retrieval,canonical_run('retrieval',list(adopted=e2e_embeddings[[1]],output_root=producer_output_root,retrieval=e2e_retrieval_config,validate_reference=FALSE,sources=e2e_evaluation_sources),producer_python),format='file'),
 tar_target(e2e_outputs,canonical_run('outputs',list(retrieval=e2e_retrieval[[1]],output_root=producer_output_root,visualization=e2e_visualization_config,sources=e2e_evaluation_sources),producer_python),format='file')
))

if (canonical_profile=='geographic') list_producers <- c(list_producers,list(
 tar_target(geographic_sources,unique(producer_geography_sources()),format='file'),
 tar_target(geographic_inputs,producer_geography_inputs(producer_config),format='file'),
 tar_target(geographic_observations,producer_geography(producer_config,geographic_inputs,geographic_sources),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_05')))
))

if(canonical_profile=='e2e') list_producers <- c(list_producers,list(
 tar_target(e2e_run_manifest,producer_finish(producer_config,c(e2e_observations,e2e_bank,e2e_prepared,e2e_checkpoint,e2e_embeddings,e2e_descriptors,e2e_retrieval,e2e_outputs)),format='file')
))

# Keep only shared values actually consumed by each profile.
if(canonical_profile %in% c('geographic','raw-pilot')) list_producers <- Filter(function(x)!x$name %in% c('producer_python','producer_output_root'),list_producers)
if(canonical_profile %in% c('augmentation-pilot','descriptors')) list_producers <- Filter(function(x)x$name!='producer_output_root',list_producers)
