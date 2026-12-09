# Same geographic observations: exact deterministic values, no floating tolerance.
args <- commandArgs(trailingOnly=TRUE);stopifnot(length(args)==2)
request <- jsonlite::read_json(args[[1]])
bundle <- readRDS(request$bundle);results <- list()
excluded <- c('scene_id','scene_footprint_id','membership_dataset_id','source_artifact_id')
for (i in seq_along(request$scenes)) {
 spec <- request$scenes[[i]]
 for (role in c('building','road','poi')) {
  actual <- as.data.frame(bundle$observed[[role]])
  actual <- actual[actual$scene_id==spec$actual_scene_id,,drop=FALSE]
  expected <- as.data.frame(arrow::read_parquet(file.path(spec$directory,paste0(role,'_observed.parquet'))))
  expected <- expected[expected$scene_id==spec$original_scene_id,,drop=FALSE]
  actual <- actual[order(actual$source_entity_id),,drop=FALSE];expected <- expected[order(expected$source_entity_id),,drop=FALSE]
  stopifnot(identical(actual$source_entity_id,expected$source_entity_id))
  fields <- setdiff(intersect(names(actual),names(expected)),excluded)
  failed <- fields[!vapply(fields,function(k)isTRUE(all.equal(actual[[k]],expected[[k]],tolerance=0,check.attributes=FALSE)),logical(1))]
  results[[paste(i,role,sep='_')]] <- list(rows=nrow(actual),fields=fields,failed=failed,exact=length(failed)==0)
 }
}
jsonlite::write_json(list(status=if(all(vapply(results,function(x)x$exact,logical(1))))'PASS' else 'FAIL',
    tolerance=0,comparisons=results,scope='two matched centers; entity IDs and original geographic observation columns; raster/relation checks separate'),args[[2]],auto_unbox=TRUE,pretty=TRUE)
# Export only generated numeric arrays using the existing storage convention;
# original Zarr values are checked by the Python reader in a separate process.
source('R/raster_observations.R')
for(i in seq_along(request$scenes)) {
 dir <- file.path(dirname(args[[2]]),paste0('generated_',i));dir.create(dir,showWarnings=FALSE)
 lc <- bundle$landcover[[i]];de <- bundle$dem[[i]]
 write_raw_array(lc$composition,file.path(dir,'lc.f32'))
 write_raw_array(lc$valid_support_ratio,file.path(dir,'lc_support.f32'))
 write_raw_array(lc$valid_mask,file.path(dir,'lc_mask.u8'),'uint8')
 write_raw_array(de$value,file.path(dir,'dem.f32'))
 write_raw_array(de$valid_support_ratio,file.path(dir,'dem_support.f32'))
 write_raw_array(de$valid_mask,file.path(dir,'dem_mask.u8'),'uint8')
}
