# Dissertation 3.1–3.3: bounded multimodal observations from verified study data.
# Reuses P2 membership, clipping, raster support and relation algorithms unchanged.
# Output is a geographic observation bundle, not yet a formal P3 acceptance.
producer_geography_sources <- function() {
 c('R/canonical_geography.R','R/config_paths.R','R/contracts.R','R/io_spatial.R','config/research_paths.yml',membership_contract_paths(),'R/spatial_membership.R','R/vector_observations.R',
   'R/raster_observations.R','R/spatial_relations.R','R/spatial_observations.R','config/p2_base_spatial.yml','R/scene_index_support.R',
   observation_contract_paths(),raster_observation_contract_paths(),relation_contract_paths())
}
producer_geography_inputs <- function(config) {
 p <- yaml::read_yaml('config/research_paths.yml')$inputs
 unlist(p[c('building','road','poi','landcover','dem','study_manifest')],use.names=FALSE)
}
producer_geography <- function(config,inputs,sources) {
 state <- membership_thread_state();on.exit(restore_membership_threads(state),add=TRUE)
 set_membership_threads(1L)
 paths <- yaml::read_yaml('config/research_paths.yml')
 manifest <- jsonlite::read_json(paths$inputs$study_manifest)
 stopifnot(manifest$status=='PASS',config$width_m %in% c(250,500),length(config$centers)>0)
 for (role in c('building','road','poi','landcover','dem')) {
   record <- manifest$outputs[[role]]
   stopifnot(identical(record$path,paths$inputs[[role]]),identical(sha256_file(record$path),record$sha256))
 }
 binding <- list(config=config,inputs=as.list(tools::md5sum(inputs)),sources=as.list(tools::md5sum(sources)),
                 environment=list(R=R.version.string,sf=sf::sf_extSoftVersion(),terra=as.character(packageVersion('terra'))))
 key <- digest::digest(binding,algo='sha256')
 root <- file.path(config$output_root,'geographic',key)
 final <- file.path(root,'observations.rds');receipt <- file.path(root,'receipt.json')
 if (file.exists(receipt)) {
   saved <- jsonlite::read_json(receipt);stopifnot(saved$status=='complete',identical(saved$sha256,sha256_file(final)))
   return(c(receipt,final))
 }
 dir.create(root,recursive=TRUE,showWarnings=FALSE)
 started <- Sys.time();io <- proc_io_snapshot()
 centers <- config$centers
 records <- lapply(centers,function(c) {
   stopifnot(setequal(names(c),c('center_x','center_y','split')))
   stopifnot(c$split %in% c('training','validation','evaluation'),is.finite(c$center_x),is.finite(c$center_y))
   id <- short_hash_id('pilot_scene_',list(center=c(c$center_x,c$center_y),width=config$width_m,dataset=config$dataset_id))
   list(scene_id=id,scene_footprint_id=paste0(id,'_footprint'),split=c$split,xmin=c$center_x-config$width_m/2,
        xmax=c$center_x+config$width_m/2,ymin=c$center_y-config$width_m/2,ymax=c$center_y+config$width_m/2)
 })
 spec <- list(scenes=records,branch_id=key,scope_id=config$dataset_id,scene_index_id=key,
              membership_dataset_id=key,observation_dataset_id=key,membership_contract=list(version='1.0.0'),sources=list())
 scenes <- membership_scene_sf(spec)
 mc <- load_membership_config(membership_contract_paths())
 oc <- load_observation_config(observation_contract_paths())
 rc <- load_raster_observation_config(raster_observation_contract_paths())
 relc <- load_relation_config(relation_contract_paths())
 for (role in c('building','road','poi')) {
   definition <- mc$scientific$sources[[role]]
   spec$sources[[role]] <- list(path=paths$inputs[[role]],layer=definition$source_layer,
       source_id_column=definition$source_id_column,entity_type=c(building='B',road='R',poi='P')[[role]],
       source_artifact_id=manifest$outputs[[role]]$sha256)
 }
 candidate <- lapply(names(spec$sources),function(role) {
   v <- read_membership_candidates(spec$sources[[role]],scenes)
   validate_membership_candidates(v,role,mc$scientific$geometry_policy);v
 });names(candidate) <- names(spec$sources)
 memberships <- data.table::rbindlist(lapply(names(candidate),function(role)exact_membership_pairs(scenes,candidate[[role]],role,spec)))
 members <- assign_local_entity_ids(memberships,oc)
 observed <- lapply(names(candidate),function(role) {
   rows <- members[entity_type==spec$sources[[role]]$entity_type]
   source <- read_source_entities_by_id(spec$sources[[role]],rows$source_entity_id,observation_source_fields(oc,role))
   build_role_observations(role,rows,source,scenes,spec,oc)
 });names(observed) <- names(candidate)
 sf_observed <- lapply(observed,function(value) {
   geometry <- sf::st_as_sfc(structure(value$observed_geometry,class='WKB'),crs=5186)
   value <- data.table::copy(value);value[,observed_geometry:=NULL];sf::st_sf(value,geometry=geometry)
 })
 lc <- terra::rast(paths$inputs$landcover);dem <- terra::rast(paths$inputs$dem)
 stopifnot(terra::crs(lc,describe=TRUE)$code=='5186',terra::crs(dem,describe=TRUE)$code=='5186')
 context <- build_object_raster_context(sf_observed,lc,dem,key,key,rc)
 landcover <- lapply(records,function(scene)scene_landcover_observation(lc,scene,rc))
 elevation <- lapply(records,function(scene)scene_dem_observation(dem,scene,rc))
 entities <- relation_entity_table(sf_observed)
 node_ids <- unique(c(entities$F_NODE,entities$T_NODE));node_ids <- node_ids[!is.na(node_ids)]
 nodes <- read_relation_node_positions(paths$inputs$road,node_ids)
 relations <- lapply(records,function(scene)build_scene_relations(relation_scene_sf(entities[scene_id==scene$scene_id]),nodes,scene,spec,key,relc)$edges)
 edges <- data.table::rbindlist(relations)
 topology <- p2_topology_rows(sf_observed$road,nodes,list(sources=list(road=list(sha256=manifest$outputs$road$sha256)),branch_id=key),key,list(config=yaml::read_yaml('config/p2_base_spatial.yml')))
 counts <- members[,.N,by=.(scene_id,entity_type)]
 stopifnot(!anyDuplicated(members[,.(scene_id,local_entity_id)]),all(c('B','R','P') %in% members$entity_type),
           nrow(context)==nrow(members),all(vapply(landcover,function(x)identical(dim(x$composition),c(22L,100L,100L)),logical(1))))
 # Persist numeric arrays/grid bounds only, never live terra external pointers.
 for (i in seq_along(landcover)) {landcover[[i]]$target <- NULL;elevation[[i]]$target <- NULL}
 payload <- list(binding=binding,scenes=scenes,scene_records=records,membership=members,observed=observed,
                 object_environment=context,relations=edges,topology=topology,landcover=landcover,dem=elevation,
                 scope='preprocessed-source execution; geographic observations; no prepared/training acceptance')
 stage <- file.path(root,'observations.stage.rds');saveRDS(payload,stage)
 stopifnot(nrow(readRDS(stage)$membership)==nrow(members));stopifnot(file.rename(stage,final))
 qc <- list(status='complete',binding=binding,output=final,sha256=sha256_file(final),scene_count=nrow(scenes),
    counts=as.data.frame(counts),relation_count=nrow(edges),environment_rows=nrow(context),width_m=config$width_m,
    wall_seconds=as.numeric(difftime(Sys.time(),started,units='secs')),io_before=io,io_after=proc_io_snapshot(),peak_rss_kb=proc_max_rss_kb(),
    scope=payload$scope,scientific_scale_validation=if(config$width_m==500)'thesis scale; regression pending' else 'technical compatibility only')
 write_json_file(qc,paste0(receipt,'.stage'));stopifnot(file.rename(paste0(receipt,'.stage'),receipt))
 c(receipt,final)
}

