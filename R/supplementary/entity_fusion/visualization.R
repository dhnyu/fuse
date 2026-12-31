root <- Sys.getenv("CF")
folder <- paste0("reports/", Sys.getenv("PAPER"), "_files")
dir.create(folder,showWarnings=FALSE)
read <- function(key) read.csv(file.path(root,paste0(key,".csv")))
palette <- c("#00776D","#376CAC","#BC521E","#784C9A")
hist <- read("all-history")
models <- paste0("E8-",c(96,64,48))
png(file.path(folder,"history.png"),width=1680,height=870,res=150)
par(mfrow=c(2,3),mar=c(3.2,4,2,.7),mgp=c(2,.55,0),cex=.9,fg="#213D48")
for(key in c("geo","sem"))for(v in models){
  a <- hist[hist$family==v,]
  lim <- range(a[[key]],a[[paste0("val_",key)]])
  plot(0,lim[1],type="n",xlim=c(0,60),ylim=lim,log="y",main=paste(v,key),xlab="Epoch",ylab="Loss")
  for(i in 1:3){
    x <- a[a$seed==c(152973715,101,202)[i],]
    lines(x$epoch,x[[key]],col=palette[i],lty=3)
    lines(x$epoch,x[[paste0("val_",key)]],col=palette[i],lwd=2)
    j <- which.min(x[[paste0("val_",key)]])
    points(x$epoch[j],x[[paste0("val_",key)]][j],col=palette[i],pch=16)
  }
  if(v==models[1])legend("topright",c("Base","101","202"),lty=1,col=palette[1:3],bty="n",cex=.82)
}
dev.off()
x <- read("means-evaluation")
png(file.path(folder,"projection.png"),width=1700,height=840,res=150)
par(mfrow=c(2,3),mar=c(4,3.8,2,.6),mgp=c(2,.5,0),cex=.84,fg="#213D48")
for(metric in c("score_mean","score_mlp_mean"))for(k in c("B","R","P")){
  steps <- c("semantic","GS","GST","pre","fused")
  a <- subset(x,kind==k & state=="best")
  y <- sapply(paste0("E7-",c(128,96,64,32)),function(v) {
    b <- a[a$family==v,]
    b[[metric]][match(steps,b$stage)]
  })
  matplot(1:5,y,xaxt="n",xlab="",ylab="",ylim=c(0,1.03),type="o",pch=1:4,col=palette,lty=1,lwd=2,main=paste(k,if(metric=="score_mean")"Linear" else "MLP"))
  axis(1,1:5,c("S","GS","GST","Pre-LN","Fused"))
  if(k=="P")legend("bottomleft",c("128","96","64","32"),col=palette,lty=1,pch=1:4,bty="n")
}
dev.off()
png(file.path(folder,"tradeoff.png"),width=1680,height=650,res=160)
par(mfrow=c(1,2),mar=c(4,4,2,.7),mgp=c(2,.6,0),cex=.9,fg="#213D48")
for(k in c("B","R")){
  r <- subset(x,kind==k & family %in% models & stage %in% c("GS","normalized") & state %in% c("init","best"))
  plot(r$shape_mean,r$agreement_mean,type="n",xlab=if(k=="B") "1 - IoU" else "Hausdorff (m)",ylab="Category agreement",main=paste(k,"Top 5, Init to Best"))
  for(i in 1:3)for(j in 1:2){
    p <- r[r$family==models[i] & r$stage==c("GS","normalized")[j],]
    p <- p[match(c("init","best"),p$state),]
    arrows(p$shape_mean[1],p$agreement_mean[1],p$shape_mean[2],p$agreement_mean[2],length=.09,lwd=2,col=palette[i],lty=j)
    points(p$shape_mean,p$agreement_mean,pch=c(1,16),col=palette[i])
  }
  legend("bottomright",c(models,"Concat","Normalized"),col=c(palette[1:3],"black","black"),lty=c(1,1,1,1,2),bty="n",cex=.76)
}
dev.off()
