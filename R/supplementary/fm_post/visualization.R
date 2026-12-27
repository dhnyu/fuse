# Original FM, held-out Non-local Top-5
setwd(Sys.getenv("REPORT"))
dir.create("figures",showWarnings=FALSE)
x <- read.csv("epochs.csv")
ink <- c("#006d77","#d35128")
runs <- split(x,x$model)
panel <- function(file,fields,titles,scatter=FALSE) {
  png(file.path("figures",paste0(file,".png")),width=1920,height=510*ceiling(length(fields)/2)+90,res=165,type="cairo")
  on.exit(dev.off())
  par(mfrow=c(ceiling(length(fields)/2),2),mar=c(3.6,4.4,2.2,1),oma=c(0,0,2.4,0),fg="#334858",las=1)
  for(i in seq_along(fields)){
    key <- fields[i]
    xx <- if(scatter) "ce" else "epoch"
    yr <- if(key=="cosine") range(x$p05,x$p95) else range(x[[key]],na.rm=TRUE)
    plot(x[[xx]],x[[key]],type="n",ylim=yr,xlab=if(scatter) "Validation CE (log axis)" else "Epoch",
         ylab="",main=titles[i],bty="l",log=if(scatter) "x" else "")
    grid(col="#e3e8ec",lty=1)
    if(!scatter) abline(v=c(60,71,80,119),lty=3,col="#9ca7ae")
    for(j in 1:2){
      a <- runs[[j]]
      if(key=="cosine") polygon(c(a$epoch,rev(a$epoch)),c(a$p05,rev(a$p95)),col=adjustcolor(ink[j],.12),border=NA)
      if(scatter) points(a$ce,a[[key]],col=adjustcolor(ink[j],.57),pch=16,cex=.8)
      else lines(a$epoch,a[[key]],col=ink[j],lwd=2)
      idx <- which(a$epoch==c(71,80)[j])
      points(a[[xx]][idx],a[[key]][idx],pch=21,bg="white",col=ink[j],lwd=2,cex=1.2)
    }
  }
  mtext("FM0   Aug / Aug",outer=TRUE,side=3,line=.4,adj=.23,col=ink[1],font=2)
  mtext("FM1   Original / Aug",outer=TRUE,side=3,line=.4,adj=.75,col=ink[2],font=2)
}
panel("training",c("train","ce","hit1","mrr","margin","a0_ce"),
      c("Training loss","Common validation CE","Hit@1","MRR","Positive - strongest negative","A0 validation CE"))
panel("space",c("G","J","agreement","macroIoU","elevation","correlation","centeredRMSE","slopeW1"),
      c("Geometry G","Joint J (125 m)","Land cover agreement","Land cover macro IoU","Mean elevation gap (m)","Terrain correlation","Centered RMSE (m)","Slope distribution distance"))
panel("vector",c("B5","Rbuf","axis","R50","KDE","Global","Conditional","J100"),
      c("Building IoU (5 m)","Buffered road IoU","Road orientation","Road R50","POI KDE","Global categories","Conditional categories","Joint J (100 m)"))
panel("validation",c("G","J","agreement","elevation","macroIoU","correlation"),
      c("Geometry G","Joint J","Land cover agreement","Mean elevation gap (m)","Land cover macro IoU","Terrain correlation"),TRUE)
panel("representation",c("effective_rank","PR","norm","cosine","CKA","gap"),
      c("Effective rank","Participation ratio","Raw L2 norm","Unordered pairs: mean and P05-P95","Linear CKA vs Init","Cosine gap: rank 1 - rank 5"))
panel("neighbors",c("overlap5","overlap10","turnover","retained","top1_init","top5"),
      c("Top-5 overlap vs Init","Top-10 overlap vs Init","Top-5 turnover vs previous","Rank 1 retained vs previous","Rank 1 retained vs Init","Mean Top-5 cosine"))
