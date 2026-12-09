# Thesis 3.1–3.2: bounded raw-source pilot using accepted source converters.
producer_settings <- function(path) {
  x <- yaml::read_yaml(path)
  if (!is.null(x$dataset)) {
    stopifnot(x$schema_version==1,x$dataset$width_m %in% c(250,500),x$dataset$crs==5186)
    if(length(setdiff(names(x),c('schema_version','experiment_id','output_root','dataset','augmentation','training','inference','retrieval','visualization'))))stop('Unknown release configuration')
    return(x)
  }
  if (!is.null(x$dataset_id)) {
    stopifnot(setequal(names(x),c('dataset_id','output_root','width_m','centers')),x$width_m %in% c(250,500))
    return(x)
  }
  allowed <- c('experiment_id','schema_version','output_root','raw','scene','augmentation','training','descriptors','visualization','inference','retrieval')
  if (length(setdiff(names(x),allowed))) stop('Unknown producer configuration key')
  if (!is.null(x$experiment_id) && !grepl('^[A-Za-z0-9_-]+$',x$experiment_id)) stop('Invalid experiment_id')
  fields <- list(raw='source',scene=c('width_m','count'),augmentation=c('plan','profile','views','scenes'),descriptors=c('scenes','sources'),visualization='palette',inference=c('split','scenes'),retrieval=c('nonlocal_m','top_k','query_count'))
  for (section in names(fields)) if (length(setdiff(names(x[[section]]),fields[[section]]))) stop('Unsupported configuration in ',section)
  if (!setequal(names(x$scene),c('width_m','count'))) stop('Unsupported scene configuration')
  if (!setequal(names(x$augmentation),c('plan','profile','views','scenes'))) stop('Unsupported augmentation configuration')
  stopifnot(x$schema_version == 1, x$raw$source %in% c('building','road','poi','landcover','dem'),
            x$scene$width_m > 0, x$scene$count > 0)
  x
}
producer_raw_input <- function(x) {
  cfg <- yaml::read_yaml('config/preprocessing.yml')
  file.path(cfg$paths$source_dir,cfg$sources[[x$raw$source]])
}
producer_raw <- function(settings, raw, implementation) {
  cfg <- yaml::read_yaml('config/preprocessing.yml')
  key <- digest::digest(list(raw=tools::md5sum(raw),source=settings$raw,implementation=tools::md5sum(implementation),environment=list(R=R.version.string,sf=sf::sf_extSoftVersion())),algo='sha256')
  root <- file.path(settings$output_root,'raw_pilot',key)
  receipt <- file.path(root,'staging','qc',paste0(settings$raw$source,'_result.json'))
  if (!file.exists(receipt)) {
    # Existing scripts own the conversion logic and their smoke limits.
    dir.create(root,recursive=TRUE,showWarnings=FALSE)
    for (field in c('output_dir','staging_dir','report_dir','log_dir')) cfg$paths[[field]] <- file.path(root,switch(field,output_dir='outputs',staging_dir='staging',report_dir='reports',log_dir='logs'))
    cfg$runtime$workers <- cfg$runtime$io_workers <- 1L
    config <- file.path(root,'resolved_preprocessing.yml');yaml::write_yaml(cfg,config)
    role <- settings$raw$source
    script <- c(building='01_building.R',road='02_road.R',poi='03_poi.R',landcover='04_landcover.R',dem='05_dem.R')[[role]]
    status <- system2(file.path(R.home('bin'),'Rscript'),c(file.path('scripts/preprocess',script),'--mode=smoke',shQuote(paste0('--config=',config))),stdout=file.path(root,'stdout.log'),stderr=file.path(root,'stderr.log'))
    if (status != 0) stop('Raw-source smoke failed; inspect ',root)
  }
  result <- jsonlite::read_json(receipt,simplifyVector=TRUE)
  stopifnot(result$status=='PASS',file.exists(result$staging_path))
  checksum_path <- file.path(root,'artifact_checksum.json')
  actual <- digest::digest(result$staging_path,algo='sha256',file=TRUE)
  if (file.exists(checksum_path)) {
    stopifnot(identical(jsonlite::read_json(checksum_path)$sha256,actual))
  } else jsonlite::write_json(list(sha256=actual,path=result$staging_path),checksum_path,auto_unbox=TRUE)
  c(receipt,result$staging_path,checksum_path)
}
producer_road_scenes <- function(settings, raw_files) {
  if (settings$raw$source!='road') stop('Current bounded scene pilot supports road source only; multimodal production not yet integrated')
  path <- raw_files[grepl('\\.gpkg$',raw_files)]
  road <- sf::st_read(path,layer='links',quiet=TRUE)
  road <- sf::st_transform(road,5186)
  centers <- sf::st_coordinates(sf::st_centroid(sf::st_geometry(road[seq_len(min(settings$scene$count,nrow(road))),])))
  windows <- square_footprints(centers[,1],centers[,2],settings$scene$width_m,5186)
  ids <- vapply(seq_len(nrow(centers)),function(i) digest::digest(list(center=centers[i,],width=settings$scene$width_m),algo='sha256'),character(1))
  stopifnot(!anyDuplicated(ids))
  scenes <- sf::st_sf(scene_id=ids,geometry=windows)
  road$source_entity_id <- as.character(road$LINK_ID)
  members <- data.table::rbindlist(lapply(seq_len(nrow(scenes)),function(i) {
    hits <- sf::st_intersects(scenes[i,],road)[[1]]
    data.table::data.table(scene_id=ids[i],source_entity_id=road$source_entity_id[hits])
  }))
  observed <- clip_geometry_by_scene(road,members,scenes,'road')
  stopifnot(all(sf::st_is_valid(observed)),!any(sf::st_is_empty(observed)))
  positions <- geometry_bbox_centers(observed)
  origins <- geometry_bbox_centers(sf::st_geometry(scenes)[match(members$scene_id,scenes$scene_id)])
  attributes <- sf::st_drop_geometry(road)[match(members$source_entity_id,road$source_entity_id),,drop=FALSE]
  attributes$relative_center_x_m <- positions[,1]-origins[,1]
  attributes$relative_center_y_m <- positions[,2]-origins[,2]
  attributes$observed_length_m <- as.numeric(sf::st_length(observed))
  key <- digest::digest(list(inputs=tools::md5sum(raw_files),scene=settings$scene,implementation=tools::md5sum(c('R/canonical_producers.R','R/vector_observations.R','R/scene_index_support.R')),environment=list(R=R.version.string,sf=sf::sf_extSoftVersion())),algo='sha256')
  root <- file.path(settings$output_root,'scene_pilot',key);dir.create(root,recursive=TRUE,showWarnings=FALSE)
  output <- file.path(root,'scenes.rds')
  if (!file.exists(output)) {
    tmp <- tempfile(tmpdir=root)
    saveRDS(list(scenes=scenes,membership=members,observed=observed,attributes=attributes,source_scope='first 100 raw road links; incomplete road topology, no B/P/rasters',width_m=settings$scene$width_m),tmp)
    stopifnot(file.rename(tmp,output))
  }
  saved <- readRDS(output)
  stopifnot(identical(saved$width_m,settings$scene$width_m),identical(as.data.frame(saved$membership),as.data.frame(members)),identical(sf::st_as_binary(saved$observed),sf::st_as_binary(observed)))
  output
}
producer_bank_inputs <- function(settings) {
  plan <- jsonlite::read_json(settings$augmentation$plan,simplifyVector=TRUE)
  c(settings$augmentation$plan,plan$parent_tar,plan$resources_path)
}
producer_descriptor_input_files <- function(settings) {
  cfg <- jsonlite::read_json('config/s11_execution.json',simplifyVector=FALSE)
  lock <- jsonlite::read_json('config/s11_representation_analysis.lock.json',simplifyVector=FALSE)
  gallery <- jsonlite::read_json(lock$parents$gallery$path,simplifyVector=TRUE)$body$rows
  ids <- head(sort(gallery$scene_id,method='radix'),settings$descriptors$scenes)
  index <- arrow::read_parquet(cfg$p3_pins$index$path,as_data_frame=TRUE)
  selected <- index[match(ids,index$scene_id),,drop=FALSE]
  stopifnot(!anyNA(selected$scene_id))
  files <- c(unlist(lapply(cfg$p3_pins,function(x) x$path),use.names=FALSE),
    unlist(lapply(lock$parents[c('gallery','models','categories')],function(x)x$path),use.names=FALSE),
    file.path(cfg$p3_root,'shards',selected$branch_id,selected$payload_filename),names(settings$descriptors$sources),
    'config/s11_representation_analysis.json','config/s11_representation_analysis.lock.json','config/s11_execution.json',
    'config/schemas/s11_representation_analysis.schema.json',
    '/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/descriptor_acceptance/accepted/descriptors.parquet')
  stopifnot(all(file.exists(files)))
  unique(files)
}

