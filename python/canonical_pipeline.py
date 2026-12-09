"""Explicit CLI; subprocess failures propagate to targets."""
import argparse, importlib, json
from pathlib import Path
if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['observations','prepare','adopt','regression','retrieval','smoke','bank','train','infer','descriptors','outputs'])
    p.add_argument('request');p.add_argument('response');a=p.parse_args()
    modules={'observations':'canonical_prepared','prepare':'canonical_prepared','outputs':'canonical_evaluation','descriptors':'canonical_producers','infer':'canonical_inference','bank':'canonical_producers','train':'canonical_training','smoke':'canonical_training','adopt':'canonical_identity','regression':'canonical_inference','retrieval':'canonical_evaluation'}
    result=getattr(importlib.import_module(modules[a.stage]),a.stage)(json.loads(Path(a.request).read_text()))
    Path(a.response).write_text(result)
