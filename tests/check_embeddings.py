from sec_3_5_contrastive_learning_of_the_scene_encoder.infer import regression
import yaml

cfg = yaml.safe_load(open("config/study.yml"))
for name in cfg["models"]:
    rows = regression(dict(model=name, study_root=cfg["study_root"]))
    print(name, len(rows), max(r["max_absolute_difference"] for r in rows), flush=True)
