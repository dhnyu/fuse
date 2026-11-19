# Inputs: bound P1/P3/P4/P5 prepared cache and accepted S09/S10 checkpoints.
# Outputs: config/ablation5.yml fixed external study root. QC inside each stage.
# One controller worker owns BOTH GPUs via locks; two DDP ranks x one CPU thread.
list_ablation5 <- list(
 tar_target(a5_sources, c(list.files('python',pattern='\\.py$',full.names=TRUE), 'config/ablation5.yml','config/training.yml','config/model_inputs.yml'),format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a5_inputs,{a5_sources;ablation5_run('prepare')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a5_fm,{a5_inputs;ablation5_run('reuse','FM')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_vm,{a5_fm;ablation5_run('reuse','VM')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_smoke_rm,{a5_vm;ablation5_run('smoke','RM')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_smoke_semantic,{a5_smoke_rm;ablation5_run('smoke','VM-semantic')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_smoke_geographic,{a5_smoke_semantic;ablation5_run('smoke','VM-geographic')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_rm,{a5_smoke_geographic;ablation5_run('train','RM')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_semantic,{a5_rm;ablation5_run('train','VM-semantic')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_geographic,{a5_semantic;ablation5_run('train','VM-geographic')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_embeddings_fm,{a5_geographic;ablation5_run('infer','FM')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_embeddings_vm,{a5_embeddings_fm;ablation5_run('infer','VM')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_embeddings_rm,{a5_embeddings_vm;ablation5_run('infer','RM')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_embeddings_semantic,{a5_embeddings_rm;ablation5_run('infer','VM-semantic')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_embeddings_geographic,{a5_embeddings_semantic;ablation5_run('infer','VM-geographic')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a5_analysis,{a5_embeddings_geographic;ablation5_run('analyze')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a5_figures,{a5_analysis;ablation5_run('figures')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a5_complete,{a5_figures;ablation5_run('report')},format='file',resources=tar_resources(crew=tar_resources_crew(controller='controller_05')))
)