producer_converter_sources <- function(settings) {
  name <- c(building='01_building.R',road='02_road.R',poi='03_poi.R',landcover='04_landcover.R',dem='05_dem.R')[[settings$raw$source]]
  c('R/canonical_producers.R','R/preprocessing_utils.R',file.path('scripts/preprocess',name),'config/preprocessing.yml',file.path('config/data_contracts',paste0(settings$raw$source,'.yml')))
}

producer_original_input_files <- function(config) {
  x <- yaml::read_yaml('config/ablation10.yml')
  if (config$split=='evaluation') {
    manifest <- file.path(x$s10_root,'original_inputs','manifest.json')
    rows <- jsonlite::read_json(manifest,simplifyVector=TRUE)$body$samples
    stopifnot(config$scenes>0,config$scenes<=nrow(rows))
    c(manifest,file.path(x$s10_root,'geometry_features','manifest.json'),file.path(x$s10_root,'original_inputs',head(rows$path,config$scenes)))
  } else if (config$split=='validation') canonical_prepared_manifests()[1:3]
  else stop('Unsupported inference split')
}

producer_e2e_input_files <- function(config, stage="observations") {
  # All original shard bytes, fixed validation payloads and frozen training-only
  # resources are tracked, not just directory existence.
  code <- paste0("import sys,json;sys.path.insert(0,'python');from canonical_prepared import input_files;print(json.dumps(input_files(json.loads(",jsonlite::toJSON(as.character(jsonlite::toJSON(config,auto_unbox=TRUE)),auto_unbox=TRUE),"),stage=",jsonlite::toJSON(stage,auto_unbox=TRUE),")))")
  result <- system2(yaml::read_yaml('config/thesis_pipeline.yml')$python,c('-c',shQuote(code)),stdout=TRUE)
  if (!is.null(attr(result,'status'))) stop('Observation input discovery failed')
  unlist(jsonlite::fromJSON(result),use.names=FALSE)
}

