# Latest dissertation results/01-experimental-setup.typ: fixed split centres.
# Display existing centres only: no new scene creation or sampling.
suppressPackageStartupMessages({library(sf);library(arrow);library(jsonlite)})
out <- 'tmp/ppt_scene_intro'
pin <- fromJSON('config/s11_representation_analysis.lock.json')$parents$scene_index
x <- as.data.frame(read_parquet(pin$path))
stopifnot(nrow(x)==12421, !anyDuplicated(x$scene_id),all(x$epsg==5186),
          all(x$width_m==500),all(x$height_m==500),all(x$seoul_center_flag))
counts <- table(x$split)
stopifnot(counts['training']==2421,counts['validation']==1000,counts['evaluation']==9000)
b <- st_read(file.path(out,'seoul_boundary.geojson'),quiet=TRUE)
p <- st_as_sf(x[,c('scene_id','split','center_x','center_y')],coords=c('center_x','center_y'),crs=5186)
stopifnot(all(lengths(st_intersects(p,b))==1))
write.csv(x[,c('scene_id','split','center_x','center_y')],file.path(out,'scene_centers.csv'),row.names=FALSE)
write_json(list(source=pin$path,source_sha256_expected=pin$sha256,counts=as.list(counts),
                crs='EPSG:5186',all_centers_in_seoul=TRUE,unique_ids=TRUE),
           file.path(out,'centers_validation.json'),auto_unbox=TRUE,pretty=TRUE)
cat('PASS: training 2421, validation 1000, evaluation 9000; all centres in Seoul\n')
