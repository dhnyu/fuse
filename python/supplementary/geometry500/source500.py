import io
import os
from pathlib import Path

import pyarrow.parquet as pq
import yaml
from sec_3_5_contrastive_learning_of_the_scene_encoder.data import ArtifactCatalog

W = Path(os.environ["W"])
F = Path(os.environ["F"])
cfg = yaml.safe_load(open("config/models.yml"))
train = yaml.safe_load(open("config/training.yml"))
h = train["parents"]
root = Path(train["parent_roots"]["scene_data"])


def catalog():
    return ArtifactCatalog(
        dict(
            p3=root / "original_scene_cache" / h["p3_cache_id"],
            p4=root / "augmentation_banks" / h["p4_master_bank_id"],
            p5=root / "fixed_queries" / h["p5_query_authority_id"],
        ),
        h,
        False,
    )


def table(t, key, cols=None):
    return pq.read_table(
        io.BytesIO(t.extractfile(key + ".parquet").read()),
        columns=cols,
        use_threads=False,
    ).to_pandas()