producer_inspector_inputs <- function(config) {
  manifest <- file.path(config$study_root,'analysis','manifest.json')
  x <- jsonlite::read_json(manifest)
  files <- vapply(x$files,function(row)row$path,character(1))
  legacy <- '/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_composite_c_e067ad37b57973b09f35349b'
  c(manifest,files,file.path(config$study_root,'scene_ids.csv'),x$descriptor_definition,
    file.path(dirname(x$descriptor_definition),'descriptors.parquet'),
    file.path(legacy,c('config.json','index.json','runtime.js','composite/catalog.json')),
    '/mnt/hdd002/dhnyu/fusedata/experiments/ablation5_20261116/viewer_20261116_v5/build_receipt.json')
}
producer_inspector <- function(config,inputs,sources) {
  # Native ten-model Composite C data contract; no server lifecycle operations.
  manifest <- jsonlite::read_json(file.path(config$study_root,'analysis','manifest.json'))
  for (row in manifest$files) stopifnot(identical(digest::digest(file=row$path,algo='sha256',serialize=FALSE),row$sha256))
  stopifnot(manifest$query_count==9000,identical(config$study_root,'/mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119'))
  binding <- list(inputs=as.list(tools::md5sum(inputs)),sources=as.list(tools::md5sum(sources)),python=config$python)
  key <- digest::digest(binding,algo='sha256')
  root <- file.path(config$output_root,'native_inspector',key)
  final <- file.path(root,'bundle');receipt <- file.path(final,'build_receipt.json')
  if (!file.exists(receipt)) {
    dir.create(root,recursive=TRUE,showWarnings=FALSE)
    stage <- tempfile(pattern='bundle_stage_',tmpdir=root)
    status <- system2(config$python,c('scripts/retrieval10/build.py','--output',shQuote(stage)),
      stdout=file.path(root,'build.log'),stderr=file.path(root,'build_error.log'))
    if (status!=0)stop('Native Inspector producer failed: ',paste(readLines(file.path(root,'build_error.log')),collapse='\n'))
    value <- jsonlite::read_json(file.path(stage,'build_receipt.json'))
    stopifnot(value$validated_retrieval_rows==1800000,value$queries==9000)
    stopifnot(!dir.exists(final),file.rename(stage,final))
    jsonlite::write_json(binding,file.path(root,'input_identity.json'),auto_unbox=TRUE,pretty=TRUE)
  }
  value <- jsonlite::read_json(receipt)
  files <- file.path(final,names(value$outputs))
  stopifnot(all(file.exists(files)),value$validated_retrieval_rows==1800000)
  actual <- vapply(files,function(path)digest::digest(file=path,algo='sha256',serialize=FALSE),character(1))
  stopifnot(identical(unname(actual),unname(unlist(value$outputs))))
  c(receipt,file.path(root,'input_identity.json'),files)
}

producer_finish <- function(config, outputs) {
 stopifnot(all(file.exists(outputs)))
 experiment <- config$experiment_id
 if (is.null(experiment)) experiment <- 'bounded_original_observations'
 inputs <- as.list(vapply(outputs,function(p)digest::digest(file=p,algo='sha256',serialize=FALSE),character(1)))
 record <- list(status='complete',experiment_id=experiment,resolved_configuration=config,
   artifacts=inputs,git_commit=system2('git',c('rev-parse','HEAD'),stdout=TRUE),
   dirty_worktree=system2('git',c('diff','--quiet'))!=0L,
   scope='functional original-observation pilot; frozen parent training resources and P5 validation queries; not full thesis training')
 root <- file.path(config$output_root,'experiments',experiment,digest::digest(record,algo='sha256'))
 dir.create(root,recursive=TRUE,showWarnings=FALSE)
 manifest <- file.path(root,'run_manifest.json');resolved <- file.path(root,'resolved_config.yaml')
 if(!file.exists(manifest)) {
  yaml::write_yaml(config,paste0(resolved,'.stage'));stopifnot(file.rename(paste0(resolved,'.stage'),resolved))
  jsonlite::write_json(record,paste0(manifest,'.stage'),auto_unbox=TRUE,pretty=TRUE)
  stopifnot(file.rename(paste0(manifest,'.stage'),manifest))
 }
 c(manifest,resolved)
}
