# Isolated extension; fixed external paths in config/ablation8.yml.
# 1 worker holds GPU 0/1 locks, 2 DDP ranks x 1 thread; no maintenance edges.
list_ablation8 <- list( tar_target(a8_sources, {c('python/ablation8_models.py','python/ablation8_runtime.py','python/ablation8_pipeline.py','python/ablation8_analysis.py','config/ablation8.yml')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a8_inputs, {a8_sources;ablation8_run('prepare')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a8_smoke_all, {a8_inputs;ablation8_run('smoke','VM-all')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_smoke_geographic, {a8_smoke_all;ablation8_run('smoke','VM-geographic')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_smoke_semantic_context, {a8_smoke_geographic;ablation8_run('smoke','VM-semantic-context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_train_all, {a8_smoke_semantic_context;ablation8_run('train','VM-all')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_train_geographic, {a8_train_all;ablation8_run('train','VM-geographic')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_train_semantic_context, {a8_train_geographic;ablation8_run('train','VM-semantic-context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_infer_all, {a8_train_semantic_context;ablation8_run('infer','VM-all')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_infer_geographic, {a8_infer_all;ablation8_run('infer','VM-geographic')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_infer_semantic_context, {a8_infer_geographic;ablation8_run('infer','VM-semantic-context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a8_analysis, {a8_infer_semantic_context;ablation8_run('analyze')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a8_complete, {a8_analysis;ablation8_run('report')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05')))
)
