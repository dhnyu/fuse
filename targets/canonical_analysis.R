# Dissertation 4.3/4.4 and Appendices B/C. Existing selected embeddings, no GPU.
list_analysis <- list(
 tar_target(analysis_config_file,producer_config_path,format='file'),
 tar_target(analysis_config,yaml::read_yaml(analysis_config_file)),
 tar_target(analysis_python,canonical_config(canonical_config_path)$python),
 tar_target(analysis_output_root,analysis_config$output_root),
 tar_target(analysis_input_config,analysis_config[c('study_root','descriptor_root','output_root')]),
 tar_target(analysis_sources,c('python/canonical_pipeline.py','python/canonical_analysis.py','python/canonical_identity.py'),format='file'),
 tar_target(analysis_immutable_inputs,{pins<-jsonlite::read_json(file.path(analysis_input_config$study_root,'analysis/manifest.json'));c(vapply(pins$files,function(x)x$path,character(1)),file.path(analysis_input_config$study_root,'analysis/manifest.json'),
  file.path(analysis_input_config$study_root,'scene_ids.csv'),file.path(analysis_input_config$descriptor_root,c('manifest.json','descriptors.parquet','dictionary.json')),
  file.path(analysis_input_config$study_root,rep(yaml::read_yaml('config/ablation10.yml')$models,each=2),rep(c('embeddings.npy','embeddings.json'),times=10)))},format='file'),
 tar_target(analysis_inputs,{analysis_immutable_inputs;canonical_run('load_inputs',list(config=analysis_input_config,sources=analysis_sources),analysis_python)},format='file'),
 tar_target(analysis_retrieval_config,analysis_config$retrieval),
 tar_target(analysis_reference_validation,analysis_config$mode=='thesis'),
 tar_target(analysis_reference_config,analysis_config$references),
 tar_target(analysis_Q_reference,file.path(analysis_reference_config$q_root,'tables/descriptor_Q_summary.csv'),format='file'),
 tar_target(analysis_MC_reference,file.path(analysis_reference_config$q_root,'tables/paired_deltaQ_summary.csv'),format='file'),
 tar_target(analysis_umap_reference,file.path(analysis_reference_config$umap_root,'umap/umap_coordinates.parquet'),format='file'),
 tar_target(analysis_spatial_reference,file.path(analysis_reference_config$spatial_root,'spatial_autocorrelation/embedding_pca_geographic_moran.csv'),format='file'),
 tar_target(analysis_variogram_reference,file.path(analysis_reference_config$umap_root,'tables/variogram_bin_statistics.csv'),format='file'),
 tar_target(analysis_figure_references,c(list.files(file.path(analysis_reference_config$q_root,'figures'),pattern='\\.svg$',full.names=TRUE),list.files(file.path(analysis_reference_config$umap_root,'figures'),pattern='\\.svg$',full.names=TRUE)),format='file'),
 tar_target(analysis_random_threshold,analysis_retrieval_config$nonlocal_m),
 tar_target(analysis_umap_config,analysis_config$umap),
 tar_target(analysis_spatial_config,analysis_config$spatial),
 tar_target(analysis_variogram_config,analysis_config$variogram),
 tar_target(analysis_contrast_config,analysis_config$contrasts),
 tar_target(analysis_rankings,canonical_run('ranking_analysis',list(inputs=analysis_inputs[[1]],retrieval=analysis_retrieval_config,output_root=analysis_output_root,sources=analysis_sources),analysis_python),format='file'),
 tar_target(analysis_random,canonical_run('random_analysis',list(inputs=analysis_inputs[[1]],nonlocal_m=analysis_random_threshold,output_root=analysis_output_root,sources=analysis_sources),analysis_python),format='file'),
 tar_target(analysis_Q,{analysis_Q_reference;canonical_run('descriptor_analysis',list(validate_reference=analysis_reference_validation,inputs=analysis_inputs[[1]],rankings=analysis_rankings[[1]],random=analysis_random[[1]],reference=analysis_reference_config$q_root,output_root=analysis_output_root,sources=analysis_sources),analysis_python )},format='file'),
 tar_target(analysis_MC,{analysis_MC_reference;canonical_run('contrasts_analysis',list(validate_reference=analysis_reference_validation,q=analysis_Q[[1]],contrasts=analysis_contrast_config,reference=analysis_reference_config$q_root,output_root=analysis_output_root,sources=analysis_sources),analysis_python )},format='file'),
 tar_target(analysis_umap,{analysis_umap_reference;canonical_run('umap_analysis',list(validate_reference=analysis_reference_validation,inputs=analysis_inputs[[1]],umap=analysis_umap_config,reference=analysis_reference_config$umap_root,output_root=analysis_output_root,sources=analysis_sources),analysis_python )},format='file'),
 tar_target(analysis_spatial,{analysis_spatial_reference;canonical_run('spatial_analysis',list(validate_reference=analysis_reference_validation,inputs=analysis_inputs[[1]],spatial=analysis_spatial_config,reference=analysis_reference_config$spatial_root,output_root=analysis_output_root,sources=analysis_sources),analysis_python )},format='file'),
 tar_target(analysis_variogram,{analysis_variogram_reference;canonical_run('variogram_analysis',list(validate_reference=analysis_reference_validation,inputs=analysis_inputs[[1]],variogram=analysis_variogram_config,reference=analysis_reference_config$umap_root,output_root=analysis_output_root,sources=analysis_sources),analysis_python )},format='file')
)
list_analysis <- c(list_analysis,list(
 tar_target(analysis_visualization_config,analysis_config$visualization),
 tar_target(analysis_figures,{analysis_figure_references;canonical_run('figure_analysis',list(validate_reference=analysis_reference_validation,q=analysis_Q[[1]],contrasts=analysis_MC[[1]],umap=analysis_umap[[1]],spatial=analysis_spatial[[1]],variogram=analysis_variogram[[1]],reference_q=analysis_reference_config$q_root,reference_umap=analysis_reference_config$umap_root,visualization=analysis_visualization_config,output_root=analysis_output_root,sources=analysis_sources),analysis_python )},format='file')
))
