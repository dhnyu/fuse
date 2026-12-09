# REGRESSION TEST REPORT

Executed in rgeo: PYTHONPATH=python OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m pytest -q -p no:cacheprovider tests/python/test_ablation10.py tests/python/test_checkpoint_resolution.py — 55 passed in 16.96s. New audit test: tests/python/test_refactoring_audit.py — 1 passed. It verifies checkpoint mismatch detection, source preservation and refusal to overwrite evidence. Source syntax imported successfully.

Not executed: full R/Python suites, original-data equivalence, real-checkpoint intermediate outputs, training smoke, DDP/resume, end-to-end pipeline. Existing production artifacts were read, not regenerated.

Execution time: 2026-12-09T13:53:21.297074+09:00. Input commit: 94081aac4af8c3542cef9675dadc331fe77645d4. Prompt scope: preserve thesis methods/results while refactoring and validating FUSE; promote only after all gates.
