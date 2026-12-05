"""One-page cover letters using approved candidate facts.

Usage:
    python -I tools\\cover_letter.py <letters.json> [reportlab_lib_folder]

letters.json is a private list of objects with keys out, to, role, and paras; date is optional.
The candidate's private resume_content.json is loaded only when a letter is actually generated,
so --help works in a clean public clone without that private file.
"""
import argparse
import json
import os
from datetime import date


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('letters_json', help='Private JSON file containing approved letter facts')
    parser.add_argument('reportlab_lib_folder', nargs='?', default=os.environ.get('JOBPIPE_LIB', ''),
                        help='Optional library folder for the repository runtime')
    args = parser.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, 'resume_content.json'), encoding='utf-8') as f:
        candidate = json.load(f)
    with open(args.letters_json, encoding='utf-8') as f:
        letters = json.load(f)

    if args.reportlab_lib_folder:
        import sys
        sys.path.insert(0, args.reportlab_lib_folder)

    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm
    from pypdf import PdfReader

    pdfmetrics.registerFont(TTFont('Tahoma', r'C:\Windows\Fonts\tahoma.ttf'))
    pdfmetrics.registerFont(TTFont('TahomaBd', r'C:\Windows\Fonts\tahomabd.ttf'))
    body = ParagraphStyle('b', fontName='Tahoma', fontSize=12, leading=16.5, spaceAfter=8)
    name = ParagraphStyle('n', fontName='TahomaBd', fontSize=16, leading=20,
                          textColor=HexColor('#1F3864'))
    bold = ParagraphStyle('bb', parent=body, fontName='TahomaBd')
    d = date.today()
    today = f'{d.day} {d.strftime("%B %Y")}'

    for letter in letters:
        doc = SimpleDocTemplate(letter['out'], pagesize=A4, leftMargin=20 * mm,
                                rightMargin=20 * mm, topMargin=16 * mm, bottomMargin=14 * mm,
                                title='Cover Letter - ' + candidate['name'])
        story = [Paragraph(candidate['name'], name),
                 Paragraph(candidate['contact'], body),
                 Paragraph(letter.get('date', today), body),
                 Paragraph(letter['to'], body),
                 Paragraph('Application: ' + letter['role'], bold),
                 Paragraph('Dear Hiring Team,', body)]
        story += [Paragraph(p, body) for p in letter['paras']]
        story += [Paragraph('Yours sincerely,', body), Paragraph(candidate['name'], body)]
        doc.build(story)
        pages = len(PdfReader(letter['out']).pages)
        flag = 'OK' if pages == 1 else 'TOO LONG - shorten'
        print(f'{pages} page(s) {flag}: {letter["out"]}'.encode('ascii', 'replace').decode())


if __name__ == '__main__':
    main()
