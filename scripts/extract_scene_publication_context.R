#!/usr/bin/env Rscript
# Thesis §3 scene construction: visualization-only bounded observations.
# One worker, one thread. Never writes canonical sources.
suppressPackageStartupMessages({library(sf); library(terra); library(arrow); library(jsonlite)})
args <- commandArgs(TRUE); out <- args[1]; b <- as.numeric(args[2:5])
stopifnot(dir.exists(out), length(b)==4, b[3]-b[1]==2000, b[4]-b[2]==2000)
box <- st_as_sfc(st_bbox(c(xmin=b[1],ymin=b[2],xmax=b[3],ymax=b[4]),crs=st_crs(5186)))
root <- '/mnt/hdd002/dhnyu/fusedata/main_data'
meta <- list()
for (n in c('B','R','P')) {
  layer <- c(B='buildings',R='links',P='points')[[n]]
  id <- c(B='building_feature_id',R='LINK_ID',P='NF_ID')[[n]]
  path <- file.path(root,paste0('korea_',n,'.gpkg'))
  cr <- st_crs(st_read(path,query=paste0('SELECT * FROM ',layer,' LIMIT 1'),quiet=TRUE))
  filter <- st_as_text(st_transform(box,cr))
  x <- st_read(path,layer=layer,wkt_filter=filter,quiet=TRUE)
  x <- st_transform(x,5186)
  x <- x[lengths(st_intersects(x,box))>0,]
  stopifnot(!anyDuplicated(x[[id]]), all(st_is_valid(x)))
  # Keep whole source geometry; map viewport clips it without changing vertices.
  d <- data.frame(source_entity_id=as.character(x[[id]]),wkb=I(st_as_binary(st_geometry(x))))
  write_parquet(d,file.path(out,paste0(n,'.parquet')))
  meta[[n]] <- list(path=path,layer=layer,id=id,source_crs=cr$wkt,count=nrow(x))
}
for (n in c('lc','dem')) {
  path <- file.path(root,paste0('korea_',n,'.tif')); r <- rast(path)
  e <- ext(vect(st_transform(box,st_crs(crs(r)))))
  r <- crop(r,e,snap='out')
  stopifnot(ncell(r)>0)
  # terra values are north-to-south row-major; source origin and resolution intact.
  write_json(list(path=path,crs=crs(r),extent=as.vector(ext(r)),resolution=res(r),
                  nrow=nrow(r),ncol=ncol(r),values=as.vector(values(r)),
                  value_range=range(values(r),na.rm=TRUE)),
             file.path(out,paste0(n,'.json')),digits=NA,auto_unbox=TRUE,na='null')
  meta[[n]] <- list(path=path,source_crs=crs(r),extent=as.vector(ext(r)),resolution=res(r))
}
write_json(meta,file.path(out,'context_sources.json'),auto_unbox=TRUE,digits=NA,pretty=TRUE)
