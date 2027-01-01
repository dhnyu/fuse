library(data.table)
setDTthreads(2)
root <- Sys.getenv("CX")
paper <- Sys.getenv("PAPER")
dest <- Sys.getenv("FUSE_RESULT")
proof <- Sys.getenv("FUSE_REPORT_PROOF")
stopifnot(nzchar(dest), nzchar(proof), grepl("^[0-9]{8}_[0-9]{4}_context_final$",paper))
asset <- paste0(paper,"_files")
dir <- file.path(dest,asset)
dir.create(dir,showWarnings=FALSE)
readtab <- function(x) fread(file.path(root,paste0(x,".csv")),na.strings=c("","NA"))
basecode <- "R/supplementary/context_final"
text <- gsub("PAPER_STEM",paper,readLines(file.path(basecode,"study.md"),encoding="UTF-8"))
options(knitr.kable.NA="·",scipen=10)
fill <- function(tag,x,labels=names(x),digits=4) {
  i <- which(text==paste0("@",tag))
  stopifnot(length(i)==1,nrow(x)>0,length(labels)==ncol(x))
  csv <- paste0(tag,".csv")
  fwrite(x,file.path(dir,csv))
  tab <- knitr::kable(x,format="pipe",digits=digits,row.names=FALSE,col.names=labels)
  text[i] <<- paste(c(tab,"",sprintf("[수치표 %s](%s/%s)",tag,asset,csv)),collapse="\n")
}
choice <- jsonlite::fromJSON(file.path(proof,"choice.json"))
win <- strsplit(choice$name,"_")[[1]][1]
stopifnot(win=="C5-3L", choice$relation==3, choice$mode=="U", choice$epoch==60)
runs <- readtab("runs")
runs[,id:=trimws(paste(fifelse(arch=="C5","C5-2L",arch),fifelse(arch%chin%c("C0","C1a","C1b"),"",paste0("R",level))))]
v <- runs[,.(n=.N,base=val[seed==152973715],avg=mean(val),sd=sd(val),last=mean(final),
             epochs=paste(best[match(intersect(c(152973715,101,202),seed),seed)],collapse="/"),
             encoder=encoder[1]),by=id][order(avg)]
fill("LOSS",v,c("조건","시드","기본 시드","평균 ↓","표준편차","Final 평균","Best epoch","전체 Encoder"),6)
fill("COST",runs[level==3,.(context=context[1],encoder=encoder[1],head=decoder[1],
     train=mean(train_s),valid=mean(valid_s),vram=mean(GiB),speed=mean(objects_s)/1e6,
     mem=mean(inference_MiB)),by=arch][order(encoder)],
     c("구조","Context","전체","Head","학습 초","검증 초","최대 GiB","백만 객체/s","추론 MiB"),2)

p <- readtab("prediction")[group=="all" & state=="best"]
main <- c("use","structure","rank","roadtype","path")
pred <- dcast(p[split=="validation" & target%in%main & level>=2],
              arch+level~target,value.var="acc",fun.aggregate=mean)
fill("VALID",pred[,.(arch,level,use,structure,rank,roadtype,path)],
     c("구조","R","건물 용도","구조","도로 등급","도로 유형","POI 경로"))
# Pair the three model seeds before taking differences. Selection uses Validation.
paired <- merge(runs[level>=2,.(name,id,seed,val,encoder)],
                p[split=="validation" & target=="path",.(name,path=acc)],by="name")
stopifnot(nrow(paired)==30,uniqueN(paired$name)==30)
compare <- function(a,b) {
  d <- merge(paired[id==a],paired[id==b],by="seed")
  stopifnot(nrow(d)==3, setequal(d$seed,c(101,202,152973715)))
  d[,.(first=a,second=b,seed,loss=val.y-val.x,path_pp=100*(path.y-path.x),extra=encoder.y-encoder.x)]
}
change <- rbindlist(list(compare("C1a","C1b"),compare("C3 R3","C4 R3"),
        compare("C4 R3","C5-2L R3"),compare("C5-1L R3","C5-2L R3"),
        compare("C5-2L R3","C5-3L R3"),compare("C4 R3","C5-3L R3"),
        compare("C4 R2","C4 R3"),compare("C5-3L R2","C5-3L R3")))
fwrite(change,file.path(dir,"paired_validation.csv"))
fill("CONTRAST",change[,.(d=mean(loss),sd=sd(loss),lower=sum(loss<0),pp=mean(path_pp),
              pp_sd=sd(path_pp),higher=sum(path_pp>0),params=extra[1]),by=.(first,second)],
     c("앞 조건","뒤 조건","Δ손실","SD","손실 감소 시드","Δ경로 %p","SD %p","경로 개선 시드","Δ파라미터"),6)
