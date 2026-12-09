library(targets)
root<-'/mnt/hdd002/dhnyu/fusedata/refactoring/phase4';store<-file.path(root,'250m_store');base<-file.path(root,'250m.yml')
text<-readLines(base);at<-grep('  geometry_normalization_m:',text);text<-append(text,c('  geometry:','    minimum_radial_frequency: 1.1'),after=at)
path<-file.path(root,'fourier.yml');writeLines(text,path)
Sys.setenv(FUSE_PROFILE='release',FUSE_PRODUCER_CONFIG=base)
tar_make(store=store) # establish base after implementation changes
old<-tar_read(dataset_checkpoint,store=store)[[1]];start<-Sys.time()
Sys.setenv(FUSE_PRODUCER_CONFIG=path);tar_validate();tar_make(store=store)
progress<-tar_progress(store=store);executed<-progress$name[progress$progress=='completed'];new<-tar_read(dataset_checkpoint,store=store)[[1]]
stopifnot(old!=new,!any(c('dataset_geography','dataset_export','dataset_descriptors') %in% executed),all(c('dataset_acceptance','dataset_prepared','dataset_checkpoint','dataset_embeddings') %in% executed))
jsonlite::write_json(list(status='PASS',changed='minimum_radial_frequency 1 -> 1.1',executed=executed,reused=progress$name[progress$progress=='skipped'],old_selected=old,new_selected=new,seconds=as.numeric(difftime(Sys.time(),start,units='secs'))),file.path(root,'fourier_incremental.json'),auto_unbox=TRUE,pretty=TRUE)
Sys.setenv(FUSE_PRODUCER_CONFIG=base);tar_make(store=store)
