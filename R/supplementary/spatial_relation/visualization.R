root <- Sys.getenv("REL")
folder <- paste0("reports/",Sys.getenv("DOC"),"_files")
dir.create(folder,showWarnings=FALSE)
read <- function(key) read.csv(file.path(root,paste0(key,".csv")))
grid <- read("sensitivity")
radius <- sort(unique(grid$r))
ks <- c(4,8,16,32,0)
palette <- c("#204660","#079583","#527cbe","#bc5537","#8064a4")
fields <- list("Neighbors"=grid$degree,"Isolated (%)"=100*grid$isolate,"Types"=grid$diversity,
               "Mean furthest (m)"=grid$maxmean,"Rows (M)"=grid$edges/1e6,
               "Storage (MB)"=grid$MB,"Saving vs G0 (%)"=100*grid$reduction,"Maximum (m)"=grid$farthest)
for (style in c("heat","curves")){
  png(file.path(folder,paste0(style,".png")),width=2040,height=1100,res=145)
  par(mfrow=c(2,4),mar=c(3.5,3.5,2.3,1),mgp=c(2,.6,0),cex=.9,fg="#203f50")
  for(label in names(fields)){
    v <- fields[[label]]
    if(style=="heat"){
      plot(0,0,type="n",xlim=c(.5,5.5),ylim=c(.5,6.5),xaxs="i",yaxs="i",axes=FALSE,xlab="K",ylab="Radius (m)",main=label)
      axis(1,at=1:5,labels=c(ks[1:4],"All"),tick=FALSE)
      axis(2,at=1:6,labels=rev(radius),las=1,tick=FALSE)
      x <- match(grid$k,ks); y <- match(grid$r,rev(radius))
      a <- (v-min(v))/diff(range(v))
      rect(x-.49,y-.49,x+.49,y+.49,col=colorRampPalette(c("#ecf6f3","#75c8ba","#07535b"))(101)[round(100*a)+1],border=NA)
      text(x,y,formatC(v,format="f",digits=ifelse(max(abs(v))>200,1,2)),cex=.77,col=ifelse(a>.68,"white","#133746"))
    }else{
      # Log axes only where all values are positive and uncapped counts dominate.
      logy <- if(min(v)>0 && max(v)/min(v)>25)"y" else ""
      plot(grid$r,v,log=logy,type="n",main=label,xlab="Radius (m)",ylab="",las=1)
      for(i in seq_along(ks)){
        sel <- grid$k==ks[i]
        lines(grid$r[sel],v[sel],type="o",lwd=2,col=palette[i],pch=14+i)
      }
      if(label=="Neighbors")legend("topleft",c("4","8","16","32","All"),col=palette,lty=1,bty="n",ncol=2,cex=.75)
    }
  }
  dev.off()
}
m <- subset(read("means"),weight=="object" & group=="all")
a <- subset(read("access"),group=="in")
png(file.path(folder,"reach.png"),width=1760,height=760,res=150)
par(mfrow=c(1,2),mar=c(4,4,3,1),mgp=c(2,.6,0),cex=.88,fg="#223743")
for(j in 1:2){
  d <- if(j==1)m[,c("h1","h2","h3")] else 100*a[,c("h1R","h2R","h3R")]
  barplot(t(as.matrix(d)),beside=TRUE,col=palette[1:3],border=NA,names.arg=paste0("G",0:8),las=1,
          ylim=c(0,max(d)*1.2),main=c("Reachable objects","Indoor POI reaching a road (%)")[j])
  legend("topright",paste(1:3,"hop"),fill=palette[1:3],bty="n",horiz=TRUE)
}
dev.off()
png(file.path(folder,"city.png"),width=1880,height=760,res=150)
par(mfrow=c(1,2),mar=c(1.2,1,2,1),cex=.9,fg="#20394b")
for(j in c(0,7)){
  a <- merge(read("region"),read(paste0("node_scene",j)),by="scene",all.x=TRUE)
  cols <- c("#dee3e3","#cfebe6","#85cdbd","#33898c","#154860","#dc7332")
  z <- cut(a$h3share,c(-1,.05,.1,.2,.5,1),labels=FALSE)
  plot(a$center_x,a$center_y,asp=1,col=cols[ifelse(is.na(z),1,1+z)],pch=15,cex=.65,axes=FALSE,xlab="",ylab="",main=paste0("G",j,"   /   Mean 3-hop share"))
  legend("bottomleft",c("Empty","0-5%","5-10%","10-20%","20-50%",">50%"),pch=15,col=cols,ncol=2,bty="n",cex=.82)
}
dev.off()
