source('R/supplementary/downstream_prediction_spatial.R')
a<-commandArgs(TRUE);print(dp_spatial_run(a[1],length(a)>1 && a[2]=='pilot'))
