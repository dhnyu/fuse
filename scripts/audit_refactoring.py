#!/usr/bin/env python3
"""Read-only baseline capture. Outputs must be a new directory; never loads pickle."""
import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path
from datetime import datetime, timezone


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args]).decode().strip()


def capture(root, study, output):
    # Refuse reuse so a later audit cannot silently replace baseline evidence.
    output.mkdir(parents=True, exist_ok=False)
    tracked = set(git(root, 'ls-files', '-z').split('\0')) - {''}
    paths = sorted(set(git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')) - {''})
    rows = []
    for name in paths:
        p = root / name
        if not p.is_file():
            rows.append((name, name in tracked, 'UNKNOWN', 'missing or non-file', '', ''))
            continue
        # No filename-only inference of scientific activity or obsolescence.
        rows.append((name, name in tracked, 'UNKNOWN', 'requires runtime dependency review', p.stat().st_size, sha256(p)))
    with (output / 'FILE_INVENTORY.csv').open('x', newline='') as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(['path', 'tracked', 'status', 'evidence', 'bytes', 'sha256'])
        writer.writerows(rows)
    records, metrics = [], {}
    embeddings = []
    # Selected receipts identify the exact historical checkpoint, independently
    # hash its bytes rather than trusting the receipt's claimed checksum.
    for receipt in sorted(study.glob('*/selected.json')):
        value = json.loads(receipt.read_text())
        checkpoint = value.get('checkpoint') or value.get('payload')
        if isinstance(checkpoint, dict):
            checkpoint = checkpoint.get('path')
        record = {'receipt': str(receipt), 'receipt_sha256': sha256(receipt), 'content': value}
        if isinstance(checkpoint, str):
            p = Path(checkpoint)
            record['checkpoint_exists'] = p.is_file()
            if p.is_file():
                record['checkpoint_sha256'] = sha256(p)
                record['matches_receipt'] = record['checkpoint_sha256'] == value.get('sha256')
        records.append(record)
        metrics[receipt.parent.name] = value.get('validation', {})
    for receipt in sorted(study.glob('*/embeddings.json')):
        value = json.loads(receipt.read_text())
        p = Path(value.get('path', str(receipt.parent / 'embeddings.npy')))
        record = {'receipt': str(receipt), 'receipt_sha256': sha256(receipt), 'content': value, 'exists': p.is_file()}
        if p.is_file():
            record['sha256'] = sha256(p)
            record['matches_receipt'] = record['sha256'] == value.get('sha256')
        embeddings.append(record)
    artifacts = []
    for p in sorted(study.glob('analysis/*')):
        if p.is_file():
            artifacts.append({'path': str(p), 'bytes': p.stat().st_size, 'sha256': sha256(p)})
    manifest = {'created_utc': datetime.now(timezone.utc).isoformat(), 'head': git(root, 'rev-parse', 'HEAD'),
                'git_status': git(root, 'status', '--porcelain'), 'study': str(study),
                'scope': 'selected receipts, selected checkpoints when identified, analysis files; raw data and other studies not hashed',
                'selected': records, 'embeddings': embeddings, 'artifacts': artifacts, 'file_count': len(rows)}
    (output / 'BASELINE_MANIFEST.json').write_text(json.dumps(manifest, indent=2))
    (output / 'BASELINE_METRICS.json').write_text(json.dumps({'source': 'historical selected.json; not rerun', 'models': metrics}, indent=2))
    print(json.dumps({'files': len(rows), 'receipts': len(records), 'analysis_files': len(artifacts)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--study', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.study.is_dir():
        parser.error('Study directory does not exist')
    capture(args.root.resolve(), args.study.resolve(), args.output.resolve())
