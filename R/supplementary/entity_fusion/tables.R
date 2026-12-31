root <- Sys.getenv("CF")
paper <- Sys.getenv("PAPER")
folder <- paste0("reports/",paper,"_files")
read <- function(key) read.csv(file.path(root,paste0(key,".csv")),stringsAsFactors=FALSE)
options(knitr.kable.NA="—",scipen=10)
tab <- function(x,labels,d=4){
  names(x) <- strsplit(labels," ")[[1]]
  paste(knitr::kable(x,format="pipe",row.names=FALSE,digits=d),collapse="\n")
}
v <- read("validation")
a <- read("evaluation")
m <- read("means-evaluation")
b <- read("means-validation")
t <- list()
t$best <- tab(read("checkpoints"),"실행 기하 의미 동시 검증_기하 검증_의미 초 GB",7)
primary <- 152973715
variants <- c("E7-128/fused","E7-96/fused","E7-64/fused","E7-32/fused","E7-96/GS","E7-96/normalized","E8-96/GST","E8-96/GS","E8-96/normalized","E8-64/GS","E8-64/normalized","E8-48/GS","E8-48/normalized")
get <- function(x,k,field,order=variants){
  z <- x[x$kind==k,]
  z[[field]][match(order,paste(z$family,z$stage,sep="/"))]
}
pm <- function(x,k,key,order=variants,d=3){
  val <- get(x,k,paste0(key,"_mean"),order)
  sd <- get(x,k,paste0(key,"_std"),order)
  ifelse(is.finite(val),sprintf(paste0("%.",d,"f ± %.",d,"f"),val,sd),"—")
}
display <- function(x) sub("E8-96/GST","E8-112/GST",x,fixed=TRUE)
score <- function(x){
  q <- subset(x,state=="best")
  tab(data.frame(display(variants),pm(q,"B","fourier"),pm(q,"B","score"),pm(q,"R","fourier"),pm(q,"R","score"),pm(q,"P","score"),pm(q,"P","path5_f1")),"모델 건물_F 용도 도로_F 등급 경로_정확도 경로_F1")
}
t$validation <- score(b)
t$means <- score(m)
base <- subset(a,seed==primary & state=="best")
t$base <- tab(data.frame(display(variants),get(base,"B","fourier"),get(base,"B","score"),get(base,"B","score_mlp"),get(base,"R","fourier"),get(base,"R","score"),get(base,"P","score"),get(base,"P","score_mlp")),"모델 건물_F 용도 MLP_용도 도로_F 등급 경로 MLP_경로")
t$init <- tab(do.call(rbind,lapply(c("init","best","final"),function(st){
  y <- subset(m,state==st)
  data.frame(display(variants),st,get(y,"B","score_mean"),get(y,"B","delta_score_mean"),get(y,"B","delta_fourier_mean"),get(y,"R","delta_score_mean"),get(y,"P","delta_score_mean"),get(y,"P","delta_score_mlp_mean"),get(y,"B","delta_shape_mean"),get(y,"R","delta_shape_mean"))
})),"표현 상태 용도 Δ용도 Δ건물_F Δ등급 Δ경로 ΔMLP_경로 Δ건물오차 Δ도로오차")
x <- subset(m,state=="best")
order <- unlist(lapply(c("E7-128","E7-96","E7-64","E7-32"),function(v) paste(v,c("semantic","GS","GST","normalized","pre","fused"),sep="/")))
d <- subset(read("stats-linear"),group=="all"&state=="best")
t$detail <- tab(data.frame(display(variants),get(d,"B","size_r2_mean"),get(d,"B","perimeter_r2_mean"),get(d,"B","aspect_r2_mean"),get(d,"B","compact_r2_mean"),get(d,"B","angle_mean"),get(d,"B","A11_f1_mean"),get(d,"B","building_observed_gross_floor_area_m2_r2_mean"),get(d,"R","size_r2_mean"),get(d,"R","angle_mean"),get(d,"R","straight_r2_mean"),get(d,"R","bend_r2_mean"),get(d,"R","ROAD_TYPE_f1_mean"),get(d,"R","road_lanes_r2_mean")),"표현 면적 둘레 축비 원형도 축° 구조 연면적 길이 방향° 직선성 굴곡 유형 차로")
t$poi <- tab(data.frame(display(variants),get(d,"P","L1_f1_mean"),get(d,"P","L2_f1_mean"),get(d,"P","L3_f1_mean"),get(d,"P","L4_f1_mean"),get(d,"P","L5_f1_mean"),get(d,"P","path5_common_f1_mean"),get(d,"P","path5_rare_f1_mean")),"표현 L1 L2 L3 L4 L5 빈번경로 희소경로")
t$proj <- tab(data.frame(order,get(x,"B","score_mean",order),get(x,"B","score_mlp_mean",order),get(x,"R","score_mean",order),get(x,"R","score_mlp_mean",order),get(x,"P","score_mean",order),get(x,"P","score_mlp_mean",order),get(x,"B","overlap_GS_mean",order)),"표현 용도 MLP_용도 등급 MLP_등급 경로 MLP_경로 건물_GS중복")
t$mlp <- tab(data.frame(display(variants),get(x,"B","fourier_mlp_mean"),get(x,"B","scaled_mean"),get(x,"R","fourier_mlp_mean"),get(x,"R","scaled_mean"),pm(x,"B","score_mlp"),pm(x,"R","score_mlp"),pm(x,"P","score_mlp")),"모델 B원단위 B조정 R원단위 R조정 용도 등급 경로")
t$retrieval <- tab(data.frame(display(variants),pm(x,"B","shape"),get(x,"B","axis_mean"),get(x,"B","agreement_mean"),get(x,"B","rho_fourier_mean"),pm(x,"R","shape"),get(x,"R","axis_mean"),get(x,"R","agreement_mean"),get(x,"R","rho_fourier_mean"),pm(x,"P","agreement")),"모델 건물오차 축° 용도 ρB 도로_m 축° 등급 ρR 제외깊이")
types <- subset(read("stats-mixed"),state=="best"&K==5&split=="evaluation")
ord <- c("E7-96/GS","E7-96/GST","E7-96/fused","E8-96/GS","E8-96/GST","E8-96/normalized","E8-96/normalizedT")
t$type <- tab(data.frame(display(ord),get(types,"B","purity_mean",ord),get(types,"R","purity_mean",ord),get(types,"P","purity_mean",ord),get(x,"B","shape_mean",ord),get(x,"B","agreement_mean",ord),get(x,"R","shape_mean",ord),get(x,"P","agreement_mean",ord)),"모델 B_순도 R_순도 P_순도 건물오차 용도 도로_m 제외깊이",6)
spec <- read("all-spectrum")
t$spec <- tab(subset(spec,state=="best" & seed==primary,select=c(model,rank,sigma_min,sigma_max,condition)),"모델 계수 최소σ 최대σ 조건수")
h <- subset(read("stats-influence"),state=="best")
orders <- c("E7-96/geometry","E7-96/semantic","E7-96/GS","E7-96/pre","E7-96/fused","E8-96/geometry","E8-96/semantic","E8-96/GS","E8-96/normalized","E8-64/GS","E8-48/GS")
t$norm <- tab(data.frame(orders,get(h,"B","norm_mean",orders),get(h,"R","norm_mean",orders),get(h,"B","corr_geometry_mean",orders),get(h,"B","corr_semantic_mean",orders),get(h,"R","corr_geometry_mean",orders),get(h,"R","corr_semantic_mean",orders),get(h,"mixed","rank_mean",orders),get(h,"mixed","ratio_mean",orders)),"단계 B_norm R_norm B_기하 B_의미 R_기하 R_의미 혼합_rank rank/d")
t$blocks <- tab(subset(h,stage=="fused"&kind %in% c("B","R"),select=c(family,kind,geometry_weight_mean,semantic_weight_mean,type_weight_mean,geometry_share_mean,geometry_proj_var_mean,semantic_proj_var_mean,proj_corr_mean)),"모델 유형 기하_W 의미_W 타입_W 기하비율 기하분산 의미분산 상관")
cst <- subset(read("all-cost"),seed==primary & stage %in% c("fused","GS","GST","normalized"))
t$cost <- tab(subset(cst,kind=="B",select=c(family,stage,bytes,encoder,fixed_type,decoder,encoder_mac,decoder_mac,per_sec,MB,training,train_GB)),"모델 단계 byte Enc 고정 Dec EncMAC DecMAC 초당개체 MB 초 GB",2)
u <- subset(read("stats-native"),state=="best" & split=="evaluation")
z <- subset(read("stats-classes"),state=="best" & split=="evaluation")
order <- unique(u$family)
grab <- function(x,k,f) x[x$kind==k,][match(order,x$family[x$kind==k]),f]
t$native <- tab(data.frame(order,grab(u,"B","mag_mean"),grab(u,"B","phase_mean"),grab(u,"B","fourier_mean"),grab(subset(z,key=="A9"),"B","f1_mean"),grab(u,"R","mag_mean"),grab(u,"R","phase_mean"),grab(u,"R","fourier_mean"),grab(subset(z,key=="ROAD_RANK"),"R","f1_mean"),grab(u,"P","path5_mean")),"모델 B_RMSE 위상° B_F 용도 R_RMSE 위상° R_F 등급 경로5",6)
t$complex <- tab(subset(read("stats-strata"),state=="best"&variable=="points"&lower==24,select=c(family,kind,n_mean,phase_mean,fourier_mean,fourier_std)),"모델 유형 n 위상° F 표준편차")
t$window <- tab(subset(read("stats-window"),state=="best"&kind %in% c("B","R")&group=="cut"&stage %in% c("GS","fused","normalized")&family %in% c("E7-96","E8-96","E8-64","E8-48"),select=c(family,stage,kind,cos_mean,cos_std,distance_mean)),"모델 단계 유형 cos 표준편차 L2")
t$cases <- tab(read("cases"),"유형 질의 이웃 단계 순위 오차 방향° 질의범주 이웃범주")
for (key in c("validation","evaluation")){
  y <- read(paste0("means-",key))
  write.csv(y[y$state=="best",],file.path(folder,paste0(key,".csv")),row.names=FALSE)
}
lines <- readLines("python/supplementary/entity_fusion/report.md")
for(key in names(t))lines[lines==paste0("@",key)] <- t[[key]]
stopifnot(!any(startsWith(lines,"@")))
writeLines(gsub("PAPER",paper,lines,fixed=TRUE),paste0("reports/",paper,".md"))
