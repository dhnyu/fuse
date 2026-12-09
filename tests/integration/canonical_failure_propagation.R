# Isolated failure injection into the actual bank -> prepare -> training chain.
# Usage: Rscript ... <existing e2e config> <valid bank receipt> <external test root>
args <- commandArgs(trailingOnly=TRUE);stopifnot(length(args)==3L)
root <- normalizePath(args[[3]],mustWork=TRUE)
cfg <- yaml::read_yaml(args[[1]]);cfg$output_root <- file.path(root,'artifacts')
config <- file.path(root,'config.yml');yaml::write_yaml(cfg,config)
bank <- jsonlite::read_json(args[[2]]);bank$status <- 'incomplete'
failure <- file.path(root,'incomplete_bank.json');jsonlite::write_json(bank,failure,auto_unbox=TRUE,digits=NA)
script <- file.path(root,'targets.R')
writeLines(c(
 "Sys.setenv(FUSE_PROFILE='e2e')",
 paste0("Sys.setenv(FUSE_PRODUCER_CONFIG=",deparse(config),")"),
 "pipeline <- source('_targets.R')$value",
 paste0("failure_path <- ",deparse(failure)),
 "pipeline <- Filter(function(x)x$name!='e2e_bank',pipeline)",
 "c(pipeline,list(targets::tar_target(failure_bank_input,failure_path,format='file'),targets::tar_target(e2e_bank,failure_bank_input,format='file')))"
),script)
store <- file.path(root,'store');started <- Sys.time()
error <- tryCatch({targets::tar_make(script=script,store=store);NULL},error=function(e)conditionMessage(e))
meta <- targets::tar_meta(store=store,fields=c(name,error),complete_only=FALSE)
failed <- meta$name[!is.na(meta$error)]
stopifnot(!is.null(error),'e2e_prepared' %in% failed,
          !targets::tar_exist_objects(names='e2e_checkpoint',store=store))
jsonlite::write_json(list(status='PASS',expected_failed='e2e_prepared',observed_failed=failed,
 downstream_training_executed=FALSE,wall_seconds=as.numeric(difftime(Sys.time(),started,units='secs')),error=error),
 file.path(root,'result.json'),auto_unbox=TRUE,pretty=TRUE)
