# REPRODUCIBILITY REPORT

PARTIAL. Read-only baseline capture can be repeated with a new output directory:

```sh
python scripts/audit_refactoring.py --study /mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119 --output /absolute/new/audit_directory
```

The tool hashes Git-visible files, selected checkpoint payloads, embeddings and analysis files without loading pickle. It refuses to replace an existing output directory. Original raw data, entire cache lineage, seed management and complete environment reproduction are not yet captured. Original checkpoint compatibility remains unproven on real inputs.

Execution time: 2026-12-09T13:53:21.297074+09:00. Input commit: 94081aac4af8c3542cef9675dadc331fe77645d4. Prompt scope: preserve thesis methods/results while refactoring and validating FUSE; promote only after all gates.
