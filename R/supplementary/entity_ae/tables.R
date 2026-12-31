# Assemble the Korean report with the measured results in the external run.
root <- Sys.getenv("AE")
name <- Sys.getenv("REPORT")
stopifnot(nzchar(root),nzchar(name))
read <- function(file) read.csv(file.path(root,paste0(file,".csv")))
models <- c("E3","E4","E5")
tbl <- function(x,labels,d=4) {
  names(x) <- labels
  for(i in seq_along(x)) if(is.numeric(x[[i]])) x[[i]] <- round(x[[i]],d)
  options(knitr.kable.NA="—",scipen=10)
  paste(knitr::kable(x,format="pipe",row.names=FALSE),collapse="\n")
}
t <- list()
i <- read("inventory")
t$inventory <- tbl(i[,1:7],c("분할","유형","관측","고유","중복률","미관측 건","미관측 ID"))
t$missing <- tbl(i[,c("split","kind","A9","A11","missing1","CLASS_L3","CLASS_L4","CLASS_L5","CLASS_L6")],c("분할","유형","용도","구조","연면적","L3","L4","L5","L6"))
t$cost <- tbl(read("cost"),c("모델","유형","Encoder","기하","기하 MAC","전체 MAC","Decoder","복원 MAC"))
t$history <- tbl(do.call(rbind,lapply(models,function(v){
  a <- read(paste0(v,"/history"))
  b <- a[which.min(a$val_loss),]
  data.frame(v,b$epoch,a$val_loss[1],b$loss,b$val_loss,b$rank,sum(a$seconds),max(a$GB))
})),c("모형","선택","초기 검증","학습","검증","유효 순위","초","GB"),6)
t$grad <- tbl(do.call(rbind,lapply(models,function(v){
  a <- read(paste0(v,"/history"))[-1,]
  x <- unlist(a[,5:10])
  data.frame(v,t(colMeans(a[,1:4])),mean(x<0),min(x),max(x))
})),c("모형","위치","기하","의미","환경","음수 비율","최소 cos","최대 cos"),5)
native <- do.call(rbind,lapply(models,function(v)read(paste0(v,"/native"))))
ev <- subset(native,split=="evaluation" & group=="all" & epoch>0)
t$native <- tbl(ev[,c("model","kind","x","y","dist","median","p90","p95","mag","phase","fourier")],
                c("모델","유형","X","Y","거리","중앙","P90","P95","진폭","위상°","FT"),6)
t$transfer <- tbl(do.call(rbind,lapply(models,function(v){
  a <- subset(native,model==v)
  data.frame(v,kind=c("B","R","P"),init=subset(a,epoch==0 & split=="evaluation" & group=="all")$dist,
             matrix(subset(a,epoch>0 & group=="all")$dist,nrow=3),
             matrix(subset(a,epoch>0 & group=="new")$dist,nrow=3),subset(a,epoch>0 & group=="separate")$dist)
})),c("모델","유형","평가 Init","학습","검증","평가","검증 새 ID","평가 새 ID","비중첩"))
t$env <- tbl(ev[,c("model","kind","lc","object_dem_mean_m_mae","object_dem_mean_m_r2","object_dem_sd_m_mae","object_dem_sd_m_r2","support")],
            c("모델","유형","LC TV","평균 MAE","평균 R²","SD MAE","SD R²","지지율 오차"))
t$numeric <- tbl(ev[ev$kind!="P",c("model","kind","building_observed_area_m2_mae","building_observed_area_m2_r2","building_observed_gross_floor_area_m2_mae","building_observed_gross_floor_area_m2_r2","road_lanes_mae","road_lanes_r2")],c("모델","유형","면적 MAE","면적 R²","연면적 MAE","연면적 R²","차로 MAE","차로 R²"))
t$cat <- tbl(do.call(rbind,lapply(c("A9","A11","ROAD_RANK","ROAD_TYPE",paste0("CLASS_L",1:6)),function(key){
  x <- ev[!is.na(ev[[paste0(key,"_n")]]),paste0(key,c("_n","_acc","_f1"))]
  data.frame(key,n=x[1,1],matrix(as.vector(t(x[,2:3])),nrow=1))
})),c("속성","유효 수","E3 정확도","E3 F1","E4 정확도","E4 F1","E5 정확도","E5 F1"),6)
st <- read("E3/strata")
t$strata <- tbl(st[st$epoch>0,c("kind","by","lower","n","phase","fourier","mag")],c("유형","구간","하한","관측","위상°","FT","진폭"),6)
for(k in c("B","R","P")){
  p <- read(paste0("probe_",k))
  r <- read(paste0("retrieval_",k))
  key <- switch(k,B="A9",R="ROAD_RANK",P="CLASS_L3")
  cols <- c("dist",if(k!="P")c("fourier","angle","size_r2"),paste0(key,c("_acc","_f1")),"lc","object_dem_mean_m_mae")
  heads <- c("거리",if(k!="P")c("FT","축°","규모 R²"),"정확도","F1","LC TV","DEM")
  t[[paste0("probe",k)]] <- tbl(p[p$group=="all" & p$stage %in% c("fused","context"),c("model","stage",cols)],c("모델","단계",heads))
  t[[paste0("new",k)]] <- tbl(p[p$group=="new" & p$stage=="fused",c("model",cols)],c("모델",heads))
  before <- subset(p,group=="all" & !stage %in% c("fused","context"))
  t[[paste0("before",k)]] <- tbl(aggregate(before[cols],list(before$model),function(x) sum(x,na.rm=TRUE)),c("모델",heads))
  if(k=="B")t$shape <- tbl(p[p$group=="all" & p$stage=="fused",c("model","perimeter_r2","aspect_r2","compact_r2","building_observed_area_m2_r2","building_observed_gross_floor_area_m2_r2")],c("모델","둘레 R²","축비 R²","원형도 R²","의미 면적 R²","연면적 R²"))
  val <- c("position",if(k!="P")c("geometry","angle","size"),"semantic","environment","dem")
  h <- c("위치 m",if(k!="P")c("형태","축°","규모","ρ형태"),"주범주","LC TV","DEM m","ρ위치","ρ범주","ρLC")
  for(g in c("all","new")){
    x <- subset(r,group==g)
    rows <- lapply(unique(x$model),function(v){
      a <- subset(x,model==v)
      getv <- function(s,key) a[a$stage %in% c(s,"random"),key]
      data.frame(v,pos=getv("position","position"),
                 if(k!="P") data.frame(getv("geometry","geometry"),getv("geometry","angle"),getv("geometry","size"),getv("geometry","rho_geometry")) else data.frame(row.names=1),
                 sem=1-getv("semantic","semantic"),lc=getv("environment","environment"),dem=getv("environment","dem"),
                 position=getv("position","rho_position"),semantic=getv("semantic","rho_semantic"),environment=getv("environment","rho_environment"))
    })
    t[[paste0("search",k,g)]] <- tbl(do.call(rbind,rows),c("모델",h))
    if(g=="all") t[[paste0("late",k)]] <- tbl(x[x$stage %in% c("fused","context"),c("model","stage",val)],c("모델","단계","위치",if(k!="P")c("형태","축°","규모"),"범주 불일치","LC TV","DEM"))
  }
}
lines <- readLines("python/supplementary/entity_ae/report.md")
for(key in names(t))lines[lines==paste0("@",key)] <- t[[key]]
lines <- gsub("REPORT_NAME",name,lines,fixed=TRUE)
stopifnot(!any(grepl("^@",lines)))
writeLines(lines,paste0("reports/",name,".md"))
