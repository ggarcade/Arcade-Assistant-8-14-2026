"""
Verifier — Post-clone verification: file count, total size, and spot-check hashing.
"""
import os
import subprocess
import hashlib
import random
import json


def verify_clone(source_path, target_path, sample_size=50):
    """
    Verify a clone by comparing file counts, sizes, and spot-check hashes.
    
    Returns dict with results for each check type.
    """
    results = {
        'fileCount': {'status': 'checking', 'source': 0, 'target': 0, 'detail': ''},
        'totalSize': {'status': 'checking', 'source': 0, 'target': 0, 'detail': ''},
        'hashCheck': {'status': 'checking', 'matched': 0, 'total': 0, 'detail': ''},
    }

    # 1. File count comparison
    source_count = _count_files(source_path)
    target_count = _count_files(target_path)
    results['fileCount'] = {
        'status': 'pass' if source_count == target_count else 'fail',
        'source': source_count,
        'target': target_count,
        'detail': f'{source_count} source / {target_count} target',
    }

    # 2. Total size comparison
    source_size = _get_total_size(source_path)
    target_size = _get_total_size(target_path)
    size_diff = abs(source_size - target_size)
    # Allow 1MB tolerance for filesystem metadata differences
    size_ok = size_diff < (1024 * 1024)
    results['totalSize'] = {
        'status': 'pass' if size_ok else 'fail',
        'source': source_size,
        'target': target_size,
        'detail': f'{_fmt_bytes(source_size)} source / {_fmt_bytes(target_size)} target',
    }

    # 3. Spot-check hash (random sample)
    try:
        source_files = _list_files(source_path)
        if len(source_files) > sample_size:
            sample = random.sample(source_files, sample_size)
        else:
            sample = source_files

        matched = 0
        mismatched = []
        for rel_path in sample:
            src_file = os.path.join(source_path, rel_path)
            tgt_file = os.path.join(target_path, rel_path)

            if not os.path.exists(tgt_file):
                mismatched.append(rel_path)
                continue

            src_hash = _hash_file(src_file)
            tgt_hash = _hash_file(tgt_file)

            if src_hash == tgt_hash:
                matched += 1
            else:
                mismatched.append(rel_path)

        results['hashCheck'] = {
            'status': 'pass' if matched == len(sample) else 'fail',
            'matched': matched,
            'total': len(sample),
            'detail': f'{matched}/{len(sample)} files match',
            'mismatched': mismatched[:10],  # Only report first 10
        }
    except Exception as e:
        results['hashCheck'] = {
            'status': 'error',
            'matched': 0,
            'total': 0,
            'detail': f'Error during hash check: {e}',
        }

    return results


def _count_files(path):
    """Count files using PowerShell (fast)."""
    try:
        result = subprocess.run(
            ['powershell', '-NoProfile', '-Command',
             f'(Get-ChildItem "{path}" -Recurse -File -ErrorAction SilentlyContinue).Count'],
            capture_output=True, text=True, timeout=120
        )
        return int(result.stdout.strip() or 0)
    except Exception:
        return 0


def _get_total_size(path):
    """Get total size using PowerShell (fast)."""
    try:
        result = subprocess.run(
            ['powershell', '-NoProfile', '-Command',
             f'(Get-ChildItem "{path}" -Recurse -File -ErrorAction SilentlyContinue | '
             f'Measure-Object -Property Length -Sum).Sum'],
            capture_output=True, text=True, timeout=120
        )
        val = result.stdout.strip()
        return int(float(val)) if val else 0
    except Exception:
        return 0


def _list_files(path):
    """List all files relative to path (using os.walk for reliability)."""
    files = []
    for root, _, filenames in os.walk(path):
        for f in filenames:
            full = os.path.join(root, f)
            rel = os.path.relpath(full, path)
            files.append(rel)
    return files


def _hash_file(filepath, chunk_size=65536):
    """SHA-256 hash of a file (reads in chunks for memory efficiency)."""
    sha = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            while True:
                data = f.read(chunk_size)
                if not data:
                    break
                sha.update(data)
        return sha.hexdigest()
    except Exception:
        return None


def _fmt_bytes(b):
    """Format bytes to human-readable string."""
    if b >= 1024 ** 4:
        return f'{b / 1024 ** 4:.1f} TB'
    if b >= 1024 ** 3:
        return f'{b / 1024 ** 3:.1f} GB'
    if b >= 1024 ** 2:
        return f'{b / 1024 ** 2:.0f} MB'
    return f'{b} B'


if __name__ == '__main__':
    import sys
    import pprint
    if len(sys.argv) >= 3:
        result = verify_clone(sys.argv[1], sys.argv[2])
        pprint.pprint(result)
    else:
        print("Usage: python verifier.py <source_path> <target_path>")
