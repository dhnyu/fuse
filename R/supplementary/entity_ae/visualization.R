# Render compact figures for both editions of the report.
root <- Sys.getenv("AE")
folder <- paste0("reports/", Sys.getenv("REPORT"), "_files")
dir.create(folder, showWarnings=FALSE)
palette <- c("#007970", "#C34B2D", "#664FA1")
history <- lapply(c("E3","E4","E5"), function(v) read.csv(file.path(root,v,"history.csv")))
png(file.path(folder,"curves.png"),width=1540,height=840,res=150)
par(mfrow=c(2,3),mar=c(3.2,3.8,2,.6),mgp=c(1.9,.55,0),tcl=-.25,cex=.84,fg="#394A52")
for (key in c("val_loss","rank","val_geo","val_pos","val_sem","val_env")) {
  y <- sapply(history, function(a) a[[key]])
  matplot(0:60,y,type="l",col=palette,lwd=2,lty=1,log=if(key=="rank") "" else "y",
          xlab="Epoch",ylab="",main=switch(key,val_loss="Validation loss",rank="Effective rank",
          val_geo="Geometry",val_pos="Position",val_sem="Semantics",val_env="Environment"))
  if (key=="val_loss") {
    matlines(0:60,sapply(history, function(a) a$loss),col=palette,lty=3)
    legend("topright",c("E3","E4","E5"),col=palette,lty=1,bty="n",cex=.9)
  }
}
dev.off()
png(file.path(folder,"architecture.png"),width=1580,height=530,res=150)
par(mar=rep(0,4))
plot.new()
plot.window(xlim=c(0,1),ylim=c(0,1),xaxs="i",yaxs="i")
boxtext <- function(x,y,w,h,s,fill,ink="#173642") {
  rect(x-w/2,y-h/2,x+w/2,y+h/2,border=NA,col=fill)
  text(x,y,s,cex=.83,col=ink)
}
for(i in 1:5) {
  y <- 1.055-i*.18
  boxtext(.162,y,.29,.141,c("XY / sinusoidal 64","Vector FT 128 + 256","Codes + observed values","LC + DEM 26","Entity type")[i],"#EBF1F3")
  arrows(.313,y,.359,y,length=.06)
  boxtext(.439,y,.14,.141,c("Linear 32","G1/2/3 64","MLP 32","Linear 16","Lookup 16")[i],"#CDECE5")
  arrows(.515,y,.594,.515+(y-.515)*.38,length=.055)
  if(i<5) {
    arrows(.745,.515+(y-.515)*.36,.797,.515+(2.5-i)*.215,length=.06)
    boxtext(.897,.515+(2.5-i)*.215,.18,.16,c("XY (m)","FT / B, R","Codes + values","LC + DEM")[i],"#FCE3D7")
  }
}
boxtext(.67,.515,.14,.54,"Concat 160\nLinear + LN\n\nh = 128","#103942","white")
text(.67,.17,"Frozen output",col="#08776D",font=2,cex=.8)
dev.off()
