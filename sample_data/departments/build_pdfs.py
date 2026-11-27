import json
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parent


def write(sample, directory=ROOT):
    pdf = Canvas(str(directory / sample['file']), pagesize=A4, invariant=True)
    width, height = A4
    pdf.setTitle('Fictional demo | ' + sample['title'])
    pdf.setAuthor('Clausework training desk')
    pdf.setFillColor(HexColor('#174a58'))
    pdf.rect(0, height - 12, width, 12, fill=1, stroke=0)
    pdf.setFont('Helvetica-Bold', 11)
    pdf.drawString(54, height - 64, 'CLAUSEWORK  /  FICTIONAL TRAINING CIRCULAR')
    pdf.setFillColor(HexColor('#172d3b'))
    pdf.setFont('Helvetica-Bold', 25)
    pdf.drawString(54, height - 115, sample['title'])
    pdf.setFont('Helvetica', 11)
    pdf.drawString(54, height - 142, sample['department'] + ' desk   |   Exercise date: ' + sample['issued'])
    pdf.drawString(54, height - 174, 'Sample data only. Not issued by a regulator. Not a legal requirement.')
    cursor = height - 212
    for paragraph in [sample['intro'], *(f'{index}. {text}' for index, text in enumerate(sample['clauses'], 1))]:
        block = pdf.beginText(54, cursor)
        block.setFont('Helvetica', 12)
        block.setLeading(18)
        lines = simpleSplit(paragraph, 'Helvetica', 12, width - 108)
        for line in lines:
            block.textLine(line)
        pdf.drawText(block)
        cursor -= len(lines) * 18 + 25
    pdf.showPage()
    pdf.save()


if __name__ == '__main__':
    for directory in (ROOT, ROOT.parent / 'version-demo'):
        for record in json.loads((directory / 'samples.json').read_text()):
            write(record, directory)
