import importlib.util
import json
import subprocess
from pathlib import Path

spec = importlib.util.spec_from_file_location('audit', Path(__file__).parents[2] / 'scripts/audit_refactoring.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_capture_preserves_and_detects_mismatch(tmp_path):
    root = tmp_path / 'repo'
    root.mkdir()
    subprocess.run(['git', 'init', str(root)], check=True, capture_output=True)
    (root / 'input.txt').write_text('user content')
    subprocess.run(['git', '-C', str(root), 'add', 'input.txt'], check=True)
    subprocess.run(['git', '-C', str(root), '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.org', 'commit', '-m', 'fixture'], check=True, capture_output=True)
    study = tmp_path / 'study'
    model = study / 'FM'
    model.mkdir(parents=True)
    checkpoint = model / 'checkpoint.pt'
    checkpoint.write_bytes(b'fixture checkpoint; never unpickle')
    (model / 'selected.json').write_text(json.dumps({'checkpoint': str(checkpoint), 'sha256': 'wrong', 'validation': {'loss': 1}}))
    output = tmp_path / 'audit'
    audit.capture(root, study, output)
    manifest = json.loads((output / 'BASELINE_MANIFEST.json').read_text())
    assert manifest['selected'][0]['matches_receipt'] is False
    assert checkpoint.read_bytes() == b'fixture checkpoint; never unpickle'
    assert (root / 'input.txt').read_text() == 'user content'
    import pytest
    with pytest.raises(FileExistsError):
        audit.capture(root, study, output)
