# New study/store; inputs: frozen five/eight-model lineage and accepted banks.
# Outputs: config/ablation10.yml. 1 GPU controller, 2 ranks x 1 CPU thread.
# Every model stage verifies outputs before its completion receipt.
list_ablation10 <- list(
 tar_target(a10_sources, {c('python/ablation10_models.py','python/ablation10_runtime.py','python/ablation10_pipeline.py','python/ablation10_analysis.py','python/ablation10_figures.py','scripts/ablation10.py','scripts/ablation10_worker.py','config/ablation10.yml')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a10_inputs, {a10_sources;ablation10_run('prepare')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a10_smoke_all, {a10_inputs;ablation10_run('smoke','VM-all')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_smoke_vm_semantic_first, {a10_smoke_all;ablation10_run('smoke','vm_all_semantic_context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_smoke_fm_semantic_first, {a10_smoke_vm_semantic_first;ablation10_run('smoke','fm_semantic_context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_smoke_geographic, {a10_smoke_fm_semantic_first;ablation10_run('smoke','VM-geographic')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_smoke_semantic_context, {a10_smoke_geographic;ablation10_run('smoke','VM-semantic-context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_train_all, {a10_smoke_semantic_context;ablation10_run('train','VM-all')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_train_vm_semantic_first, {a10_train_all;ablation10_run('train','vm_all_semantic_context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_train_fm_semantic_first, {a10_train_vm_semantic_first;ablation10_run('train','fm_semantic_context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_train_geographic, {a10_train_fm_semantic_first;ablation10_run('train','VM-geographic')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_train_semantic_context, {a10_train_geographic;ablation10_run('train','VM-semantic-context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_infer_all, {a10_train_semantic_context;ablation10_run('infer','VM-all')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_infer_vm_semantic_first, {a10_infer_all;ablation10_run('infer','vm_all_semantic_context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_infer_fm_semantic_first, {a10_infer_vm_semantic_first;ablation10_run('infer','fm_semantic_context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_infer_geographic, {a10_infer_fm_semantic_first;ablation10_run('infer','VM-geographic')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_infer_semantic_context, {a10_infer_geographic;ablation10_run('infer','VM-semantic-context')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_gpu_02'))),
 tar_target(a10_analysis, {a10_infer_semantic_context;ablation10_run('analyze')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05'))),
 tar_target(a10_complete, {a10_analysis;ablation10_run('report')}, format='file', resources=tar_resources(crew=tar_resources_crew(controller='controller_05')))
)
