# Dissertation 3.2–3.5, 4.1–4.4: immutable legacy compatibility execution.
canonical_config <- function(path) {
  x <- yaml::read_yaml(path)
  allowed <- c('schema_version','experiment_id','study_root','output_root','python','mode','models','scientific','retrieval','visualization')
  if (length(setdiff(names(x),allowed))) stop('Unknown pipeline configuration key')
  if (!setequal(names(x$scientific),c('d','d_c','K_aug','augmentation_intensity','ema_momentum','peak_learning_rate'))) stop('Unknown or missing scientific setting')
  if (!setequal(names(x$retrieval),c('nonlocal_m','top_k','query_count'))) stop('Unknown or missing retrieval setting')
  stopifnot(x$schema_version == 1, x$mode == 'legacy_checkpoint_validation',
            file.exists(x$python), length(x$models) >= 1, !anyDuplicated(x$models),
            x$scientific$d == 256, x$scientific$d_c == 256,
            x$retrieval$top_k > 0, x$retrieval$nonlocal_m >= 0)
  x
}
canonical_inputs <- function(config, model) {
  root <- file.path(config$study_root, model)
  selected <- jsonlite::read_json(file.path(root, 'selected.json'))
  files <- c(file.path(root, c('effective_configuration.json', 'selected.json', 'embeddings.json', 'embeddings.npy')),
             selected$checkpoint, file.path(config$study_root, 'scene_ids.csv'))
  stopifnot(all(file.exists(files)))
  files
}
canonical_run <- function(stage, request, python) {
  if (!is.null(request$sources)) request$implementation <- as.list(tools::md5sum(request$sources))
  input <- tempfile(fileext='.json'); response <- tempfile()
  on.exit(unlink(c(input, response)), add=TRUE)
  jsonlite::write_json(request, input, auto_unbox=TRUE, null='null', digits=NA)
  dir.create('logs',showWarnings=FALSE)
  logfile <- tempfile(pattern=paste0(format(Sys.time(),'%Y%m%d_%H%M_',tz='Asia/Seoul'),stage,'_'),tmpdir='logs',fileext='.log')
  status <- system2(python, c('python/canonical_pipeline.py', stage, shQuote(input), shQuote(response)),stdout=logfile,stderr=logfile)
  if (status != 0L || !file.exists(response)) stop('Canonical Python stage failed: ', stage, '; ',logfile,'\n',paste(tail(readLines(logfile,warn=FALSE),20L),collapse='\n'))
  path <- readLines(response, warn=FALSE)
  stopifnot(length(path)==1L, file.exists(path), file.info(path)$size > 0)
  receipt <- jsonlite::read_json(path)
  payloads <- switch(stage,accept=vapply(receipt$result$files,function(x)x$path,character(1)),resources=vapply(receipt$result$files,function(x)x$path,character(1)),augment=vapply(receipt$result$files,function(x)x$path,character(1)),queries=vapply(receipt$result$files,function(x)x$path,character(1)),prepare_release=vapply(receipt$result$files,function(x)x$path,character(1)),prepare=vapply(receipt$result$files,function(x)x$path,character(1)),bank=vapply(receipt$result$files,function(x)x$path,character(1)),train=receipt$checkpoint,smoke=receipt$checkpoint,infer=c(receipt$result$embeddings,receipt$result$scene_ids),outputs=vapply(receipt$result$files,function(x)x$path,character(1)),if(!is.null(receipt$result$files))vapply(receipt$result$files,function(x)x$path,character(1)) else character())
  stopifnot(all(file.exists(payloads)))
  c(path,payloads)
}

canonical_source_files <- function(modules) {
  code <- paste0("import sys,json;sys.path.insert(0,'python');from canonical_identity import local_sources;print(json.dumps(local_sources(",jsonlite::toJSON(modules),")))")
  cfg <- yaml::read_yaml(canonical_config_path)
  result <- system2(cfg$python,c('-c',shQuote(code)),stdout=TRUE)
  if (!is.null(attr(result,'status'))) stop('Source closure inspection failed')
  unique(c(unlist(jsonlite::fromJSON(result),use.names=FALSE),'python/canonical_pipeline.py'))
}

canonical_prepared_manifests <- function() {
  x <- yaml::read_yaml('config/ablation10.yml')
  files <- c(file.path(x$prepared_cache,c('acceptance.json','production_cache_manifest.json','canonical_cache_plan.json')),
             file.path(x$s10_root,c('original_inputs/manifest.json','geometry_features/manifest.json')))
  stopifnot(all(file.exists(files)))
  files
}

canonical_finish <- function(config, checkpoints, retrieval, regression=character(), smoke=character()) {
  files <- c(checkpoints, retrieval, regression, smoke)
  stopifnot(all(file.exists(files)), grepl('^[A-Za-z0-9_-]+$',config$experiment_id))
  record <- list(schema_version=1L, experiment_id=config$experiment_id,
    mode=config$mode, scope='adopted checkpoints and retrieval; validation artifacts only in explicit validation profile',
    files=as.list(tools::md5sum(files)), resolved_configuration=config,
    execution_git_commit=system2('git',c('rev-parse','HEAD'),stdout=TRUE))
  key <- digest::digest(record,algo='sha256')
  path <- file.path(config$output_root,'experiments',config$experiment_id,key,'run_manifest.json')
  dir.create(dirname(path),recursive=TRUE,showWarnings=FALSE)
  if (!file.exists(path)) {
    stage <- tempfile(tmpdir=dirname(path))
    jsonlite::write_json(record,stage,auto_unbox=TRUE,pretty=TRUE)
    stopifnot(file.rename(stage,path))
  }
  path
}
