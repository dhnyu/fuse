# Three actual new-dataset scene embeddings; production variogram kernel.
library(targets)
root<-'/mnt/hdd002/dhnyu/fusedata/refactoring/phase4';registry<-jsonlite::read_json(file.path(root,'registry.json'))
receipt<-registry[['500m']]$artifacts$dataset_embeddings[[1]]
python<-'/members/dhnyu/.conda/envs/rgeo/bin/python';fixture<-file.path(root,'bins_fixture');dir.create(fixture,showWarnings=FALSE)
code<-paste0("import json,pandas as pd;from pathlib import Path;r=json.loads(Path('",receipt,"').read_text())['result'];print(json.dumps(r))")
result<-jsonlite::fromJSON(system2(python,c('-c',shQuote(code)),stdout=TRUE))
# The canonical inference receipt points to the real generated embedding array.
stopifnot(file.exists(result$embeddings),file.exists(result$scene_ids))
dictionary<-file.path(fixture,'dictionary.json');writeLines('[]',dictionary)
# inputs() reads descriptors even though the variogram does not use them.
code<-paste0("import pandas as pd;pd.read_csv('",result$scene_ids,"')[['scene_id']].to_parquet('",fixture,"/descriptors.parquet',index=False)")
stopifnot(system2(python,c('-c',shQuote(code)))==0)
input<-file.path(fixture,'inputs.json');jsonlite::write_json(list(result=list(embeddings=list(FM=result$embeddings),scene_ids=result$scene_ids,descriptor_root=fixture)),input,auto_unbox=TRUE)
bins<-file.path(fixture,'bins.json');jsonlite::write_json(list(edges_m=c(0,1000)),bins,auto_unbox=TRUE)
script<-file.path(fixture,'targets.R');writeLines(c('library(targets)',"source('/members/dhnyu/fuse/R/canonical_pipeline.R')",sprintf("tar_option_set(packages=c('jsonlite','yaml'))"),'list(',sprintf("tar_target(input,'%s',format='file'),",input),sprintf("tar_target(bins_file,'%s',format='file'),",bins),"tar_target(bins,jsonlite::read_json(bins_file,simplifyVector=TRUE)),",sprintf("tar_target(variogram,canonical_run('variogram_analysis',list(inputs=input,variogram=bins,reference='%s',validate_reference=FALSE,output_root='%s',sources='python/canonical_analysis.py'),'%s'),format='file'))",yaml::read_yaml('config/analysis.yml')$references$umap_root,fixture,python)),script)
store<-file.path(fixture,'store');tar_validate(script=script);tar_make(script=script,store=store);old<-tar_read(variogram,store=store)[[1]]
jsonlite::write_json(list(edges_m=c(0,2000,5000)),bins,auto_unbox=TRUE);started<-Sys.time();tar_make(script=script,store=store);progress<-tar_progress(store=store);executed<-progress$name[progress$progress=='completed'];new<-tar_read(variogram,store=store)[[1]]
stopifnot(setequal(executed,c('bins_file','bins','variogram')),old!=new)
jsonlite::write_json(list(status='PASS',scope='3 actual fresh-release embeddings; production variogram kernel in isolated test DAG',expected=c('bins_file','bins','variogram'),executed=executed,seconds=as.numeric(difftime(Sys.time(),started,units='secs'))),file.path(root,'bins_incremental.json'),pretty=TRUE,auto_unbox=TRUE)
