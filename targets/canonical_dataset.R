# Dissertation 3.1–3.5: independent geographic dataset release, bounded CPU/DDP.
list_dataset <- list(
 tar_target(dataset_config_file,producer_config_path,format='file'),
 tar_target(dataset_config,producer_settings(dataset_config_file)),
 tar_target(dataset_output_root,dataset_config$output_root),
 tar_target(dataset_python,canonical_config(canonical_config_path)$python),
 tar_target(dataset_geo_config,c(dataset_config$dataset[c('dataset_id','width_m','centers')],list(output_root=dataset_output_root))),
 tar_target(dataset_geo_sources,unique(producer_geography_sources()),format='file'),
 tar_target(dataset_geo_inputs,producer_geography_inputs(dataset_geo_config),format='file'),
 tar_target(dataset_geography,producer_geography(dataset_geo_config,dataset_geo_inputs,dataset_geo_sources),format='file'),
 tar_target(dataset_export_sources,'R/canonical_dataset.R',format='file'),
 tar_target(dataset_export,{dataset_export_sources;producer_serialize_observations(dataset_geography)},format='file')
)
list_dataset <- c(list_dataset,list(
 tar_target(dataset_release_config,dataset_config$dataset),
 tar_target(dataset_augmentation_config,dataset_config$augmentation),
 tar_target(dataset_training_config,dataset_config[c('output_root','training')]),
 tar_target(dataset_sources,c(canonical_source_files('canonical_dataset'),'config/p4_deterministic_augmentation.yml'),format='file'),
 tar_target(dataset_training_sources,c(canonical_source_files('canonical_training'),'config/model_inputs.yml','config/training.yml','config/ablation10.yml'),format='file'),
 tar_target(dataset_acceptance,canonical_run('accept',list(export=dataset_export[[1]],config=dataset_release_config,output_root=dataset_output_root,sources=dataset_sources),dataset_python),format='file'),
 tar_target(dataset_taxonomy,c('config/training_controller.yml',yaml::read_yaml('config/training_controller.yml')$roots$categories),format='file'),
 tar_target(dataset_resources,{dataset_taxonomy;canonical_run('resources',list(release=dataset_acceptance[[1]],output_root=dataset_output_root,sources=dataset_sources),dataset_python)},format='file'),
 tar_target(dataset_bank,canonical_run('augment',list(release=dataset_acceptance[[1]],resources=dataset_resources[[1]],augmentation=dataset_augmentation_config,output_root=dataset_output_root,sources=dataset_sources),dataset_python),format='file'),
 tar_target(dataset_queries,canonical_run('queries',list(release=dataset_acceptance[[1]],resources=dataset_resources[[1]],output_root=dataset_output_root,sources=dataset_sources),dataset_python),format='file'),
 tar_target(dataset_prepared,canonical_run('prepare_release',list(release=dataset_acceptance[[1]],resources=dataset_resources[[1]],bank=dataset_bank[[1]],queries=dataset_queries[[1]],output_root=dataset_output_root,sources=dataset_sources),dataset_python),format='file'),
 tar_target(dataset_checkpoint,canonical_run('train',list(config=dataset_training_config,prepared=dataset_prepared[[1]],mode=Sys.getenv('FUSE_TRAIN_MODE','train'),sources=dataset_training_sources),dataset_python),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(dataset_inference_config,dataset_config$inference),
 tar_target(dataset_inference_sources,canonical_source_files('canonical_inference'),format='file'),
 tar_target(dataset_embeddings,canonical_run('infer',list(selected=dataset_checkpoint[[1]],inference=dataset_inference_config,output_root=dataset_output_root,sources=dataset_inference_sources),dataset_python),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(dataset_retrieval_config,dataset_config$retrieval),
 tar_target(dataset_evaluation_sources,'python/canonical_evaluation.py',format='file'),
 tar_target(dataset_retrieval,canonical_run('retrieval',list(adopted=dataset_embeddings[[1]],retrieval=dataset_retrieval_config,output_root=dataset_output_root,validate_reference=FALSE,sources=dataset_evaluation_sources),dataset_python),format='file')
))
list_dataset <- c(list_dataset,list(
 tar_target(dataset_descriptor_sources,c('R/scene_descriptors.R','R/canonical_dataset.R'),format='file'),
 tar_target(dataset_descriptors,{dataset_taxonomy;dataset_descriptor_sources;producer_release_descriptors(dataset_geography,dataset_output_root)},format='file'),
 tar_target(dataset_visualization_config,dataset_config$visualization),
 tar_target(dataset_outputs,canonical_run('outputs',list(retrieval=dataset_retrieval[[1]],output_root=dataset_output_root,visualization=dataset_visualization_config,sources=dataset_evaluation_sources),dataset_python),format='file')
))
list_dataset <- c(list_dataset,list(
 tar_target(dataset_inspector_sources,c(canonical_source_files('canonical_inspector'),'tools/retrieval_inspector/viewer.py','tools/retrieval_inspector/app.js','tools/retrieval_inspector/style.css','config/schemas/retrieval_artifact.schema.json'),format='file'),
 tar_target(dataset_inspector,canonical_run('dataset_inspector',list(release=dataset_acceptance[[1]],embeddings=dataset_embeddings[[1]],retrieval=dataset_retrieval[[1]],retrieval_config=dataset_retrieval_config,descriptors=dataset_descriptors[[1]],output_root=dataset_output_root,sources=dataset_inspector_sources),dataset_python),format='file')
))
