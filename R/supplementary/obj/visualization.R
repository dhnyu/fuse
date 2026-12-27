library(data.table)
library(ggplot2)
library(jsonlite)
root=Sys.getenv("Y")
fig=function(k)file.path(root,"figures",paste0(k,".png"))
read=function(k)fread(file.path(root,paste0(k,".csv")))
m=fromJSON(file.path(Sys.getenv("X"),"maps.json"),simplifyVector=FALSE)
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
  id=rows[[n]][[i]];draw(id,paste0(if(i==1)n else i-1,"   #",id))
 }
 dev.off()
}
saveplot=function(p,k,h=6,w=12)ggsave(fig(k),p,width=w,height=h,dpi=160,bg="white")
theme_set(theme_minimal(base_size=13)+theme(panel.grid.minor=element_blank(),legend.position="bottom",strip.text=element_text(face="bold")))
colors=c(O1="#185293",O2="#d34a25",O3="#bc51a3",O4="#098676",O5="#d59013",O6="#512789",O7="#394c50","O2-M"="#f5927d","O4-M"="#85ba5b")
d=read('epochs')
d[,Objective:=factor(model,levels=names(colors))]
lineset=function(fields,key,title){
 y=melt(d[!(model=='O6'&grepl('^rel_',fields[1]))],id.vars=c("Objective","epoch","seed"),measure.vars=fields)
 x=y[,.(m=mean(value,na.rm=T),lo=min(value,na.rm=T),hi=max(value,na.rm=T)),by=.(Objective,epoch,variable)]
 p=ggplot(x,aes(epoch,m,color=Objective,fill=Objective))+geom_ribbon(aes(ymin=lo,ymax=hi),colour=NA,alpha=.07)+geom_line(linewidth=.7)+scale_color_manual(values=colors)+scale_fill_manual(values=colors)+facet_wrap(~variable,scales="free_y",ncol=2)+labs(x="Epoch",y=NULL,title=title,subtitle="Seed mean and range")
 saveplot(p,key,ifelse(length(fields)>4,9,6.8))
}
lineset(c('G','J','J100','Cond','Global','turnover'),'performance','Non-local retrieval across training')
lineset(c('B5','Rbuf','axis','R50','KDE','B4joint','R4joint','P4joint'),'types','Correspondence by object type')
lineset(c('ce','hit1','rank','norm','cka','pr'),'representation','Validation and evaluation diagnostics')
lineset(c('rel_init','rel_stability','rel_teacherGeo','rel_teacherJoint','rel_push','rel_pull'),'reference','Matched probes on the training panel')
lineset(c('Ht','Hs','KL','JS','topmass','overlap5'),'distributions','Last optimization batch   /   reference probabilities')
saveplot(ggplot(d[epoch>0],aes(epoch,loss,group=seed,color=Objective))+geom_line()+facet_wrap(~Objective,scales="free_y")+scale_color_manual(values=colors)+theme(legend.position='none')+labs(title="Objective-specific loss scales",x="Epoch",y=NULL),'loss',8)
p=read('probe')[epoch==0 & model %in% c("O1","O2","O4","O5","O7")]
p[,id:=factor(id,levels=unique(id))]
saveplot(ggplot(melt(p,id.vars=c('id','model'),measure.vars=c('target','student','grad')),aes(id,value,fill=model))+geom_col(position="dodge")+facet_wrap(~variable,ncol=1,scales='free_y')+scale_fill_manual(values=colors)+labs(x="Training scene",y=NULL,title="Training query #20  /  common initial state, fixed reference set"),"gradient",7)
u=read('heat')[model %in% c("O1","O2","O4","O7")]
saveplot(ggplot(u,aes(i,j,fill=cosine))+geom_tile()+coord_equal()+facet_grid(epoch~model)+scale_fill_gradient2(low="#155298",high="#dc5025",limits=c(-1,1))+labs(title="POI L2 lookup cosine similarity",x="Local category index",y=NULL),"lookup",6)
