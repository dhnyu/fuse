# One branch per final thesis model; original assets remain external file inputs.
# GPU controller serializes six-scene real inference for each model (one thread).
list_canonical <- list(
 tar_target(thesis_run_manifest, canonical_finish(thesis_config,thesis_checkpoints,thesis_retrieval), format='file'),
 tar_target(thesis_prepared_manifests, canonical_prepared_manifests(), format='file'),
 tar_target(thesis_training_smoke_sources, c(canonical_source_files(c('canonical_training','ablation10_runtime')),'config/ablation10.yml','config/training.yml','config/model_inputs.yml','config/producer_pilot.yml'), format='file'),
 tar_target(thesis_training_smoke, {thesis_prepared_manifests; thesis_training_smoke_sources; thesis_checkpoints; canonical_run('smoke',list(output_root=thesis_artifact_config$output_root,sources=thesis_training_smoke_sources,config=thesis_artifact_config),thesis_python)}, format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(thesis_config_file, canonical_config_path, format='file'),
 tar_target(thesis_config, canonical_config(thesis_config_file)),
 tar_target(thesis_artifact_config, thesis_config[c('study_root','output_root','scientific')]),
 tar_target(thesis_python, thesis_config$python),
 tar_target(thesis_models, as.list(thesis_config$models), iteration='list'),
 tar_target(thesis_retrieval_config, thesis_config$retrieval),
 tar_target(thesis_adoption_source, c('python/canonical_pipeline.py','python/canonical_identity.py'), format='file'),
 tar_target(thesis_evaluation_source, 'python/canonical_evaluation.py', format='file'),
 tar_target(thesis_legacy_inputs, canonical_inputs(thesis_artifact_config, thesis_models), pattern=map(thesis_models), format='file'),
 tar_target(thesis_checkpoints, {thesis_legacy_inputs; thesis_adoption_source; canonical_run('adopt',list(config=thesis_artifact_config, model=thesis_models),thesis_python)}, pattern=map(thesis_models,thesis_legacy_inputs), format='file'),
 tar_target(thesis_retrieval, {thesis_adoption_source; thesis_evaluation_source; canonical_run('retrieval',list(adopted=thesis_checkpoints,retrieval=thesis_retrieval_config,output_root=thesis_artifact_config$output_root),thesis_python)}, pattern=map(thesis_checkpoints), format='file'),
 tar_target(thesis_inference_sources, c(canonical_source_files(c('canonical_inference')), 'config/training.yml','config/model_inputs.yml','config/ablation10.yml'), format='file'),
 tar_target(thesis_inference_regression, {thesis_prepared_manifests; thesis_inference_sources; thesis_adoption_source; canonical_run('regression',list(adopted=thesis_checkpoints,output_root=thesis_artifact_config$output_root,sources=thesis_inference_sources),thesis_python)},pattern=map(thesis_checkpoints),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02')))
)

if (canonical_profile!='validation') list_canonical <- Filter(function(x) !x$name %in% c('thesis_training_smoke','thesis_training_smoke_sources','thesis_inference_regression','thesis_inference_sources','thesis_prepared_manifests'),list_canonical)
