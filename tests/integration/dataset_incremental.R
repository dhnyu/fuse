library(targets)
root<-'/mnt/hdd002/dhnyu/fusedata/refactoring/phase4';store<-file.path(root,'250m_store');base<-file.path(root,'250m.yml')
Sys.setenv(FUSE_PROFILE='release',FUSE_PRODUCER_CONFIG=base)
tar_make(store=store) # establish the current DAG before measuring no-change
results<-list()
run<-function(name,expected=character(),failure=FALSE) {
 before<-tar_meta(store=store,fields=c(name,time));started<-Sys.time();outdated<-tar_outdated(store=store)
 error<-tryCatch({tar_make(store=store);NULL},error=function(e)conditionMessage(e))
 after<-tar_meta(store=store,fields=c(name,time,error),complete_only=FALSE)
 ix<-match(after$name,before$name);changed<-is.na(ix)|(!is.na(after$time)&(is.na(before$time[ix])|after$time!=before$time[ix]))
 progress<-tar_progress(store=store)
 executed<-progress$name[progress$progress %in% c('completed','built','errored')]
 payloads<-intersect(executed,c('dataset_geography','dataset_export','dataset_acceptance','dataset_resources','dataset_queries','dataset_bank','dataset_prepared','dataset_checkpoint','dataset_embeddings','dataset_retrieval','dataset_descriptors','dataset_outputs','dataset_inspector'))
 if(failure)stopifnot(!is.null(error),any(after$name=='dataset_checkpoint' & !is.na(after$error))) else stopifnot(is.null(error),setequal(payloads,expected))
 results[[name]]<<-list(status='PASS',expected_payloads=expected,observed_payloads=payloads,executed=executed,outdated=outdated,wall_seconds=as.numeric(difftime(Sys.time(),started,units='secs')),expected_error=failure,error=error)
 jsonlite::write_json(results,file.path(root,'incremental_verified.json'),auto_unbox=TRUE,pretty=TRUE)
}
run('no_change')
prepared<-jsonlite::read_json(tar_read(dataset_prepared,store=store)[[1]]);payload<-prepared$result$entries[[1]]$path
stopifnot(startsWith(payload,file.path(root,'250m/release_prepared/')))
backup<-paste0(payload,'.phase4_preserved_v5');stopifnot(!file.exists(backup),file.rename(payload,backup))
run('missing_prepared','dataset_prepared')
stopifnot(identical(digest::digest(file=payload,algo='sha256'),digest::digest(file=backup,algo='sha256')))
text<-readLines(base);text<-sub('warmup_epochs: 1','warmup_epochs: 3',text,fixed=TRUE)
invalid<-file.path(root,'invalid_schedule.yml');writeLines(text,invalid);Sys.setenv(FUSE_PRODUCER_CONFIG=invalid)
run('failure_propagation',failure=TRUE)
Sys.setenv(FUSE_PRODUCER_CONFIG=base);run('failure_recovery','dataset_checkpoint')
run('final_no_change')
