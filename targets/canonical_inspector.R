# Native existing Inspector contract. CPU one worker, no model/server execution.
list_inspector <- list(
 tar_target(inspector_config_file,canonical_config_path,format='file'),
 tar_target(inspector_config,canonical_config(inspector_config_file)),
 tar_target(inspector_sources,c('R/canonical_producers.R','scripts/retrieval10/build.py','scripts/retrieval10/compare.js','scripts/retrieval10/compare.css','scripts/retrieval10/index.html'),format='file'),
 tar_target(inspector_inputs,producer_inspector_inputs(inspector_config),format='file'),
 tar_target(inspector_native_bundle,producer_inspector(inspector_config,inspector_inputs,inspector_sources),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_05')))
)
