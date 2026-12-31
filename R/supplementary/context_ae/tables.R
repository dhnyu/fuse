root <- Sys.getenv("CX")
paper <- Sys.getenv("CPAPER")
fetch <- function(stem) read.csv(file.path(root,paste0(stem,".csv")),stringsAsFactors=FALSE)
text <- readLines("python/supplementary/context_ae/report.md",encoding="UTF-8")
text <- gsub("PAPER_STEM",paper,text)
options(knitr.kable.NA="·",scipen=8)
fill <- function(tag,x,labels=names(x)){
 i <- match(paste0("@",tag),text)
 stopifnot(!is.na(i),nrow(x)>0)
 text[i] <<- paste(knitr::kable(x,format="pipe",digits=4,row.names=FALSE,col.names=labels),collapse="\n")
}
win <- "C5-3L_4_3_1_152973715_all"
prior <- "C0_7_3_1_152973715_all"
a <- subset(fetch("accuracy"),seed==152973715)
a$id <- paste(a$arch,paste0("G",a$graph),paste0("R",a$level),ifelse(a$pre=="True","","E8-Init"))
a$id <- trimws(a$id)
a <- a[order(a$val),]
fill("MAIN",a[c("id","val","use","structure","rank","roadtype","laneMAE","path","L5")],c("구성","검증 손실","용도","구조","도로등급","도로유형","차로 MAE","경로","L5"))
a$Mps <- a$objects_s/1e6
fill("COST",a[c("id","context","encoder","edges","train_s","GiB","Mps","scenes_s","inference_MiB")],c("구성","추가","합계","간선","학습 초","학습 GiB","백만 객체/s","장면/s","추론 MiB"))
p <- fetch("prediction")
b <- subset(p,name==win & state=="best" & split=="evaluation" & group=="all")
d <- subset(p,name==win & state=="best" & split=="evaluation" & group=="new")
b$novel <- d$n;b$novelacc <- d$acc
fill("TARGET",b[c("target","n","ce","acc","balanced","f1","top5","rare_n","rare_f1","common_f1","novel","novelacc")],c("속성","유효 n","CE","Acc","BA","F1","Top5","희소 n","희소 F1","빈번 F1","신규 n","신규 Acc"))
replicates <- fetch("replicated")
fill("SEED",replicates[!grepl("count",names(replicates))])
diag <- subset(fetch("layers"),name==win)
fill("LAYERS",diag[c("ep","layer","cos","neighbor","nonneighbor","change","rank","relative","variance","entropy","peak")])
probes <- subset(fetch("probes"),group=="all" & state!="final")
probe_cols <- c("name","state","stage","method","kind","fourier","size_r2","angle","A9_f1","A11_f1","ROAD_RANK_f1","ROAD_TYPE_f1","path5_acc","path5_f1")
z <- subset(probes,(name==win & stage %in% c("masked","combined","context")) | (name==prior & stage=="entity"))
z <- z[order(z$kind,z$method,z$stage,-z$ep),]
fill("PROBE",z[probe_cols[-1]])
v <- subset(probes,stage=="masked" & name %in% c(win,"C5-3L_4_3_0_152973715_all") & method=="mlp")
v$name <- ifelse(v$name==win,"E8-60","E8-0")
fill("PRE",v[c("name","state","kind","A9_f1","ROAD_RANK_f1","path5_f1","path5_acc")])
u <- subset(fetch("utilization"),name==win & group=="all")
v <- u[u$target=="use",c("mode","acc")]
names(v)[2] <- "use"
for(k in c("rank","structure","path","L5"))v[[k]] <- u$acc[u$target==k]
fill("INT",v)
v <- subset(fetch("retrieve"),split=="evaluation" & top==10 & state!="final" & ((name==win & stage!="entity")|(name==prior & stage=="entity")))
fill("RET",subset(v,policy=="within" | (kind=="P" & policy %in% c("same","other","mixed")))[c("kind","policy","stage","ep","queries","match","type_match","typ","sem","size","shape","distance","direction","topology")])
writeLines(text,file.path("reports",paste0(paper,".md")))
