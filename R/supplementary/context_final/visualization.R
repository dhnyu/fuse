library(data.table)
setDTthreads(2)
out <- Sys.getenv("FUSE_RESULT")
stem <- Sys.getenv("PAPER")
dir <- file.path(out,paste0(stem,"_files"))
loadcsv <- function(n) fread(file.path(Sys.getenv("CX"),paste0(n,".csv")),na.strings=c("","NA"))
stopifnot(dir.exists(dir))
ink <- "#163E49"
teal <- "#00796B"
rust <- "#BA451D"
steel <- "#41658D"
grey <- "#688493"
cols <- c("C0"="#737F8C","C1a"="#A88B44","C1b"="#935420","C3"="#B7534E","C4"="#3A76AD",
          "C5-1L"="#825D92","C5-2L"="#54A291","C5-3L"="#00675F")
panel <- function(name,h=740){
  png(file.path(dir,paste0(name,".png")),width=1860,height=h,res=152,type="cairo")
  par(mfrow=c(1,2),las=1,fg=ink,col.axis=ink,col.main=ink,col.lab=ink,
      family="Noto Sans CJK KR",mar=c(4.3,5.1,3,1.6),cex=.95,cex.main=1.16,bty="l")
}
lines_bg <- function() grid(lty=1,col="#DFE8E8")
a <- loadcsv("history")[level==3]
a[arch=="C5",arch:="C5-2L"]
panel("validation")
for (zoom in c(FALSE,TRUE)){
  graph <- if(zoom) names(cols)[4:8] else names(cols)
  d <- a[arch%chin%graph,.(avg=mean(val_loss),s=sd(val_loss)),by=.(arch,epoch)][order(epoch)]
  limits <- if(zoom) c(.86,.99) else c(.8,max(d$avg)+.05)
  plot(0,type="n",xlim=if(zoom)c(15,60) else c(0,60),ylim=limits,
       xlab="Epoch",ylab="검증 손실",main=if(zoom)"관계 모형의 학습 후반" else "G4 구조 비교 · 세 시드 평균")
  lines_bg()
  for (i in graph){
    z <- d[arch==i]
    if(zoom)polygon(c(z$epoch,rev(z$epoch)),c(z$avg+z$s,rev(z$avg-z$s)),col=adjustcolor(cols[i],alpha.f=.17),border=NA)
    lines(z$epoch,z$avg,col=cols[i],lwd=ifelse(i=="C5-3L",3.2,2))
  }
  legend("topright",graph,col=cols[graph],lwd=2,ncol=if(zoom)3 else 2,bty="n",cex=.8)
}
dev.off()

panel("cost")
runs <- loadcsv("runs")[level==3]
runs[arch=="C5",arch:="C5-2L"]
z <- runs[,.(avg=mean(val),s=sd(val),p=context[1]/1000),by=arch]
plot(z$p,z$avg,type="n",xlim=c(0,58),ylim=c(.8,1.47),xlab="문맥 Encoder 파라미터 (천 개)",
     ylab="검증 손실",main="추가 파라미터와 검증 성능")
lines_bg()
segments(z$p,z$avg-z$s,z$p,z$avg+z$s,lwd=3,col=cols[z$arch])
points(z$p,z$avg,pch=19,cex=1.5,col=cols[z$arch])
pos <- c("C0"=4,"C1a"=1,"C1b"=3,"C3"=1,"C4"=1,"C5-1L"=3,"C5-2L"=3,"C5-3L"=3)
text(z$p,z$avg,z$arch,pos=pos[z$arch],cex=.8,col=ink)
delta <- fread(file.path(dir,"REL.csv"))
delta[,y:=1:.N]
label <- paste(delta$arch,delta$seed)
par(mar=c(4.3,10.5,3,1.3))
plot(0,type="n",xlim=c(-.00175,.00105),ylim=c(.45,6.55),yaxt="n",
     main="같은 시드에서의 변위 추가 효과",xlab="검증 손실 차이 (R3 − R2)",ylab="")
