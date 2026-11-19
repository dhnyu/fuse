#!/usr/bin/env Rscript
# Persistent operator: run with nohup; scientific stages are restartable.
Sys.setenv(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
cfg<-yaml::read_yaml('config/ablation10.yml')
targets::tar_make(script='_targets_ablation10.R',store=cfg$store,reporter='timestamp',callr_function=NULL)
status<-system2(Sys.which('Rscript'),c('tools/targets-network/render_targets_network.R','--script=_targets_ablation10.R',paste0('--store=',cfg$store),paste0('--output-dir=',cfg$output_root,'/dependency_network'),'--phases=tools/targets-network/ablation10_phases.yml'))
if(status!=0L)stop('Network render failed')
