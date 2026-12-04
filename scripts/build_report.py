"""Builds docs/REPORT.pdf (via headless Edge or Chrome) and docs/REPORT.docx from docs/REPORT.md.

    python scripts/build_report.py
"""
import re
import subprocess
import sys
from pathlib import Path

import markdown
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SRC = DOCS / "REPORT.md"
BROWSERS = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
]

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: 'Times New Roman', serif; font-size: 11.5pt; line-height: 1.45; color: #111; }
h1 { font-size: 20pt; border-bottom: 2px solid #222; padding-bottom: 4px; margin-top: 26px; page-break-before: always; }
h1:first-of-type { page-break-before: avoid; }
h2 { font-size: 15pt; margin-top: 22px; border-bottom: 1px solid #999; padding-bottom: 2px; }
h3 { font-size: 12.5pt; margin-top: 16px; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 14px; font-size: 9.8pt; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th, td { border: 1px solid #777; padding: 4px 6px; vertical-align: top; text-align: left; }
th { background: #e8ecf4; }
code { font-family: Consolas, monospace; font-size: 9.5pt; background: #f2f2f2; padding: 0 2px; }
pre { background: #f5f5f5; border: 1px solid #ccc; padding: 8px 10px; font-size: 8.8pt; line-height: 1.35; white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
blockquote { border-left: 4px solid #3b5bdb; margin: 10px 0; padding: 4px 12px; background: #f1f4ff; }
img { max-width: 100%; display: block; margin: 10px auto; border: 1px solid #ddd; page-break-inside: avoid; }
td img { margin: 2px auto; }
.cover { text-align: center; padding-top: 120px; page-break-after: always; }
.cover h1 { border: none; font-size: 30pt; page-break-before: avoid; }
.cover p { font-size: 13pt; }
hr { border: none; border-top: 1px solid #bbb; }
"""

COVER = """<div class="cover">
<p>Department of Computer Science and Engineering<br>R. V. College of Engineering, Bengaluru</p>
<p style="margin-top:50px">Database Management Systems Lab (CD252IA)</p>
<h1>SENTINEL</h1>
<p style="font-size:16pt">Trade and Wash-Trade Surveillance Engine</p>
<p style="margin-top:40px">PostgreSQL · MongoDB · Retrieval-Augmented Generation</p>
<p style="margin-top:90px">Submitted by: ______________________ &nbsp; USN: ______________</p>
<p>Under the guidance of: ______________________</p>
</div>"""


def missing_images_removed(text: str) -> str:
    """Drops image references whose file does not exist yet, so the build never shows broken images."""
    def keep(m):
        return m.group(0) if (DOCS / m.group(2)).exists() else ""
    return re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", keep, text)


def build_pdf(md_text: str):
    body = markdown.markdown(md_text, extensions=["tables", "fenced_code", "sane_lists"])
    html = f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Sentinel Report</title><style>{CSS}</style></head><body>{COVER}{body}</body></html>"
    html_path = DOCS / "REPORT.html"
    html_path.write_text(html, encoding="utf-8")
    browser = next((b for b in BROWSERS if b.exists()), None)
    if not browser:
        print("No Edge/Chrome found: open docs/REPORT.html and print to PDF.")
        return
    pdf = DOCS / "REPORT.pdf"
    # A separate profile keeps this from attaching to a browser window that is already open.
    profile = Path(__import__("tempfile").gettempdir()) / "sentinel-report-browser"
    subprocess.run([str(browser), "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={profile}",
                    f"--print-to-pdf={pdf}", html_path.as_uri()], check=True, timeout=180,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("PDF :", pdf)


# ---------- DOCX ----------
INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def add_inline(paragraph, text, size=None, bold=False):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2]); run.bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1]); run.font.name = "Consolas"; run.font.size = Pt(9.5)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            run = paragraph.add_run(part[1:-1]); run.italic = True
        else:
            run = paragraph.add_run(part)
        if bold:
            run.bold = True
        if size and run.font.size is None:
            run.font.size = size


def shade(cell, color="E8ECF4"):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def add_image(container, rel, width_cm):
    path = DOCS / rel
    if path.exists() and path.suffix.lower() in (".png", ".jpg", ".jpeg"):
        container.add_run().add_picture(str(path), width=Cm(width_cm))
        return True
    return False


def render_markdown(doc, md_text, img_width=16.5, fig_caption=None, caption_style=None):
    """Appends Markdown (headings, tables, code, lists, images) to a python-docx document."""
    lines = md_text.splitlines()
    i, first_h1 = 0, True
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i]); i += 1
            p = doc.add_paragraph(); p.paragraph_format.left_indent = Cm(0.4)
            run = p.add_run("\n".join(block)); run.font.name = "Consolas"; run.font.size = Pt(8.5)
            i += 1; continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            header = cells(s); rows = []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(cells(lines[i])); i += 1
            table = doc.add_table(rows=1 + len(rows), cols=len(header)); table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for c, text in enumerate(header):
                cell = table.rows[0].cells[c]; cell.text = ""; add_inline(cell.paragraphs[0], text, Pt(9.5), bold=True); shade(cell)
            for r_i, row in enumerate(rows, start=1):
                for c in range(len(header)):
                    text = row[c] if c < len(row) else ""
                    cell = table.rows[r_i].cells[c]; cell.text = ""
                    img = re.fullmatch(r"!\[[^\]]*\]\(([^)]+)\)", text)
                    if not (img and add_image(cell.paragraphs[0], img.group(1), 7.8)):
                        add_inline(cell.paragraphs[0], text, Pt(9.5))
            doc.add_paragraph(); continue
        img = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", s)
        if img:
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if add_image(p, img.group(2), img_width):
                cap = doc.add_paragraph(fig_caption(img.group(1)) if fig_caption else img.group(1))
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if caption_style:
                    cap.style = caption_style
                cap.runs[0].italic = True; cap.runs[0].font.size = Pt(9.5)
            i += 1; continue
        heading = re.match(r"^(#{1,4})\s+(.*)", s)
        if heading:
            level = len(heading.group(1))
            if level == 1 and not first_h1:
                doc.add_page_break()
            first_h1 = False
            h = doc.add_heading(level=min(level, 3)); add_inline(h, heading.group(2))
            for run in h.runs:
                run.font.color.rgb = RGBColor(0x11, 0x11, 0x11)
            i += 1; continue
        if s in ("---", ""):
            i += 1; continue
        if s.startswith(">"):
            p = doc.add_paragraph(); p.paragraph_format.left_indent = Cm(0.6)
            add_inline(p, s.lstrip("> ").strip()); i += 1; continue
        bullet = re.match(r"^(\s*)[-*]\s+(.*)", line)
        number = re.match(r"^(\s*)\d+\.\s+(.*)", line)
        if bullet or number:
            m = bullet or number
            p = doc.add_paragraph(style="List Bullet" if bullet else "List Number")
            if m.group(1):
                p.paragraph_format.left_indent = Cm(1.6)
            add_inline(p, m.group(2)); i += 1; continue
        para = [s]; i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||```|>|\s*[-*]\s|\s*\d+\.\s|!\[)", lines[i]):
            para.append(lines[i].strip()); i += 1
        add_inline(doc.add_paragraph(), " ".join(para))


def build_docx(md_text: str):
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(2.0))
    normal = doc.styles["Normal"]; normal.font.name = "Times New Roman"; normal.font.size = Pt(11.5)

    for line in ["Department of Computer Science and Engineering", "R. V. College of Engineering, Bengaluru", "",
                 "Database Management Systems Lab (CD252IA)", ""]:
        p = doc.add_paragraph(line); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run("SENTINEL"); r.bold = True; r.font.size = Pt(32)
    for line in ["Trade and Wash-Trade Surveillance Engine", "PostgreSQL · MongoDB · Retrieval-Augmented Generation", "", "",
                 "Submitted by: ______________________   USN: ______________", "Under the guidance of: ______________________"]:
        p = doc.add_paragraph(line); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_page_break()

    render_markdown(doc, md_text)

    out = DOCS / "REPORT.docx"
    doc.save(out)
    print("DOCX:", out)


if __name__ == "__main__":
    text = missing_images_removed(SRC.read_text(encoding="utf-8"))
    build_docx(text)
    build_pdf(text)
    sys.exit(0)
