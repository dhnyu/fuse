# User-authorized five-model study, dissertation 3.5 / 4.3–4.5.
# Fixed output paths and independent store; no maintenance dependency.
ablation5_run <- function(stage, model = NULL) {
  cfg <- yaml::read_yaml('config/ablation5.yml')
  args <- c('scripts/ablation5.py',stage,if (!is.null(model)) c('--model',model))
  status <- system2(Sys.which('python'),args)
  if (status != 0L) stop('Five-model stage failed: ',stage,' ',model)
  path <- switch(stage, prepare=file.path(cfg$output_root,'inputs.json'),
    smoke=file.path(cfg$output_root,model,'smoke.json'),
    reuse=file.path(cfg$output_root,model,'selected.json'),
    train=file.path(cfg$output_root,model,'selected.json'),
    infer=file.path(cfg$output_root,model,'embeddings.json'),
    analyze=file.path(cfg$output_root,'analysis','manifest.json'),
    figures=file.path(cfg$output_root,'figures','manifest.json'),
    report=file.path(cfg$output_root,'completion.json'))
  stopifnot(file.exists(path),file.info(path)$size>0)
  # Python validates all payloads before publishing a completion/manifest marker.
  normalizePath(path)
}
