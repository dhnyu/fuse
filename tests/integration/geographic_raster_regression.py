"""Exact decoded scene rasters/support/masks against accepted original observations."""
import json,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'python'))
from canonical_prepared import ObservationCatalog
from retrieval_originals import OriginalReader
root=Path(sys.argv[1]);request=json.loads((root/'request.json').read_text());records=[]
specs=[('lc.f32','landcover_class_fraction',(22,100,100),'float32'),('lc_support.f32','landcover_valid_support',(100,100),'float32'),('lc_mask.u8','landcover_valid_mask',(100,100),'uint8'),('dem.f32','dem_raw_mean',(17,17),'float32'),('dem_support.f32','dem_valid_support',(17,17),'float32'),('dem_mask.u8','dem_valid_mask',(17,17),'uint8')]
with OriginalReader(ObservationCatalog()) as reader:
 for i,s in enumerate(request['scenes'],1):
  original=reader.read(s['original_scene_id'])
  for filename,key,shape,dtype in specs:
   value=np.fromfile(root/f'generated_{i}'/filename,dtype=dtype).reshape(shape)
   expected=original['rasters'][key].astype(dtype)
   if not np.array_equal(value,expected):raise ValueError(f'Raster mismatch {i} {key}: {np.max(np.abs(value.astype(float)-expected.astype(float)))}')
   records.append(dict(scene_id=s['original_scene_id'],field=key,shape=list(shape),exact=True))
(root/'raster_results.json').write_text(json.dumps(dict(status='PASS',comparisons=records,tolerance=0)))
