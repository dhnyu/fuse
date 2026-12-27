setwd(Sys.getenv("REPORT"))
x <- read.csv("epochs.csv")
r <- read.csv("retrieval.csv")
p <- read.csv("paired.csv")
s <- read.csv("spearman.csv")
cp <- read.csv("checkpoints.csv")
t <- read.csv("posthoc.csv")
emit <- function(a,names,filename) {
  v <- lapply(a,function(z) if(is.double(z)) sprintf("%.4f",z) else z)
  row <- function(z) paste0("| ",paste(z,collapse=" | ")," |")
  writeLines(c(row(names),row(rep("---",length(names))),apply(as.data.frame(v),1,row)),paste0(filename,".md"))
}
a <- r[r$epoch<0 & r$mode=="nonlocal" & r$K==5,]
cp$id <- paste0(cp$model," E",cp$epoch," ",cp$selection)
a$id <- ifelse(a$model=="FM","Historical FM",a$model)
metrics <- c("G","J","agreement","macroIoU","elevation","correlation")
titles <- c("G","J","LC","mIoU","고도차 m ↓","지형 r")
cols <- c("id",metrics)
emit(rbind(cp[,cols],a[,cols]),c("모델",titles),"scores")
emit(cp[,c("id","ce","hit1","mrr","margin","overlap5","turnover","effective_rank","CKA")],
     c("모델","CE","Hit@1","MRR","마진","초기 이웃","교체율","유효 순위","CKA"),"diagnostics")
emit(cp[,c("id","B5","Rbuf","axis","R50","KDE","Global","Conditional","J100")],
     c("모델","건물","도로","방향","R50","KDE","구성","조건부","J100"),"details")
b <- subset(p, (baseline=="FM0-0" & model %in% c("FM0-3","FM0-9","FM0-60","FM0-71","FM0-200","FM1-80","FM1-119")) | model=="FM1 E0–119")
z <- data.frame(id=unique(b$model))
for (key in metrics){
  f <- b[b$metric==key,]
  z[[key]] <- sprintf("%+.4f [%+.4f, %+.4f]",f$difference,f$lo,f$hi)
}
emit(z,c("대비",titles),"intervals")
for (k in c("spearman","peaks")){
  z <- data.frame(metric=titles)
  for(m in c("FM0","FM1")){
    part <- if(k=="spearman") s else t
    part <- subset(part,model==m & first_epoch==1)
    f <- part[match(metrics,part$metric),]
    if(k=="spearman"){
      z[[m]] <- f$rho
      z[[paste(m,"변화")]] <- f$rho_first_difference
    } else z[[m]] <- sprintf("E%d (%.4f)",f$posthoc_epoch,f$value)
  }
  emit(z,colnames(z),k)
}
l <- c(1,3,5,12,13,14,21)
emit(cp[,c("id","composition","LC100","LC50",paste0("IoU",l))],
     c("모델","구성","100m","50m","주거","상업","교통","활엽","침엽","혼효","내륙수"),"cover")
emit(cp[,c("id","elevation","spread","centeredRMSE","correlation","slopeW1","east","north")],
     c("모델","평균 차","표준편차 차","중심 RMSE","상관","경사 W1","동서","남북"),"dem")
cases <- read.csv("cases.csv")
emit(subset(cases,model %in% c('FM0-0','FM0-60'))[,c('case','query','model','G','J','agreement','elevation','correlation')],
     c("사례","질의","모델","G","J","LC","고도차","지형 r"),"examples")
st <- read.csv("strata.csv")
u <- subset(st,group=="BRP" & model %in% c("FM0-0","FM0-9","FM0-60","FM0-71","FM0-200","FM1-80","FM1-119","G0-equal","G5","GS1","GS2"))
emit(u[,c("model","n_G","n_J",metrics)],c("모델","G 질의","J 질의",titles),"complete")
mi <- read.csv("matched_epochs.csv")
emit(subset(mi,epoch %in% c(0,1,3,9,31,60,71,80,100,119))[,c("epoch","common1","common5",metrics)],
     c("epoch","동일 1위","공통 Top-5",titles),"matched")
