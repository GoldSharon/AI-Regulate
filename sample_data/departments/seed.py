import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from lab import pdf_intake
from lab.overview import DEPARTMENTS


ROOT = Path(__file__).resolve().parent


def seed(sample, apply):
    department = sample['department']
    if department not in DEPARTMENTS:
        raise ValueError('Unknown demo department')
    body = (ROOT / sample['file']).read_bytes()
    title = f"[Fictional demo / {department}] {sample['title']}"
    identifier = 'PDF-' + hashlib.sha256(body).hexdigest()
    if not apply:
        return {'title': title, 'clauses': len(sample['clauses']), 'document': identifier}
    receipt = pdf_intake.ingest(body, title, date.fromisoformat(sample['issued']), origin='Clausework fictional training pack', reporting_unit=department, department=department)
    return {'department': department, **receipt}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Preview or add the three fictional department PDFs to this demo database.')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    for item in json.loads((ROOT / 'samples.json').read_text()):
        print(json.dumps(seed(item, args.apply)), flush=True)
