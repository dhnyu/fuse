# Existing P3 members and storage layout; no model tensors in the R target store.
producer_serialize_observations <- function(files) {
 bundle <- readRDS(files[[2]])
 export_id<-digest::digest(list(geographic=sha256_file(files[[2]]),implementation=body(producer_serialize_observations)),algo='sha256')
 root <- file.path(dirname(files[[2]]),'p3_members',export_id)
 marker <- file.path(root,'export.json')
 if(file.exists(marker)) {
  accepted<-jsonlite::read_json(marker);stopifnot(accepted$status=='complete')
  for(f in accepted$files)stopifnot(file.exists(f$path),identical(sha256_file(f$path),f$sha256))
  return(c(marker,vapply(accepted$files,`[[`,character(1),'path')))
 }
 dir.create(file.path(root,'vector'),recursive=TRUE,showWarnings=FALSE)
 dir.create(file.path(root,'raster'),showWarnings=FALSE);dir.create(file.path(root,'relations'),showWarnings=FALSE);dir.create(file.path(root,'topology'),showWarnings=FALSE)
 oc<-load_observation_config(observation_contract_paths())
 for(role in names(bundle$observed))write_standard_geoparquet(bundle$observed[[role]],file.path(root,'vector',paste0(role,'_observed.parquet')),oc)
 arrow::write_parquet(bundle$object_environment,file.path(root,'raster','object_raster_context.parquet'))
 arrow::write_parquet(bundle$relations,file.path(root,'relations','relation_edges.parquet'))
 arrow::write_parquet(bundle$topology,file.path(root,'topology','source_topology.parquet'))
 rows<-data.table::rbindlist(lapply(seq_along(bundle$scene_records),function(i) {
  s<-bundle$scene_records[[i]];data.table::as.data.table(c(s,list(zarr_index=as.integer(i-1),lc_height=100L,lc_width=100L,dem_height=17L,dem_width=17L,row_order='north_to_south',column_order='west_to_east',lc_pixel_width_m=(s$xmax-s$xmin)/100,lc_pixel_height_m=-(s$ymax-s$ymin)/100,dem_pixel_width_m=(s$xmax-s$xmin)/17,dem_pixel_height_m=-(s$ymax-s$ymin)/17)))
 }))
 arrow::write_parquet(rows,file.path(root,'raster','scene_raster_index.parquet'))
 for(i in seq_along(bundle$landcover)) {
  directory<-file.path(root,'raster',paste0('raw_',i-1));dir.create(directory,showWarnings=FALSE)
  lc<-bundle$landcover[[i]];de<-bundle$dem[[i]]
  for(name in c('composition','valid_support_ratio','valid_mask'))write_raw_array(lc[[name]],file.path(directory,paste0('lc_',name,'.bin')),if(name=='valid_mask')'uint8' else 'float32')
  for(name in c('value','valid_support_ratio','valid_mask'))write_raw_array(de[[name]],file.path(directory,paste0('dem_',name,'.bin')),if(name=='valid_mask')'uint8' else 'float32')
 }
 write_json_file(list(status='complete',geographic_receipt=files[[1]],geographic_sha256=sha256_file(files[[2]]),root=root,scenes=bundle$scene_records,width_m=bundle$binding$config$width_m,files=lapply(list.files(root,recursive=TRUE,full.names=TRUE),function(p)list(path=p,sha256=sha256_file(p)))),paste0(marker,'.stage'))
 stopifnot(file.rename(paste0(marker,'.stage'),marker))
 c(marker,list.files(root,recursive=TRUE,full.names=TRUE))
}

# Appendix C: same descriptor kernels, explicit observation-window area.
producer_release_descriptors <- function(geographic,output_root) {
 source('R/scene_descriptors.R')
 bundle<-readRDS(geographic[[2]])
 categories<-yaml::read_yaml('config/training_controller.yml')$roots$categories
 entries<-jsonlite::read_json(categories)$entries
 binding<-list(geographic=sha256_file(geographic[[2]]),implementation=c(sha256_file('R/scene_descriptors.R'),sha256_file('R/canonical_dataset.R')),taxonomy=sha256_file(categories))
 root<-file.path(output_root,'release_descriptors',digest::digest(binding,algo='sha256'))
 dir.create(root,recursive=TRUE,showWarnings=FALSE);path<-file.path(root,'descriptors.json')
 records<-lapply(Filter(function(r)r$split=='evaluation',bundle$scene_records),function(scene) {
  rows<-lapply(bundle$observed,function(x)x[x$scene_id==scene$scene_id,])
  geometry<-lapply(rows,function(x)sf::st_as_sfc(structure(x$observed_geometry,class='WKB'),crs=5186))
  edges<-bundle$relations[bundle$relations$scene_id==scene$scene_id,]
  node_ids<-unlist(lapply(rows,function(x)x$local_entity_id),use.names=FALSE)
  edges<-as.data.frame(edges)[,c('source_local_entity_id','destination_local_entity_id','relation_mask'),drop=FALSE]
  relation<-s11_relation_descriptors(edges,node_ids)
  i<-match(scene$scene_id,vapply(bundle$scene_records,`[[`,character(1),'scene_id'))
  lc<-bundle$landcover[[i]];de<-bundle$dem[[i]]
  desc<-c(producer_area_descriptors(geometry$building,geometry$road,geometry$poi,(scene$xmax-scene$xmin)*(scene$ymax-scene$ymin)),relation[c('relation_composition','mean_relational_degree')],list(
   building_use_composition=s11_resolve_categories(rows$building$A9,entries,'A9'),building_structure_composition=s11_resolve_categories(rows$building$A11,entries,'A11'),
   road_type_composition=s11_resolve_categories(rows$road$ROAD_TYPE,entries,'ROAD_TYPE'),road_hierarchy_composition=s11_resolve_categories(rows$road$ROAD_RANK,entries,'ROAD_RANK'),mean_lane_count=s11_mean(rows$road$LANES,positive=TRUE),poi_l2_composition=s11_resolve_categories(s11_poi_l2_keys(rows$poi),entries,'CLASS_L2'),landcover_composition=s11_landcover(matrix(lc$composition,nrow=22),as.vector(lc$valid_support_ratio))),s11_dem(as.vector(de$value),as.vector(de$valid_support_ratio)))
  stopifnot(length(desc)==22)
  list(scene_id=scene$scene_id,window_area_m2=(scene$xmax-scene$xmin)^2,lc_cell_area_m2=((scene$xmax-scene$xmin)/100)^2,dem_cell_area_m2=((scene$xmax-scene$xmin)/17)^2,descriptors=desc)
 })
 if(!file.exists(path)) {write_json_file(list(status='complete',binding=binding,records=records),paste0(path,'.stage'));stopifnot(file.rename(paste0(path,'.stage'),path))}
 path
}

# Preserve the accepted 500 m kernel byte-for-byte; parameterize its density units.
producer_area_descriptors <- function(buildings,roads,pois,area_m2) {
 stopifnot(is.finite(area_m2),area_m2>0)
 x<-s11_geometry_descriptors(buildings,roads,pois)
 for(k in c('building_coverage','road_density','poi_density'))x[[k]]$value<-x[[k]]$value*(250000/area_m2)
 if(x$building_coverage$value>1+1e-10)stop('Coverage exceeds actual scene window')
 x
}
