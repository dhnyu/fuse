root <- Sys.getenv("ED")
study <- Sys.getenv("STUDY")
folder <- paste0("reports/",study,"_files")
rd <- function(x) read.csv(file.path(root,paste0(x,".csv")),stringsAsFactors=FALSE)
options(knitr.kable.NA="—",scipen=10)
tab <- function(x,labels,d=4){
  names(x) <- strsplit(labels," ")[[1]]
  paste(knitr::kable(x,format="pipe",row.names=FALSE,digits=d),collapse="\n")
}
m <- c("E3","E3-Fixed-L6","E3-Fixed-L5",paste0("E7-",c(128,96,64,32)))
all <- c("Raw","E0","E1","E2-15","E2-60","E4","E5",m)
getm <- function(x,k,keys,order=m) x[x$kind==k,][match(order,x$model[x$kind==k]),keys,drop=FALSE]
t <- list()
cost <- rd("cost")
x <- rd("audit")
t$cost <- tab(data.frame(model=m,getm(cost,"B",c("enc","dec","enc_mac")),R=getm(cost,"R","enc_mac"),P=getm(cost,"P","enc_mac"),speed=getm(cost,"B","per_sec")/1e6,mb=getm(cost,"B","peak_MB"),x[match(m,x$model),c("seconds","peak")]),"모델 Enc Dec B_MAC R_MAC P_MAC B_백만/s B_MB 시간_s 학습_GB",2)
sel <- rd("selection")
write.csv(sel,file.path(folder,"selection.csv"),row.names=FALSE)
t$sel <- tab(sel[,c("model","epoch","Bfourier","BA9_f1","Rfourier","RROAD_RANK_f1","Ppath5_acc","B_shape","R_shape","P_prefix")],"실행 Best 건물_F 용도_F1 도로_F 등급_F1 경로5_Acc 건물_오차 도로_m POI_깊이")
probe <- rd("probe")
a <- subset(probe,group=="all" & stage=="fused" & state %in% c("best","reference"))
main <- data.frame(model=all,getm(a,"B",c("fourier","angle","A9_f1","A11_f1"),all),getm(a,"R",c("fourier","angle","ROAD_RANK_f1"),all),getm(a,"P",c("path5_acc","path5_f1"),all))
write.csv(main,file.path(folder,"evaluation.csv"),row.names=FALSE)
t$main <- tab(main,"모델 건물_F 축° 용도_F1 구조_F1 도로_F 방향° 등급_F1 경로5_Acc 경로5_F1")
d <- subset(probe,group=="all" & stage=="fused" & state %in% c("best","final") & model %in% m)
t$delta <- tab(do.call(rbind,lapply(c("best","final"),function(s){
  z <- d[d$state==s,]
  data.frame(model=m,s,getm(z,"B",c("delta_fourier","delta_A9_f1")),getm(z,"R",c("delta_fourier","delta_ROAD_RANK_f1")),getm(z,"P",c("delta_path5_acc","delta_path5_f1")))
})),"모델 상태 Δ건물_F Δ용도 Δ도로_F Δ등급 Δ경로5_Acc Δ경로5_F1")
t$stage <- tab(do.call(rbind,lapply(c("geometry","fused"),function(s){
 u <- subset(probe,group=="all" & state=="best" & stage==s)
 w <- subset(probe,group=="all" & state=="best" & stage==if(s=="geometry") "semantic" else "fused")
 data.frame(model=m,stage=if(s=="geometry")"개별" else "통합",getm(u,"B",c("fourier","compact_r2")),getm(w,"B","A9_f1"),getm(u,"R",c("fourier","bend_r2")),getm(w,"R","ROAD_RANK_f1"),getm(w,"P","path5_acc"))
})),"모델 단계 건물_F 원형도_R² 용도_F1 도로_F 굴곡_R² 등급_F1 경로5_Acc")
stat <- function(x) sprintf("%.4f ± %.4f",mean(x,na.rm=TRUE),sd(x,na.rm=TRUE))
t$seeds <- tab(do.call(rbind,lapply(m[4:7],function(v) {
  z <- a[sub("_.*","",a$model)==v,]
  data.frame(model=v,t(sapply(z[c("A9_f1","ROAD_RANK_f1","path5_acc","delta_A9_f1","delta_path5_acc")],stat)))
})),"모델 용도_F1 등급_F1 경로5_Acc Δ용도 Δ경로5")
t$groups <- tab(subset(probe,stage=="fused"&state=="best"&model=="E7-128"&group!="validation",select=c(kind,group,n,fourier,angle,A9_f1,ROAD_RANK_f1,path5_acc,path5_rare_n,path5_rare_f1)),"유형 표본 n F 방향° 용도_F1 등급_F1 경로5_Acc 희소_n 희소_F1")
r <- subset(rd("search"),state %in% c("reference","best") & stage=="fused" & K==5 & split=="evaluation")
t$retrieval <- tab(data.frame(model=all,getm(r,"B",c("shape","axis","A9","rho_fourier"),all),getm(r,"R",c("shape","axis","ROAD_RANK","rho_fourier"),all),getm(subset(r,policy=="include"),"P","path5",all),getm(subset(r,policy=="exclude5"),"P","prefix",all)),"모델 건물오차 축° 용도 ρB 도로_m 방향° 등급 ρR 경로5 제외깊이")
g <- subset(rd("rank"),kind=="mixed"&state=="best")
t$rank <- tab(g[match(m,g$model),c("model","dim","rank","ratio","cos","p05","p50","p95","unique")],"모델 차원 rank 비율 cos p05 p50 p95 고유")
w <- subset(rd("window"),state=="best" & model %in% c("E3-Fixed-L5","E7-128") & group!="window_only")
t$window <- tab(w,"모델 상태 유형 조건 n 동일입력 동일출력 cos L2")
z <- subset(rd("native"),state=="best" & split=="evaluation")
t$native <- tab(data.frame(model=m,getm(z,"B",c("mag","phase","fourier")),getm(z,"R",c("mag","phase","fourier")),getm(z,"P",c("path5","deep5","path6"))),"모델 건물_RMSE 위상° 건물_F 도로_RMSE 위상° 도로_F 유효5 L6의_유효5 유효6",7)
t$classes <- tab(subset(rd("classes"),split=="evaluation"&state=="best"&model %in% c("E3-Fixed-L6","E7-128"),select=c(model,key,n,acc,f1,rare_n,rare_f1,common_f1,unknown_n)),"모델 대상 n Acc F1 희소_n 희소_F1 빈번_F1 미관측_n",6)
t$complex <- tab(subset(rd("strata"),variable=="points"&lower %in% c(0,24)&state=="best"&model %in% m,select=c(model,kind,lower,n,phase,fourier)),"모델 유형 꼭짓점_하한 n 위상° F")
x <- readLines("python/supplementary/entity_dims/report.md")
for(key in names(t))x[x==paste0("@",key)] <- t[[key]]
stopifnot(!any(startsWith(x,"@")))
writeLines(gsub("STUDY",study,x,fixed=TRUE),paste0("reports/",study,".md"))
