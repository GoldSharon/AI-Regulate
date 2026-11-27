"""Explicit fetch: python -m public_demo.download [RBI-DEMO-1 ...]."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from .sources import DOCUMENTS, cache_path, source, validate_pdf


def download(document):
    record = source(document)
    target = cache_path(document)
    if target.exists():
        validate_pdf(document, target.read_bytes())
        return target
    errors = []
    for url in filter(None, (record['pdf_url'], record.get('alternate_pdf_url'))):
        try:
            with urlopen(url, timeout=30) as response:
                data = response.read(record['bytes'] + 1)
            validate_pdf(document, data)
            break
        except (OSError, ValueError) as exc:
            errors.append(f'{url}: {exc}')
    else:
        raise ValueError('No verified download: ' + '; '.join(errors))
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        candidate = Path(temp) / target.name
        candidate.write_bytes(data)
        candidate.chmod(0o644)
        candidate.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('documents', nargs='*', metavar='DOCUMENT', help=', '.join(DOCUMENTS) + ' (default: all)')
    args = parser.parse_args()
    try:
        for document in args.documents or DOCUMENTS:
            path = download(document)
            print(f"{document}  {source(document)['sha256']}  {path}")
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))


if __name__ == '__main__':
    main()