x <- dcast(runs[level>=2 & arch%chin%c(win,"C4")],arch+seed~level,value.var="val")
x[,delta:=get("3")-get("2")]
fill("REL",x,c("구조","시드","R2","R3","R3 − R2"),6)
q <- readtab("readings")
d <- q[split=="validation" & kind=="A" & stage=="U" & target=="direction" & state!="final" &
       arch%chin%c(win,"C4") & level>=2,
       .(mean=mean(value),sd=sd(value)),by=.(arch,level,state,method)]
fill("DIR",d[order(arch,level,method,state)],c("구조","R","상태","판독","방향 SSE ↓","표준편차"),6)
sse <- q[kind=="A" & metric=="SSE"]
v <- dcast(sse[split=="validation" & arch==win & level==3 & state=="best" &
                stage%chin%c("U","LOO","combined","combinedLOO")],
           method+stage~target,value.var="value",fun.aggregate=mean)
fill("UVAL",v[,.(method,stage,type,building,road,poi,distance,direction,topology)],
     c("판독","표현","유형","용도","등급","POI L3","거리","방향","위상"),5)

sel <- p[split=="evaluation" & level>=2]
wide <- dcast(sel[target%chin%main],arch+level~target,value.var="acc",fun.aggregate=mean)
fill("PRED",wide[,.(arch,level,use,structure,rank,roadtype,path)],
     c("구조","R","건물 용도","구조","도로 등급","도로 유형","POI 경로"))
native <- sel[arch==win & level==3,
              .(n=n[1],acc=mean(acc),sd=sd(acc),f1=mean(f1),ce=mean(ce),
                balanced=mean(balanced),top5=mean(top5),rare=mean(rare_f1),mae=mean(mae),r2=mean(r2)),by=target]
fill("NATIVE",native,c("정답","유효 수","정확도","표준편차","F1","CE","균형 정확도","Top-5","희소 F1","MAE","R²"))
groups <- readtab("prediction")[split=="evaluation" & state=="best" & level==3 & arch==win &
                                target%in%c("use","rank","path") & group%in%c("all","new","coincident","single","indoor"),
                                .(n=n[1],acc=mean(acc),sd=sd(acc),f1=mean(f1)),by=.(target,group)]
fill("SOURCE",groups[n>0][order(target,group)],c("정답","관측군","유효 수","정확도","표준편차","F1"))

l <- readtab("layers")[split=="evaluation" & kind=="A" & level==3 & state!="final" &
                       arch%chin%c(win,"C5","C5-1L","C4")]
l <- merge(l,readtab("attention"),by=c("name","ep","arch","level","seed","state","layer"))
layer <- l[,.(rank=mean(rank),sd=sd(rank),relative=mean(relative),cos=mean(cos),neighbor=mean(neighbor),
              nonneighbor=mean(nonneighbor),variance=mean(variance),entropy=mean(entropy),peak=mean(peak),
              change=mean(change)),by=.(arch,state,layer)][order(arch,state,layer)]
fill("LAYERS",layer,c("구조","상태","층","유효 랭크","표준편차","랭크/32","전체 cos","이웃","비이웃","분산","주의 H","최대 주의","층간 변화"))
fullprobe <- readtab("probes")[group=="all"]
# Same observation set and readout in every state. Keep seed-level values and paired changes.
z <- fullprobe[stage%chin%c("context","combined")]
z[,f1:=fifelse(kind=="B",A9_f1,fifelse(kind=="R",ROAD_RANK_f1,path5_f1))]
wide <- dcast(z,arch+level+seed+method+stage+kind~state,value.var=c("f1","fourier"))
stopifnot(nrow(wide)==32*2*2*3,wide[,all(is.finite(f1_init+f1_best+f1_final))])
wide[,c("dF1","dFourier"):=list(f1_best-f1_init,fourier_best-fourier_init)]
fwrite(wide,file.path(dir,"paired_readouts.csv"))
summary <- wide[,.(seeds=uniqueN(seed),base_init=f1_init[seed==152973715],base_best=f1_best[seed==152973715],
             init=mean(f1_init),init_sd=sd(f1_init),best=mean(f1_best),best_sd=sd(f1_best),
             final=mean(f1_final),final_sd=sd(f1_final),gain=mean(dF1),gain_sd=sd(dF1),
             init_cos=mean(fourier_init),init_cos_sd=sd(fourier_init),best_cos=mean(fourier_best),
             best_cos_sd=sd(fourier_best),final_cos=mean(fourier_final),final_cos_sd=sd(fourier_final),
             gain_cos=mean(dFourier),gain_cos_sd=sd(dFourier)),by=.(arch,level,method,stage,kind)]
