#!/usr/bin/env python
"""Isolated supplementary pipeline stage operator; receipts validate fixed outputs."""

import sys, subprocess, time, os

for _thread_env in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_thread_env] = "1"
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from supplementary.downstream_common import *


def main(stage):
    r = root()
    if stage == "source_manifest":
        from supplementary.downstream_dataset import source_manifest

        return source_manifest()
    if stage == "pilots":
        files = []
        for fam in ["sgis", "living", "land", "lst"]:
            p = (
                r
                / "resources/pilot_a/targets"
                / (
                    {
                        "living": "living_population",
                        "land": "official_land_value",
                        "lst": "ecostress_lst",
                    }.get(fam, fam)
                    + ".parquet"
                )
            )
            assert p.exists()
            d = pd.read_parquet(p)
            assert d.scene_id.nunique() == 90
            assert not d.duplicated(["scene_id", "target_id"]).any()
            files.append(p)
        acq = list((r / "resources/pilot_a/coverage/lst_acquisitions").glob("2025*.parquet"))
        assert len(acq) == 3
        for p in acq:
            assert pd.read_parquet(p).acquisition.nunique() == 1
        cov = pd.read_parquet(r / "resources/pilot_a/targets/living_population.parquet")
        assert cov.expected_observation_count.max() <= 42
        return receipt(
            "pilots",
            files,
            dict(
                status="PASS",
                geometry_scenes=90,
                living_days=3,
                lst_acquisitions=3,
                threads=1,
                resource_decision="four internal source workers, one controller worker; prediction two workers, one BLAS thread each; bounded by <4GiB pilot aggregate RSS versus 737GiB available and48 CPUs",
            ),
        )
    if stage in ["sgis", "living", "land", "lst"]:
        log = r / f"logs/production_{stage}.log"
        resource = r / f"resources/production_{stage}.txt"
        with log.open("a") as f:
            subprocess.run(
                [
                    "/usr/bin/time",
                    "-v",
                    "-o",
                    str(resource),
                    "Rscript",
                    "scripts/run_downstream_spatial.R",
                    stage,
                ],
                stdout=f,
                stderr=subprocess.STDOUT,
                check=True,
            )
        file = (
            r
            / "phase2a/targets"
            / (
                {"living": "living_population", "land": "official_land_value", "lst": "ecostress_lst"}.get(
                    stage, stage
                )
                + ".parquet"
            )
        )
        return receipt(stage, [file, resource])
    if stage == "phase2a":
        from supplementary.downstream_dataset import dataset_acceptance
        from supplementary.downstream_analysis import phase_a_report

        p = dataset_acceptance()
        phase_a_report()
        return p
    if stage == "phase2b":
        from supplementary.downstream_cv import build_cv
        from supplementary.downstream_analysis import phase_b_report

        p = build_cv()
        phase_b_report()
        return p
    if stage == "phase2c":
        from supplementary.downstream_prediction import fit_all

        return fit_all()
    if stage == "analysis":
        from supplementary.downstream_analysis import analyze

        return analyze()
    raise ValueError(stage)


if __name__ == "__main__":
    print(main(sys.argv[1]))
