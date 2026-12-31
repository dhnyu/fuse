# Only Inspector examples use spatial coordinates.
suppressPackageStartupMessages(library(sf))
root <- Sys.getenv("PH")
x <- read.csv(file.path(root, "examples.csv"),na.strings="",colClasses=c(NF_ID="character"))
p <- st_as_sf(x,coords=c("x","y"),crs=5179)
ll <- st_coordinates(st_transform(p,4326))
stopifnot(all(is.finite(ll)),all(ll[,1]>120),all(ll[,1]<135))
x$lon <- ll[,1]
x$lat <- ll[,2]
write.csv(x,file.path(root,"map.csv"),row.names=FALSE,na="")
