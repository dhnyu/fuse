#!/usr/bin/env Rscript
args <- commandArgs(trailingOnly=TRUE)
profile <- if (length(args)) args[[1]] else 'thesis'
if (profile=='adopt') profile <- 'thesis'
Sys.setenv(FUSE_PROFILE=profile)
if(profile=='analysis') Sys.setenv(FUSE_PRODUCER_CONFIG='config/analysis.yml')
if (length(args)>1) {
 path <- normalizePath(args[[2]],mustWork=TRUE)
 if (profile %in% c('thesis','validation','inspector')) Sys.setenv(FUSE_CONFIG=path) else Sys.setenv(FUSE_PRODUCER_CONFIG=path)
}
stopifnot(profile %in% c('thesis','validation','raw-pilot','augmentation-pilot','train','resume','descriptors','e2e','geographic','inspector','release','analysis'))
store <- file.path('/mnt/hdd002/dhnyu/fusedata/targets',paste0('fuse-canonical-',profile))
targets::tar_make(script='_targets.R',store=store)
