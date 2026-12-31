root <- Sys.getenv("ED")
folder <- paste0("reports/",Sys.getenv("STUDY"),"_files")
dir.create(folder,showWarnings=FALSE)
v <- c("E3-Fixed-L6","E3-Fixed-L5",paste0("E7-",c(128,96,64,32)))
colours <- c("#375170","#888FA2","#007F77","#3C78C0","#BF6F00","#AE3354")
histories <- lapply(v,function(m) read.csv(file.path(root,m,"history.csv")))
png(file.path(folder,"learning.png"),width=1750,height=890,res=148)
par(mfrow=c(2,3),mar=c(3,3.6,2,.5),mgp=c(1.8,.55,0),cex=.9,fg="#304958")
for (key in c("loss","val_loss","rank","val_geo","val_sem","grad_geo")) {
  matplot(0:60,sapply(histories,function(a) a[[key]]),type="l",lty=1,lwd=2,col=colours,
          ylab="",xlab="Epoch",log=if(key=="rank") "" else "y",main=key)
  if(key=="loss")legend("topright",v,col=colours,lty=1,bty="n",cex=.76)
}
dev.off()
a <- read.csv(file.path(root,"probe.csv"))
b <- read.csv(file.path(root,"search.csv"))
a <- subset(a,stage=="fused" & group=="all" & state=="best")
b <- subset(b,stage=="fused" & split=="evaluation" & state=="best" & K==5)
png(file.path(folder,"effects.png"),width=1750,height=850,res=148)
par(mfrow=c(2,3),mar=c(3,6,2,.8),mgp=c(1.8,.55,0),cex=.84,fg="#304958")
draw <- function(d,k,key,title,sign=1){
  x <- sign*d[d$kind==k,][match(v,d$model[d$kind==k]),paste0("delta_",key)]
  barplot(rev(x),names.arg=rev(v),horiz=TRUE,las=1,border=NA,main=title,col=rev(ifelse(x>0,"#007F77","#AE3354")),xlim=range(c(0,x))*1.1)
  abline(v=0,col="#2A353F")
}
draw(a,"B","fourier","Building Fourier")
draw(a,"B","A9_f1","Building use F1")
draw(a,"P","path5_acc","POI path accuracy")
draw(b,"B","shape","Building IoU")
draw(b,"R","shape","Road distance reduction (m)",-1)
draw(subset(b,policy=="exclude5"),"P","prefix","POI prefix (exclude L5)")
dev.off()