axis(2,at=delta$y,labels=label,tick=FALSE,cex.axis=.78)
abline(v=0,col=grey,lwd=1.5)
segments(0,delta$y,delta$delta,delta$y,col=ifelse(delta$delta>0,rust,teal),lwd=4)
points(delta$delta,delta$y,pch=16,col=ifelse(delta$delta>0,rust,teal),cex=1.2)
dev.off()

panel("audit")
sse <- loadcsv("readings")[split=="validation" & arch=="C5-3L" & level==3 & stage=="U" &
     kind=="A" & method=="linear" & metric=="SSE" & state!="final"]
y <- dcast(sse,target~state,value.var="value",fun.aggregate=mean)
y[,delta:=best-init]
setorder(y,delta)
targets <- c(building="건물 용도",direction="방향",distance="거리",poi="POI L3",
             road="도로 등급",topology="위상",type="유형")
d <- y$delta
par(mar=c(4.3,6.8,3,1.6))
barplot(d,horiz=TRUE,names.arg=targets[y$target],main="주변 정보의 선형 판독",
        xlab="분포 제곱오차 변화 (Best − Init)",col=ifelse(d>0,rust,teal),border=NA,cex.names=.83,
        xlim=c(-.06,.12))
abline(v=0,col=ink)
v <- loadcsv("retrieval")[split=="validation" & arch=="C5-3L" & level==3 & kind=="P" &
     stage=="context" & policy!="mixed" & top==10 & state!="final"]
r <- dcast(v,policy~state,value.var=c("sem","G4_sem"),fun.aggregate=mean)
d <- rbind(r$G4_sem_best-r$G4_sem_init,r$sem_best-r$sem_init)
cols2 <- c(steel,teal)
par(mar=c(4.3,5.5,3,1.6))
barplot(d,beside=TRUE,names.arg=c("다른 경로","동일 경로","유형 내")[match(r$policy,c("other","same","within"))],
        main="POI 문맥 검색 · 평가 그래프에 따른 변화",ylab="이웃 의미 TV 변화 (Best − Init)",
        col=cols2,border=NA,cex.names=.86,ylim=c(min(d)*1.2,max(d)*1.9))
abline(h=0,col=ink)
legend("bottomleft",c("G4 기준","G7 기준"),fill=cols2,cex=.8,border=NA,bty="n")
dev.off()

panel("independence")
e <- loadcsv("effects")[split=="evaluation" & kind=="P" & arch=="C5-3L" & level==3 &
                       state=="best" & reference=="U" & group=="all"]
z <- e[mode%chin%c("U","LOO","Z","CF","M1","M2","M3"),.(v=100*mean(acc),se=100*sd(acc)),by=mode]
z <- z[match(c("U","LOO","Z","CF","M1","M2","M3"),mode)]
at <- barplot(z$v,names.arg=z$mode,main="같은 POI의 의미 입력 조건 비교",ylab="유효 경로 일치 (%)",
              ylim=c(0,max(z$v+z$se)+4.5),col=c(rep(steel,4),rep(teal,3)),border=NA,cex.names=.86)
segments(at,z$v-z$se,at,z$v+z$se,col=ink)
text(at,z$v+z$se+1.6,sprintf("%.1f",z$v),cex=.78,col=ink)
t <- fread(file.path(dir,"EDGE.csv"))
x <- t$edges/1e6
at <- barplot(x,names.arg=t$tie,main="G4 동점 처리에 따른 훈련 그래프 크기",
              ylab="방향성 간선 (백만 개)",ylim=c(0,max(x)+7),
              col=ifelse(t$tie=="Tall",rust,ifelse(t$tie=="T0",teal,steel)),border=NA,cex.names=.84)
text(at,x+2,sprintf("%.1f",x),cex=.78,col=ink)
dev.off()
