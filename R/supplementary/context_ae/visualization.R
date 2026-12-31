root <- Sys.getenv("CX")
dir <- file.path("reports",paste0(Sys.getenv("CPAPER"),"_files"))
dir.create(dir,showWarnings=FALSE)
curves <- read.csv(file.path(root,"curves.csv"))
a <- read.csv(file.path(root,"accuracy.csv"))
a <- a[a$seed==152973715 & a$level==3 & a$pre=="True",]
a <- a[order(a$val),]
colors <- hcl.colors(nrow(a),"Dark 3")
winner <- "C5-3L_4_3_1_152973715_all"
png(file.path(dir,"training.png"),width=1750,height=810,res=145)
par(mfrow=c(1,2),mar=c(4.2,4.1,2.8,1),fg="#244452",col.axis="#32555e",las=1)
plot(0,type='n',xlim=c(0,60),ylim=c(.8,3.75),xlab="Epoch",ylab="Loss",main="G7    /    Validation")
grid()
for(i in which(a$graph==7)){
 d <- curves[curves$name==a$name[i],]
 lines(d$epoch,d$val_loss,col=colors[i],lwd=2)
}
legend("topright",a$arch[a$graph==7],col=colors[a$graph==7],lwd=2,bty="n",ncol=2,cex=.76)
d <- curves[curves$name==winner,]
plot(d$epoch,d$loss,type="n",ylim=c(.84,1.6),xlab="Epoch",ylab="Loss",main="C5-3L    /    G4    /    R3   (zoom)")
grid()
cols <- c("#0c747a","#db6336")
lines(d$epoch,d$loss,col=cols[1],lwd=2)
lines(d$epoch,d$val_loss,col=cols[2],lwd=2)
legend("topright",c("Training","Validation"),col=cols,lwd=2,bty="n")
dev.off()
png(file.path(dir,"effect.png"),width=1700,height=790,res=140)
par(mfrow=c(1,2),mar=c(4.6,6.2,2.4,1.2),fg="#244452",las=1)
r <- read.csv(file.path(root,"utilization.csv"))
r <- r[r$name==winner & r$group=="all" & r$target=="path",]
modes <- rev(c("M1","M2","M3","geo","sem","flags","dist","rotate","rewire","none"))
x <- r$acc[match(modes,r$mode)]*100
at <- barplot(x,names.arg=modes,horiz=TRUE,xlim=c(0,29),col=ifelse(modes=="M1",cols[1],cols[2]),border=NA,main="POI    /    exact path (%)",xlab="Accuracy")
text(x+2,at,sprintf("%.1f",x),cex=.8)
b <- a[a$graph==7,]
plot(b$context/1000,b$val,xlim=c(0,64),ylim=c(.8,1.46),pch=19,cex=1.6,col=cols[1],main="G7    /    cost and validation",xlab="Context parameters (x 1,000)",ylab="Loss")
text(b$context/1000,b$val,b$arch,pos=4,cex=.76,offset=.7)
dev.off()
