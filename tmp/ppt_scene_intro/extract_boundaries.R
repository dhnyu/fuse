# Presentation-only spatial extraction. Dissertation methodology/01-scene-construction.typ,
# def-spatial-scene: square W, centre c, side L_W=500 m; no new sampling.
suppressPackageStartupMessages({library(sf); library(jsonlite)})
out <- 'tmp/ppt_scene_intro'
id <- 'scn_068144ef07b5a87228d748ab'
base <- '/mnt/hdd002/dhnyu/fusedata'
viewer <- file.path(base, 'retrieval_data/reduced/s10_all_model_viewers/viewer_models_ca8e9bba52741dd6a0ff563b')
scene <- fromJSON(file.path(viewer, 'summaries', paste0(id, '.json')))
stopifnot(scene$scene_id == id)
center <- scene$center
b <- st_read(file.path(base, 'koreaadmin/bnd_sido_00_2025_2Q.shp'), quiet=TRUE)
seoul <- st_transform(b[b$SIDO_CD == '11',], 5186)
stopifnot(nrow(seoul)==1, all(st_is_valid(seoul)))
districts <- st_read(file.path(base, 'koreaadmin/bnd_sigungu_00_2025_2Q.shp'), quiet=TRUE)
districts <- st_transform(districts[substr(districts$SIGUNGU_CD,1,2)=='11',],5186)
stopifnot(nrow(districts)==25)
window <- st_as_sfc(st_bbox(c(xmin=center[1]-250,ymin=center[2]-250,
                             xmax=center[1]+250,ymax=center[2]+250),crs=st_crs(5186)))
point <- st_sfc(st_point(center),crs=5186)
stopifnot(lengths(st_within(point,seoul))==1,
          abs(as.numeric(st_area(window))-250000)<1e-5)
for (name in c('seoul_boundary','seoul_districts','scene_window')) {
  x <- switch(name,seoul_boundary=seoul,seoul_districts=districts,
              scene_window=st_sf(scene_id=id,geometry=window))
  dest <- file.path(out,paste0(name,'.geojson'))
  if (file.exists(dest)) stop('Refusing to overwrite: ',dest)
  st_write(x,dest,quiet=TRUE)
}
write_json(list(scene_id=id,crs='EPSG:5186',center=unname(center),
  extent=as.list(st_bbox(window)),area_m2=as.numeric(st_area(window)),
  width_m=500,height_m=500,center_within_seoul=TRUE,district_count=nrow(districts),
  location=scene$location),file.path(out,'spatial_validation.json'),auto_unbox=TRUE,pretty=TRUE,digits=16)
cat('PASS: Seoul boundary, 25 districts, requested scene, 500 x 500 m window\n')