fwrite(summary,file.path(dir,"state_summary.csv"))
fill("PROBEGAIN",summary[stage=="context"&level>=2&kind=="P",
             .(arch,level,method,init,best,best_sd,final,gain,gain_sd)][order(method,arch,level)],
             c("구조","R","판독","Init","Best","Best SD","Final","ΔF1","Δ SD"),5)
pr <- fullprobe[state!="final" & level==3]
pr[,f1:=fifelse(kind=="B",A9_f1,fifelse(kind=="R",ROAD_RANK_f1,path5_f1))]
probe <- dcast(pr[stage=="context" & method=="linear"],arch+state~kind,
               value.var=c("fourier","f1"),fun.aggregate=mean)
fill("PROBE",probe[,.(arch,state,fourier_B,fourier_R,f1_B,f1_R,f1_P)],
     c("구조","상태","건물 Fourier","도로 Fourier","용도 F1","등급 F1","경로 F1"))
allread <- pr[(arch==win & stage%in%c("context","combined","masked"))|stage=="entity"]
probe <- dcast(allread,stage+state+method~kind,value.var=c("fourier","f1"),fun.aggregate=mean)
fill("MLP",probe[,.(stage,state,method,fourier_B,fourier_R,f1_B,f1_R,f1_P)],
     c("표현","상태","판독","건물 Fourier","도로 Fourier","용도 F1","등급 F1","경로 F1"))
g <- allread[kind%chin%c("B","R") & method=="linear" & stage!="masked",
         .(angle=mean(angle),size=mean(size_mae),aspect=mean(aspect_mae),roundness=mean(compact_mae),
           straight=mean(straight_mae),bend=mean(bend_mae),f1=mean(if (kind[1]=="B") A11_f1 else ROAD_TYPE_f1)),
         by=.(kind,stage,state)]
fill("GEOM",g[order(kind,stage,state)],c("유형","표현","상태","방향 °","규모 MAE","장단축비","원형도","직선성","굴곡","구조·유형 F1"))
h <- dcast(allread[kind=="P" & stage!="masked"],stage+state+method~.,
           value.var=c(paste0("L",1:5,"_f1"),"path5_f1","path5_acc"),fun.aggregate=mean)
fill("POI",h,c("표현","상태","판독","L1 F1","L2 F1","L3 F1","L4 F1","L5 F1","경로 F1","경로 정확도"))

sur <- dcast(sse[split=="evaluation" & state!="final" &
       ((arch==win & level==3 & stage%chin%c("U","combined","LOO","combinedLOO"))|stage=="entity")],
       method+stage+state~target,value.var="value",fun.aggregate=mean)
fill("SUR",sur[,.(method,stage,state,type,building,road,poi,distance,direction,topology)],
     c("판독","표현","상태","유형","용도","등급","POI L3","거리","방향","위상"),5)
selq <- q[split=="evaluation" & kind=="A" & metric=="accuracy" &
      ((arch==win & level==3 & state=="best") | stage=="entity")]
fill("SELF",dcast(selq,stage+method~target,value.var="value",fun.aggregate=mean),
     c("표현","판독","등급","경로","용도"))

ef <- readtab("effects")[arch==win & level==3 & split=="evaluation" & state!="final"]
ov <- readtab("overlap")[arch==win & level==3 & split=="evaluation" & state!="final"]
combined <- merge(ef,ov[stage=="context" & policy=="within" & top==10],
          by=c("name","ep","kind","mode","reference","state","split","arch","level","seed","group"))
rot <- combined[group=="all" & mode%in%c("X","Y","90","180","random","zeroD")]
byseed <- rot[,.(cos=mean(cos),l2=mean(l2),combined=mean(combined),overlap=mean(overlap),
                 flip=mean(flip),delta=mean(delta_acc)),by=.(seed,state,mode)]
fill("ROT",byseed[,.(cos=mean(cos),sd=sd(cos),L2=mean(l2),combined=mean(combined),
                      overlap=mean(overlap),flip=mean(flip),delta=mean(delta)),by=.(state,mode)][order(state,mode)],
     c("상태","변위","c cos","표준편차","L2","128 cos","@10 중복","1순위 교체","Δ정확도"),6)
