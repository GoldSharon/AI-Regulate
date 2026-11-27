import json
import re
import resource
import sys
from io import BytesIO


def read(body):
    from pypdf import PdfReader
    reader = PdfReader(BytesIO(body), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 40:
        raise ValueError('Unsupported document')
    result = []
    for page_number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ''
        if not text.strip() or len(text) > 40000:
            raise ValueError('Unsupported page')
        blocks = re.split(r'\n\s*\n|\n(?=\s*(?:\d+(?:\.\d+)*[.)]|\([a-z0-9]+\))\s)', text)
        for block in blocks:
            passage = ' '.join(block.split())
            if not passage:
                continue
            if len(passage) > 8000 or len(result) >= 120:
                raise ValueError('Source unit limit exceeded')
            heading = re.match(r'^(\d+(?:\.\d+)*[.)]|\([a-z0-9]+\))\s',passage)
            locator = f'PDF p. {page_number}, passage {len(result)+1}'
            result.append({'locator':locator + (f' · {heading[1]}' if heading else ''), 'text':passage})
    return result


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    print(json.dumps(read(sys.stdin.buffer.read())))
