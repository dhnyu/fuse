# All comparisons submitted to model selection are restricted to Validation and cost.
library(data.table)
setDTthreads(2)
root <- Sys.getenv("CX")
dest <- Sys.getenv("FUSE_RESULT")
stopifnot(nzchar(dest), file.exists(file.path(root,"dashboard.json")))
getdf <- function(id) fread(file.path(root,paste0(id,".csv")),na.strings=c("", "NA"))
save_table <- function(id, x) {
  stopifnot(nrow(x)>0)
  fwrite(x, file.path(dest, paste0(id, ".csv")))
}
runs <- getdf("runs")
stopifnot(uniqueN(runs$name)==32L)
runs[, model:=paste0(arch," R",level)]
# G7 is present for C0 in the saved data, but C0 sees no graph.
architecture <- runs[,.(n=.N,primary=val[seed==152973715],best=mean(val),sd=sd(val),
                          final=mean(final),epoch=paste(best[order(seed)],collapse="/"),
                          context=context[1L],encoder=encoder[1L],
                          train_s=mean(train_s),inference_ms=mean(inference_s)*1e3,
                          infer_MiB=mean(inference_MiB)),by=model][order(best)]
save_table("architecture",architecture)
print(architecture[,.(model,n,best,sd,final,context,encoder)])
paired <- dcast(runs[level%in%2:3 & arch%in%c("C4","C5-3L")],arch+seed~level,value.var="val")
paired[,R3_minus_R2:=get("3")-get("2")]
save_table("paired",paired)
print(paired)
p <- getdf("prediction")[split=="validation" & group=="all" & state=="best"]
save_table("native", p[,.(n=.N,mean_acc=mean(acc),sd_acc=sd(acc),f1=mean(f1),sd_f1=sd(f1),
                         ce=mean(ce),mae=mean(mae),r2=mean(r2)),by=.(arch,level,target)])
q <- getdf("readings")[split=="validation" & kind=="A" & state!="final"]
save_table("neighborhood", q[,.(n=.N,avg=mean(value),sd=sd(value)),by=.(arch,level,method,stage,target,state)])
u <- dcast(q[state=="best" & method=="linear" & metric=="SSE" & stage=="U"],arch+level~target,value.var="value",fun.aggregate=mean)
print(u)
save_table("unmasked",u)
z <- getdf("probes")[group=="validation" & stage%in%c("context","combined","masked","entity") & state!="final"]
z[,f1:=fifelse(kind=="B",A9_f1,fifelse(kind=="R",ROAD_RANK_f1,path5_f1))]
save_table("probe",z[,.(f1=mean(f1),sd_f1=sd(f1),fourier=mean(fourier),sd_fourier=sd(fourier)),
                     by=.(arch,level,stage,state,kind,method)])
r <- getdf("retrieval")[split=="validation" & top==10 & state!="final" & policy!="mixed"]
save_table("retrieval", r[,.(n=.N,sem4=mean(G4_sem),sd4=sd(G4_sem),sem7=mean(sem),sd7=sd(sem),
                            dir4=mean(G4_direction),dir7=mean(direction),typ4=mean(G4_typ),typ7=mean(typ)),
                         by=.(arch,level,stage,state,kind,policy)])
h <- getdf("overlap")[split=="validation" & state!="final" & top==10 & stage=="context"]
save_table("stability",h[,.(n=.N,ov=mean(overlap),sd=sd(overlap),semantic4=mean(sem4),semantic7=mean(sem7),
                             direction4=mean(dir4),direction7=mean(dir7)),
                          by=.(arch,level,kind,state,reference,mode,group,policy)])
v <- getdf("effects")[split=="validation" & state!="final"]
save_table("sensitivity",v[,.(n=.N,cos=mean(cos),L2=mean(l2),combined=mean(combined),sd_cos=sd(cos),
                              delta=mean(delta_acc),flip=mean(flip),seconds=mean(seconds)),
                           by=.(arch,level,kind,state,reference,mode,group)])
l <- getdf("layers")[split=="validation" & state!="final" & kind=="A"]
save_table("layers",l[,.(rank=mean(rank),sd_rank=sd(rank),cos=mean(cos),sd_cos=sd(cos),distinct=mean(distinct)),
                       by=.(arch,level,layer,state)])
writeLines("Validation only. E8 frozen at epoch 60, seed 152973715. Costs measured in original environment.",
           file.path(dest,"selection_inputs.txt"))