shift <- combined[state=="best" & group=="all" & mode%chin%c("U","LOO","Z","CF","M1","M2","M3"),
            .(cos=mean(cos),sd=sd(cos),L2=mean(l2),overlap=mean(overlap),acc=mean(acc),
              delta=mean(delta_acc),sem4=mean(sem4),sem7=mean(sem7)),by=.(kind,reference,mode)]
fill("MODES",shift[order(kind,reference,mode)],
     c("유형","기준","조건","c cos","표준편차","L2","@10 중복","정확도","Δ정확도","G4 TV","G7 TV"))
loo <- ov[mode=="LOO" & reference=="U" & group=="all" & state=="best" & stage=="context" &
          policy=="within" & top%in%c(5L,10L,20L)]
fill("RANKS",dcast(loo,kind~top,value.var="overlap",fun.aggregate=mean),c("유형","@5","@10","@20"))
m <- fread(file.path(proof,"timings.csv"))
tm <- m[,.(s=sum(seconds),n=sum(objects),gpu=if(all(is.na(gpu_allocated_MiB))) NA_real_ else max(gpu_allocated_MiB)),
        by=.(device,seed,state,mode)]
fill("TIME",tm[,.(n=n[1],seconds=mean(s),sd=sd(s),speed=mean(n/s),peak=mean(gpu)),
              by=.(device,state,mode)][order(state,mode)],
     c("장치","상태","추론","객체","초","표준편차","객체/초","최대 MiB"))

a <- readtab("tie_audit")
fill("TIE",a[,.(n=sum(n),edges=sum(edges),zero=sum(zero)/sum(edges),ties=sum(ties),rate=sum(ties)/sum(n),
               eligible=sum(ties)/sum(eligible),excluded=sum(excluded),added=sum(added)),by=kind],
     c("유형","관측","간선","거리 0 비율","경계 동점","관측 대비","9개 이상 중","제외 후보","순증 간선"))
fill("REG",a[kind=="P",.(n=sum(n),duplicate=sum(duplicate)/sum(n),inside=sum(inside)/sum(n),
            shared=sum(shared_host)/sum(n),rate=sum(ties)/sum(n)),by=region][order(-rate)],
     c("지역","POI","동일 좌표","건물 내부","포함 건물 공유","경계 동점률"))
stab <- readtab("stability")
fill("EDGE",stab[split=="training",.(edges=sum(edges),MiB=sum(bytes)/2^20,rate=sum(changed)/sum(n),
             poi=rate[kind=="P"],jac=jaccard[kind=="P"]),by=tie],
     c("조건","간선","배열 MiB","전체 변경률","POI 변경률","POI Jaccard"))
ties <- merge(ef[kind=="P" & startsWith(mode,"T")],
      ov[kind=="P" & stage=="context" & top==10 & policy=="same" & startsWith(mode,"T")],
      by=c("name","ep","mode","state","group","reference","kind","split","level","arch","seed"))
ties[mode!="Tall",mode:="난수 1–5"]
tied <- ties[,.(cos=mean(cos),l2=mean(l2),both=mean(combined),acc=mean(acc),delta=mean(delta_acc),
               ov=mean(overlap),sem4=mean(sem4),sem7=mean(sem7)),by=.(group,state,mode,seed)]
fill("PERT",tied[,.(cos=mean(cos),sd=sd(cos),L2=mean(l2),combined=mean(both),acc=mean(acc),
     delta=mean(delta),overlap=mean(ov),sem4=mean(sem4),sem7=mean(sem7)),by=.(group,state,mode)][order(group,state,mode)],
     c("표본","상태","동점","c cos","표준편차","L2","128 cos","경로 정확도","Δ정확도","@10 중복","G4 TV","G7 TV"),5)

allhits <- readtab("retrieval")
desc <- sse[level==3 & state=="best" & stage=="U" & method=="linear"]
desc <- dcast(desc,split+arch+seed~target,value.var="value")
local <- allhits[level==3 & state=="best" & kind=="P" & stage=="context" &
                 policy=="same" & top==10,.(split,arch,seed,G4=G4_sem,G7=sem)]
desc <- merge(desc,local,by=c("split","arch","seed"))
stopifnot(nrow(desc)==48,all(desc[, .N, by=.(split,arch)]$N==3))
fwrite(desc,file.path(dir,"context_by_seed.csv"))
fill("VALIDCTX",desc[split=="validation",.(type=mean(type),building=mean(building),
             road=mean(road),poi=mean(poi),minimum=mean(distance),bearing=mean(direction),
             topology=mean(topology),G4=mean(G4),G7=mean(G7)),by=arch][order(arch)],
     c("구조","유형","용도","등급","POI L3","거리","방향","위상","G4 의미 TV","G7 의미 TV"),5)
