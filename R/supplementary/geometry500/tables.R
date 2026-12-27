suppressPackageStartupMessages({library(dplyr);library(tidyr)})
folder <- Sys.getenv("F")
read_result <- function(file) read.csv(file.path(folder,paste0(file,".csv")),check.names=FALSE)
metrics <- c("B2","B5","B10","Rbuf","axis","R50","KDE")
geo <- read_result("geographic") |> filter(mode=="nonlocal", K==10,group=="all")
aug <- read_result("identification") |> filter(split=="evaluation") |> select(model,seed,hit1,mrr,ce,margin)
models <- geo |> select(model,seed,all_of(metrics)) |> left_join(aug,by=c("model","seed")) |>
 group_by(model) |> summarise(across(-seed,list(avg=mean,sd=sd)),.groups="drop")
write.csv(models,file.path(folder,"comparison.csv"),row.names=FALSE)
