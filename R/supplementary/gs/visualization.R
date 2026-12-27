library(data.table)
library(ggplot2)
library(jsonlite)
root=Sys.getenv("V")
fig=function(k)file.path(root,"figures",paste0(k,".png"))
read=function(k)fread(file.path(root,paste0(k,".csv")))
m=fromJSON(file.path(Sys.getenv("U"),"maps.json"),simplifyVector=FALSE)
col=function(x){
 if(x %in% c(34,44,64))return("#999999")
 if(x %in% c(36,46,66))return("#101010")
 h=((x*137+12)%%360)/360
 l=ifelse(x<37,.57,.37)
 v=l+.65*min(l,1-l)
 hsv(h,2*(1-l/v),v)
}
draw=function(id,title,sel=-1){
 plot.new();plot.window(c(0,500),c(500,0),asp=1,xaxs='i',yaxs='i')
 rect(0,0,500,500,col="#fbfaf5",border="#7790a1")
 g=m$maps[[as.character(id)]]
 for(j in 1:3)for(obj in g[[j]]){
  k=obj[[1]];color=if(sel<0||k==sel)col(k) else "#dfe4e7"
  if(j==3){
   xy=matrix(unlist(obj[[2]]),ncol=2,byrow=T)
   points(xy,pch=16,col=color,cex=.32)
  }else{
   for(a in obj[[2]]){
    xy=matrix(unlist(a),ncol=2,byrow=T)
    if(j==1)polygon(xy,col=color,border="#647687",lwd=.25) else lines(xy,col=color,lwd=1.55)
   }
  }
 }
 rect(2,455,198,499,col="white",border=NA);segments(80,487,180,487,lwd=2)
 text(93,470,"N ^   100 m",cex=.64)
 title(main=title,cex.main=.9,col.main="#173449",line=.2)
}
for(k in names(m$panel)){
 rows=m$panel[[k]];png(fig(k),width=2350,height=410*length(rows),res=168)
 par(mfrow=c(length(rows),6),mar=c(0,.15,1.35,.15),cex=1)
 for(n in names(rows))for(i in 1:6){
  id=rows[[n]][[i]];draw(id,paste0(if(i==1)sub("[0-9]{4}$","",n) else i-1,"   #",id))
 }
 dev.off()
}
png(fig("marks"),width=2160,height=590,res=164)
par(mfrow=c(1,4),mar=c(.1,.1,1.5,.1),cex=1)
draw(20,"Original   #20");draw("permute","Permuted");draw("masked","Masked");draw(20,"Detached housing",0)
dev.off()
saveplot=function(p,k,h=6,w=12)ggsave(fig(k),p,width=w,height=h,dpi=160,bg="white")
theme_set(theme_minimal(base_size=13)+theme(panel.grid.minor=element_blank(),legend.position="top",strip.text=element_text(face="bold"),plot.title=element_text(face="bold",color="#134662")))
s=melt(read("spectrum"),id.vars=c("category","rho","angle"))
saveplot(ggplot(s,aes(angle,rho,fill=value))+geom_tile()+scale_fill_viridis_c()+facet_wrap(~variable)+labs(x="Angular index",y="Radial index",fill="Magnitude",title="Query #20   /   area-normalized detached housing response"),"frequency",4)
if(!file.exists(file.path(root,"epochs.csv")))quit()
x=read("epochs")
x[,model:=sub("-.*","",name)]
curves=function(vars,k,title){
 z=melt(x,id.vars=c("model","epoch"),measure.vars=vars)
 z=z[is.finite(value),.(value=mean(value)),by=.(model,epoch,variable)]
 saveplot(ggplot(z,aes(epoch,value,color=model))+geom_line(linewidth=.78)+scale_color_manual(values=c(A="#10698c",B="#cd4020",D="#a7559b",Dp="#168170",Random="#c79818",Ext="#33394a"))+facet_wrap(~variable,ncol=2,scales="free_y")+labs(x="Epoch",y=NULL,color=NULL,title=title),k,3.1*ceiling(length(vars)/2))
}
curves(c('loss','ce','semantic','hit1'),'learning','Training and validation   /   three-seed means')
curves(c('B5','Rbuf','axis','R50','KDE','overlap'),'geometry','Non-local retrieval   /   geometry and overlap with Init')
curves(c('B4joint','R4joint','P4joint','Bcond','Rcond','Pcond'),'semantic','Joint correspondence and conditional mark affinity')
curves(c('rank','turnover','lookup_var','move','grad0','grad1'),'lookup','Representation and lookup dynamics')
x=read("results")[mode=="nl"&K==5&grepl("^(GS[012]|Null|Residual)_",model)]
x[,c("type","w"):=tstrsplit(model,"_")]
x=rbind(x,rbindlist(lapply(unique(x$type),function(a)copy(read("results")[mode=="nl"&K==5&model=="G0-equal"])[,c("type","w"):=list(a,"0")])))
z=melt(x,id.vars=c('type','w'),measure.vars=c('B5','Rbuf','KDE','B4joint','R4joint','P4joint'))
saveplot(ggplot(z,aes(as.numeric(w),value,color=type))+geom_line()+geom_point()+facet_wrap(~variable,scales='free_y')+labs(x='Semantic weight',y=NULL,color=NULL,title='Geometry to semantic weight   /   non-local top 5'),'weight')