byk <- allhits[split=="evaluation" & arch==win & level==3 & stage=="context" & policy=="same",
              .(G4=mean(G4_sem),G4_sd=sd(G4_sem),G7=mean(sem),G7_sd=sd(sem)),by=.(kind,state,top)]
fill("BYK",byk[state!="final"][order(kind,state,top)],c("유형","상태","K","G4 의미","G4 SD","G7 의미","G7 SD"))
fwrite(allhits[arch==win & level%in%c(2,3) & policy!="mixed",
              .(q=queries[1],n=uniqueN(seed),match=mean(match),match_sd=sd(match),
                G4=mean(G4_sem),G4_sd=sd(G4_sem),G7=mean(sem),G7_sd=sd(sem),
                G4_dir=mean(G4_direction),G4_dir_sd=sd(G4_direction),
                G7_dir=mean(direction),G7_dir_sd=sd(direction)),
              by=.(arch,level,split,kind,stage,policy,top,state)],file.path(dir,"retrieval_k.csv"))
allr <- allhits[top==10 & state!="final" & level>=2]
valid <- allr[split=="validation" & kind=="P" & stage=="context" &
              arch%chin%c(win,"C4") & policy=="same",.(sem4=mean(G4_sem),sem7=mean(sem),
               dir4=mean(G4_direction),dir7=mean(direction)),by=.(arch,level,state)]
fill("RELV",valid[order(arch,level,state)],c("구조","R","상태","G4 의미","G7 의미","G4 방향","G7 방향"),5)
rs <- allr[split=="evaluation" & level==3 & arch==win & stage=="context" & policy!="mixed",
     .(sem4=mean(G4_sem),sd=sd(G4_sem),sem7=mean(sem),dir4=mean(G4_direction),
       dir7=mean(direction),typ4=mean(G4_typ),typ7=mean(typ)),by=.(kind,state,policy)]
fill("RET",rs[order(kind,policy,state)],c("유형","상태","후보","G4 의미","표준편차","G7 의미","G4 방향","G7 방향","G4 유형","G7 유형"))
rp <- allr[split=="evaluation" & kind=="P" & policy!="mixed" & level==3 &
          ((arch==win & state=="best")|stage=="entity"),
          .(match=mean(match),sem4=mean(G4_sem),sem7=mean(sem),
            dir4=mean(G4_direction),dir7=mean(direction)),by=.(stage,policy)]
fill("POIRET",rp[order(policy,stage)],c("표현","후보","경로 일치","G4 의미","G7 의미","G4 방향","G7 방향"))
pair <- ov[kind=="P" & mode%chin%c("U","LOO") & policy=="same" & group=="all" &
           reference=="U" & top==10 & stage!="entity",
           .(sem4=mean(sem4),sem7=mean(sem7),dir4=mean(dir4),dir7=mean(dir7),
             overlap=mean(overlap)),by=.(stage,state,mode)]
fill("PAIR",pair[order(stage,state,mode)],c("표현","상태","방식","G4 의미","G7 의미","G4 방향","G7 방향","U와 중복"))

cases <- readtab("examples")
fwrite(cases,file.path(dir,"original_cases.csv"))
fill("CASE",cases[,.(title,scene,local,kind,value,second)],c("기준","장면","객체","유형","선정값","비교 장면·객체"))
casepairs <- fread(file.path(proof,"pairs.csv"))
fill("PAIRS",casepairs[,.(label,entity,init_u,best_u,init_loo,best_loo,combined,turnover)],
     c("사례","h96","Init U","Best U","Init LOO","Best LOO","Best 128","U 순위 변화"),5)
copy <- function(source) {
  stopifnot(file.exists(source))
  stopifnot(file.copy(source,dir,overwrite=FALSE))
}
for (f in c("choice.json","data_access.csv","checkpoints.csv","timings.csv","validation_choice.json","export_bank.csv",
            "table_inventory.csv","recovered.csv","fixed_topk.csv","pairs.csv","pair_hits.csv")) copy(file.path(proof,f))
for (f in c("runs.csv","history.csv","stability.csv","reloading.csv")) copy(file.path(root,f))
for (f in c("same_poi","tie_case","direction_case")) copy(file.path(proof,paste0(f,".png")))
stopifnot(!any(startsWith(text,"@")),!any(grepl("_STEM",text)))
writeLines(text,file.path(dest,paste0(paper,".md")))
