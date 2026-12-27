library(ggplot2)
library(data.table)
root <- Sys.getenv("T")
read <- function(k) fread(file.path(root,paste0(k,".csv")))
models <- c("G3","G5","G6","G7","G8","G9","G10")
palette <- setNames(c("#101f39","#067b75","#72ad88","#b94718","#ff9900","#724f9a","#c36d94"),models)
saveplot <- function(p,k,h=6,w=12) {
  ggsave(file.path(root,"figures",paste0(k,".png")),p,width=w,height=h,dpi=180,bg="white")
}
theme_set(theme_minimal(base_size=13)+theme(panel.grid.minor=element_blank(),legend.position="top",strip.text=element_text(face="bold"),plot.title=element_text(face="bold",color="#134662")))
x <- read("history")
x[,model:=factor(model,models)]
curves <- function(vars,title,k,h) {
 z <- melt(x,id.vars=c("model","epoch"),measure.vars=vars)
 z <- z[is.finite(value),.(value=mean(value)),by=.(model,epoch,variable)]
 p <- ggplot(z,aes(epoch,value,color=model))+geom_line(linewidth=.8)+scale_color_manual(values=palette)+facet_wrap(~variable,ncol=2,scales="free_y")+labs(x="Epoch",y=NULL,color=NULL,title=title)
 saveplot(p,k,h)
}
curves(c("loss","ce","hit1","margin"),"Training loss and common validation  /  seed means","learning",6)
curves(c("B2","Rbuf","axis","R50","KDE","turnover"),"Non-local top 5  /  spatial agreement and neighbour turnover","geography",8.5)
curves(c("rank","norm","cos","drift","overlap5","overlap10"),"Representation dynamics  /  overlap relative to epoch zero","space",8)
study <- read("study")[group=="all" & strength==0]
a <- rbindlist(lapply(c("B","R","P"),function(k) data.table(aug=study$aug,pair=study$pair,type=k,low=study[[paste0(k,"_q5")]],mid=study[[paste0(k,"_q50")]],high=study[[paste0(k,"_q95")]])))
saveplot(ggplot(a,aes(aug,mid,ymin=low,ymax=high,color=pair))+geom_pointrange(position=position_dodge(width=.5))+facet_wrap(~type,ncol=1)+scale_color_manual(values=c("#da6534","#006e73"))+labs(title="Positive cosine  /  median and 5th to 95th percentiles",x=NULL,y=NULL,color=NULL),"positive",7)
heat <- function(z,title,k,h=5,w=10) {
 p <- ggplot(z,aes(x,y,fill=v))+geom_tile(color="white")+geom_text(aes(label=sprintf("%.3f",v)),size=3.6)+scale_fill_gradient(low="#f4f5f7",high="#5fbdb0")+labs(x=NULL,y=NULL,title=title)+theme(legend.position="none",panel.grid=element_blank())
 saveplot(p,k,h,w)
}
v <- melt(study,id.vars=c("aug","pair"),measure.vars=c("low","mid","high"))
heat(v[,.(x=paste(pair,variable),y=aug,v=value)],"Absolute complex change  /  normalized Fourier response","frequency")
v <- read("cross")[state=="best" & pair=="OA",.(v=mean(hit1)),by=.(x=aug,y=model)]
heat(v,"Hit@1  /  transformed evaluation queries to original gallery","cross",7,9)
v <- read("paired")[ref=="G3-Init" & !metric %in% c("B5","B10")]
saveplot(ggplot(v,aes(delta,model,xmin=lo,xmax=hi,color=model))+geom_vline(xintercept=0,linetype=2)+geom_pointrange(orientation="y")+facet_wrap(~metric,scales="free_x",ncol=3)+scale_color_manual(values=palette)+labs(title="Paired change from initialization  /  95% spatial intervals",x="Difference in top-10 correspondence",y=NULL,color=NULL),"change")
v <- read("controls")[state=="best" & model %in% c("G0-equal","G3-Init",models) & grepl("^(A1|A2|A3|A4|A5|P3)_",test)]
v[,c("test","level"):=tstrsplit(test,"_")]
v <- v[,.(value=mean(mean)),by=.(model,test,level=as.numeric(level))]
saveplot(ggplot(v,aes(level,value,color=model))+geom_line()+geom_point()+facet_wrap(~test,scales="free_x")+scale_color_manual(values=c(palette,"G0-equal"="#777777","G3-Init"="#007ac1"))+labs(title="Perturbation sensitivity",x="Scale or deletion (%)   /   rotation (degrees)   /   P3 translation (m)",y="1 - cosine",color=NULL),"controls")
