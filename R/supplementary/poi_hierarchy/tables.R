# Keep official strings and leading zeroes, and publish aggregate tables only.
root <- Sys.getenv("PH")
title <- Sys.getenv("TITLE")
dest <- file.path("reports",paste0(title,"_files"))
dir.create(dest,showWarnings=FALSE)
read <- function(n,...) read.csv(file.path(root,paste0(n,".csv")),fileEncoding="UTF-8-BOM",check.names=FALSE,...)
write <- function(x,n) data.table::fwrite(x,file.path(dest,paste0(n,".csv")),bom=TRUE)
official <- read("classification",colClasses="character",na.strings=character())
names(official)[1:12] <- as.vector(rbind(paste0("L",1:6,"_명칭"),paste0("L",1:6,"_코드")))
names(official)[13:20] <- c("종별코드","상세종별코드","종별상세결합","실제입력코드","유효깊이","기존깊이","전국원천","경로ID")
for(j in 1:6) names(official)[20+j] <- paste0("L",j,"_상태")
names(official)[27:35] <- as.vector(outer(c("학습","검증","평가"),c("관측","원천","장면"),paste0) |> t())
stopifnot(ncol(official)==35,nrow(official)==2329)
write(official,"classification")
f <- read("frequency")
nodes <- read("nodes")
write(nodes,"nodes")
write(f,"frequency")
d <- read("depth")
write(d,"depth")
write(read("audit"),"audit")
write(read("cost"),"cost")
# Portable HTML with a complete tree and a filterable row table.
js <- function(x) jsonlite::toJSON(x,dataframe="rows",auto_unbox=TRUE,na="null")
template <- readLines("python/supplementary/poi_hierarchy/catalog.html")
template[trimws(template)=="<!--DATA-->"] <- paste0("<script>const tree=",js(nodes),",original=",js(official),"</script>")
writeLines(template,file.path(dest,"classification.html"))
tables <- list()
make <- function(x,heads,digits=5){
  names(x) <- heads
  options(scipen=10)
  paste(knitr::kable(x,format="pipe",digits=digits,row.names=FALSE),collapse="\n")
}
a <- read("audit")
tables$audit <- make(a[,1:8],c("분할","단위","수","입력코드","기존","상태만 수정","수정 경로","깊이 유실"))
tables$loss <- make(a[,c("split","unit","first4","first5","valid4","old4","valid5","old5","valid6","old6")],
 c("분할","단위","최초 L4","최초 L5","원천 L4","기존 L4","원천 L5","기존 L5","원천 L6","기존 L6"))
tables$support <- make(d[,c("cap","split","unit","total","labels","classes","rare","rare_ratio","rare_mass","entropy","delta")],
 c("상한","분할","단위","수","명칭","경로","희소","경로비","객체비","H","ΔH"))
tables$unknown <- make(subset(d,split!="training")[,c("cap","split","unit","classes","unseen","oov_ratio","oov_n","oov_mass")],
 c("상한","분할","단위","경로","미관측 경로","경로비","미관측 건","객체비"),8)
tables$depth <- make(d[,c("cap","split","unit",paste0("d",1:6))],c("상한","분할","단위",paste0("L",1:6)))
tables$cost <- make(read("cost"),c("상한","방식","해당 층 어휘","출력 수","조회 폭","조회 모수","인코더","디코더","인코더 MAC","디코더 MAC"))
idx <- c(46,1493,1228,1363,1394,1187,1186,339,2095,28)+1
sample <- official[idx,seq(1,11,2)]
for(j in 1:6)sample[[j]] <- paste0(sample[[j]]," (",official[idx,2*j],")")
tables$examples <- make(cbind(official[idx,16,drop=FALSE],sample,official[idx,c(18,19,28)]),c("입력코드",paste0("L",1:6),"기존 깊이","전국","학습"))
lines <- readLines("python/supplementary/poi_hierarchy/report.md")
for(key in names(tables))lines[lines==paste0("@",key)] <- tables[[key]]
stopifnot(!any(grepl("^@",lines)))
writeLines(gsub("TITLE_NAME",title,lines,fixed=TRUE),file.path("reports",paste0(title,".md")))
