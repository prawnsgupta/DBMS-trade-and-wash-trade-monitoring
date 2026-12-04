"""Builds the report in the RVCE DBMS mini-project format from docs/REPORT.md.

    python scripts/build_rvce_report.py "<template.docx>" "<output.docx>" ["<earlier report.docx for the acknowledgement>"]

The chapters follow the order of the college template (Introduction, SRS, ER, DFD, Schema and
Normalization, NoSQL, ..., Conclusion, References, Appendix). Content is taken from docs/REPORT.md,
so edit that file and re-run. Placeholders [[TOC]] and [[LOF]] are turned into Word fields by
scripts/finish_word.ps1, which also refreshes page numbers and exports the PDF.
"""
import copy
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_report import DOCS, render_markdown  # noqa: E402

TITLE = "Algorithmic Trading and Wash-Trade Surveillance Engine"
STUDENTS = [("Raghav Kumara Krishnan", "1RV24CS212"), ("Priyansh Gupta", "1RV24CS207"), ("Pratheeksha P Shetty", "1RV24CS205")]
GUIDE = "Dr. Pratibha D, Associate Professor, Department of CSE, RVCE"
YEAR = "2026 - 2027"

ABSTRACT = [
    "Market manipulation such as wash trading, self-trading and spoofing misleads investors about the real demand for a security. When surveillance rules live only in application code, a second write path, a crash between storing and checking, or concurrent requests can let a manipulative trade through, and the audit trail can be edited afterwards.",
    "Sentinel, the Algorithmic Trading and Wash-Trade Surveillance Engine, moves surveillance and enforcement into the database. PostgreSQL 18 holds ten tables. PL/pgSQL triggers lock and validate the account before every order, analyse every execution with window functions (LAG, LEAD and time-bounded RANGE frames) to detect self-trades, linked-entity wash trades and cancellation spikes, and run a recursive common table expression over the seller-to-buyer trade graph to find closed wash rings between accounts that claim to be unrelated. On a breach the same transaction raises an alert, restricts every account involved and cancels its open orders. Executions, alerts and rings cannot be altered, composite foreign keys keep each execution consistent with its orders, and database roles separate analysts from compliance officers.",
    "A MongoDB document store holds investigation case files and an audit event log synchronised from PostgreSQL, and a retrieval-augmented assistant, running on a local language model, answers analyst questions with citations from the schema, the rules and live alerts. A Next.js web application provides a simulator, alert review, rule configuration, a database browser, SQL and NoSQL consoles, a wash-ring view and the assistant. All decisions remain deterministic SQL rules; the language model only explains stored evidence. The system shows how keys, constraints, triggers, window functions, recursive queries, transactions and polyglot persistence together turn a DBMS into an active, auditable enforcement layer.",
]

PREAMBLE = {
    1: "This chapter introduces the problem of market manipulation, the database system built to counter it and the innovative component of the project, and then states the objectives and scope.",
    2: "This chapter specifies the software and hardware needed to build and run Sentinel, the functions each module must provide and the quality attributes the system must meet.",
    3: "The Entity Relationship (ER) diagram is the conceptual model of the database. It shows the real-world objects the system stores (entities), their properties (attributes) and how they are associated (relationships with cardinalities). Fig. 3.1 shows the ER diagram of Sentinel in Chen notation; the sections below describe each entity and relationship and how the model is mapped to tables.",
    4: "A Data Flow Diagram (DFD) shows how data moves between external entities, processes and data stores, without showing control logic. Level 0 treats the whole system as one process; Level 1 breaks it into its main processes; Level 2 expands the most important process further.",
    5: "The relational schema is the logical design obtained from the ER model: every entity becomes a table, every attribute a typed column and every relationship a foreign key. Normalization then checks each table against its functional dependencies so that no data is stored redundantly in a way that can become inconsistent. This chapter presents the schema diagram, the database objects built on it and the normalization of every table up to BCNF.",
    6: "Sentinel uses MongoDB alongside PostgreSQL. PostgreSQL remains the system of record that enforces every rule; MongoDB stores document-shaped copies of the data for investigation, where an analyst wants one alert together with its accounts, restrictions, ring and evidence. This chapter describes the collections, their documents and indexes, the queries run on them and how the two databases are integrated.",
    7: "This chapter describes the implementation: the overall architecture, how a trade flows through the system, the SQL query set used for testing, form validation and security, and the innovative components: graph-based wash-ring detection and the retrieval-augmented assistant.",
    8: "This chapter summarises what was achieved and outlines how the system can be extended.",
    9: "The following sources were referred to during the project.",
    10: "This appendix shows the pages of the running application. Each snapshot was taken while running the scenario described in its caption.",
}

SHOTS = [("console.png", "Console page: summary counters, scenario simulator and immutable execution ledger"),
         ("alerts.png", "Alerts page: triggered alerts with metric and threshold, and account restrictions"),
         ("rules.png", "Rules page: editing the window, threshold and enabled flag of each rule"),
         ("diagnostics.png", "Diagnostics page: schema, indexes, EXPLAIN ANALYZE and a blocked UPDATE on executions"),
         ("database.png", "Database browser: every table with its rows"),
         ("sql.png", "SQL console: a join query run inside a dry-run transaction"),
         ("nosql.png", "NoSQL console: MongoDB aggregation over the synced case files"),
         ("rings.png", "Wash rings page: the detected Harbor Point, Quill Street and Osprey Holdings ring"),
         ("assistant.png", "RAG assistant: answer with citations about currently restricted accounts")]


# ---------- assemble chapters from docs/REPORT.md ----------
def section(md: str, heading: str) -> str:
    """Body of the section whose heading starts with `heading`, up to the next heading of the same or higher level."""
    lines = md.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m and m.group(2).startswith(heading):
            level = len(m.group(1))
            body = []
            for nxt in lines[i + 1:]:
                n = re.match(r"^(#{1,6})\s", nxt)
                if n and len(n.group(1)) <= level:
                    break
                body.append(nxt)
            text = "\n".join(body).strip()
            text = re.sub(r"(?m)^---\s*$", "", text)
            text = re.sub(r"(?m)^#{4,6}\s", "### ", text)
            return text
    raise KeyError(heading)


def chapters(md: str) -> str:
    out = []

    def ch(n, title):
        out.append(f"# {n}. {title}\n\n{PREAMBLE[n]}\n")

    def sub(title, src, level=2):
        out.append(f"{'#' * level} {title}\n\n{section(md, src)}\n")

    ch(1, "Introduction")
    out.append(section(md, "1.1 Introduction") + "\n")
    lit = re.sub(r"(?m)^\*Check the exact bibliographic.*$", "", section(md, "1.2 Literature survey"))
    out.append(f"### Literature Survey\n\n{lit}\n")
    sub("Problem Statement", "1.3 Problem statement", 3)
    out.append("### Innovative Component\n\nExisting rules catch wash trades only when the link between accounts is declared (the same account or the same owner group). Sentinel adds **graph-based wash-ring detection inside the database**: every execution is treated as a seller-to-buyer edge, and a recursive SQL query run by a trigger finds closed loops of two to four accounts that span different owners and leave every member with almost no net position. The second innovation is a **retrieval-augmented AI assistant** whose retrieval runs inside PostgreSQL and whose language model runs locally. Both are described in Chapter 7.\n")
    sub("1.1 Objectives", "1.4 Objectives")
    sub("1.2 Scope", "1.5 Scope")

    ch(2, "Software Requirement Specification")
    sub("2.1 Software Requirements", "2.2 Software requirements")
    sub("2.2 Hardware Requirements", "2.1 Hardware requirements")
    sub("2.3 Functional Requirements", "2.3 Functional requirements")
    sub("2.4 Non-functional Requirements", "2.4 Non-functional requirements")

    ch(3, "Entity Relationship Diagram")
    sub("3.1 Entities and Attributes", "3.1 Entities and attributes")
    sub("3.2 Relationships and Cardinalities", "3.2 Relationships and cardinalities")
    sub("3.3 Mapping the ER Model to Relations", "3.3 ER-to-relational mapping")

    ch(4, "Data Flow Diagram")
    sub("4.1 DFD Level 0", "4.1 Level 0")
    sub("4.2 DFD Level 1", "4.2 Level 1")
    sub("4.3 DFD Level 2", "4.3 Level 2")

    ch(5, "Relational Schema and Normalization")
    sub("5.1 Relational Schema", "3.4 Relational schema")
    sub("5.2 Database Objects beyond Tables", "3.5 Database objects beyond tables")
    sub("5.3 Functional Dependencies and Normal Forms", "5.1 Functional dependencies")
    sub("5.4 Normalization Step by Step", "5.2 Step by step")
    sub("5.5 Decomposition of executions to BCNF", "5.3 Decomposition of executions")
    sub("5.6 Controlled Denormalization", "5.4 Why the physical table")
    sub("5.7 Array Columns and 1NF", "5.5 Array columns and 1NF")

    ch(6, "NoSQL")
    sub("6.1 Data Description", "6.2 NoSQL design")
    sub("6.2 NoSQL Queries", "6.3 NoSQL query set")
    sub("6.3 SQL and NoSQL Compared", "6.4 SQL vs NoSQL")
    sub("6.4 Integration of SQL and NoSQL", "8.3 Integration between SQL and NoSQL")

    ch(7, "Implementation and Innovation")
    out.append("## 7.1 System Architecture\n\nFig. 7.1 shows the layers of the system and how they connect.\n\n"
               "![System architecture: Next.js application, PostgreSQL, MongoDB and the local LLM](diagrams/architecture.png)\n\n"
               + section(md, "8.1 Architecture") + "\n")
    sub("7.2 Life of a Wash Trade", "8.2 Life of a wash trade")
    sub("7.3 SQL Query Set", "6.1 SQL query set")
    sub("7.4 Forms and Validation", "7.1 Forms and user interface")
    sub("7.5 Security", "7.2 Security measures")
    sub("7.6 Innovation: Graph-Based Wash-Ring Detection", "9.1 The innovation")
    rel = section(md, "9.2 Rubric mapping").replace("Rubric item", "Aspect")
    rel = re.sub(r"\*\*(Societal concern|Recent trends|Automation|Presentation) \(\d+\)\*\*", r"**\1**", rel)
    rel = "\n".join(l for l in rel.splitlines() if "Presentation" not in l)
    out.append(f"## 7.7 Societal Relevance, Recent Trends and Automation\n\n{rel}\n")
    sub("7.8 Retrieval-Augmented Assistant", "9.3 RAG assistant")

    ch(8, "Conclusion")
    out.append(section(md, "10. Conclusion") + "\n")
    ch(9, "References")
    out.append(section(md, "11. References") + "\n")
    ch(10, "Appendix: Snapshots")
    for f, cap in SHOTS:
        if (DOCS / "screens" / f).exists():
            out.append(f"![{cap}](screens/{f})\n")
    return "\n".join(out)


# ---------- template handling ----------
def ptext(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def set_para(p, text):
    runs = p.runs
    keep = copy.deepcopy(runs[0]._r.find(qn("w:rPr"))) if runs and runs[0]._r.find(qn("w:rPr")) is not None else None
    for el in list(p._p):
        if el.tag in (qn("w:r"), qn("w:hyperlink")):
            p._p.remove(el)
    r = p.add_run()
    if keep is not None:
        r._r.insert(0, keep)
    r.text = text


def ensure_style(doc, name, size, bold=True, italic=False, align=None):
    try:
        st = doc.styles[name]
    except KeyError:
        st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        st.base_style = doc.styles["Normal"]
    st.font.name = "Times New Roman"; st.font.size = Pt(size); st.font.bold = bold; st.font.italic = italic
    st.font.color.rgb = RGBColor(0, 0, 0)
    rpr = st.element.get_or_add_rPr(); fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = rpr.makeelement(qn("w:rFonts"), {}); rpr.append(fonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(a), "Times New Roman")
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        fonts.attrib.pop(qn(a), None)
    ppr = st.element.find(qn("w:pPr"))
    if ppr is not None:  # the template numbers its headings itself; ours already carry numbers
        for num in ppr.findall(qn("w:numPr")):
            ppr.remove(num)
    st.paragraph_format.space_before = Pt(12); st.paragraph_format.space_after = Pt(6)
    if align is not None:
        st.paragraph_format.alignment = align
    return st


def body_paragraph(doc, anchor, text, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    r = p.add_run(text); r.font.name = "Times New Roman"; r.font.size = Pt(12)
    p.alignment = align; p.paragraph_format.line_spacing = 1.5; p.paragraph_format.space_after = Pt(6)
    anchor._p.addnext(p._p)
    return p


def main(template, output, earlier=None):
    md = (DOCS / "REPORT.md").read_text(encoding="utf-8")
    md = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", lambda m: m.group(0) if (DOCS / m.group(2)).exists() else "", md)
    doc = Document(template)
    paras = doc.paragraphs
    find = lambda text: next(p for p in paras if p.text.strip().startswith(text))

    # cover page and certificate
    for p in paras:
        if re.fullmatch(r"\s*(<[^>]*>\s*)+", p.text):  # formatting hints such as <Font Size 14>
            p._p.getparent().remove(p._p)
    paras = doc.paragraphs
    set_para(find("TITLE OF THE PROJECT"), TITLE.upper())
    set_para(find("NAME OF THE CANDIDATE"), "\n".join(f"{n:<28}{u}" for n, u in STUDENTS))
    set_para(find("Guide name1"), GUIDE)
    set_para(find("Academic Year"), f"Academic Year {YEAR}")
    names = ", ".join(f"{n} ({u})" for n, u in STUDENTS[:-1]) + f" and {STUDENTS[-1][0]} ({STUDENTS[-1][1]})"
    cert = find("Certified that the project work")
    set_para(cert, cert.text.replace("<title>", TITLE).replace("<names> (<reg nos>)", names)
             .replace("during the academic year 2024-2025", "during the academic year " + YEAR.replace(" ", "")))

    # empty filler lines push the certificate and acknowledgement onto extra pages: use page breaks instead
    body_els = list(doc.element.body)
    def drop_empty(a, b):
        for el in body_els[body_els.index(a._p) + 1: body_els.index(b._p)]:
            if el.tag == qn("w:p") and not ptext(el).strip() and not el.findall(".//" + qn("a:blip")):
                el.getparent().remove(el)
    cert_head = [p for p in paras if p.text.strip().startswith("RV COLLEGE OF ENGINEERING")][1]
    drop_empty(find("Academic Year"), cert_head)
    cert_head.paragraph_format.page_break_before = True
    last_examiner = [p for p in paras if p.text.strip() == "2"][-1]
    drop_empty(last_examiner, find("Acknowledgement"))
    # drop the filler lines, the sample table of contents and the instructions; front-matter pages get page breaks
    body = doc.element.body
    heads = {k: find(k) for k in ("Acknowledgement", "Abstract", "Table of Contents", "List of Figures")}
    order = [heads[k]._p for k in ("Acknowledgement", "Abstract", "Table of Contents", "List of Figures")]
    started, cur = False, None
    for el in list(body):
        if el in order:
            started, cur = True, el
            continue
        if started and el.tag != qn("w:sectPr"):
            body.remove(el)
    for h in heads.values():
        h.paragraph_format.page_break_before = True
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # acknowledgement (from the earlier report, if given) and abstract
    ack = []
    if earlier and Path(earlier).exists():
        old = Document(earlier).paragraphs
        i = next(k for k, p in enumerate(old) if p.text.strip() == "Acknowledgement")
        for p in old[i + 1:]:
            if p.text.strip() == "Abstract":
                break
            if p.text.strip():
                ack.append(p.text.strip().replace("Associtate", "Associate"))
    anchor = heads["Acknowledgement"]
    for t in ack:
        is_name = any(t.startswith(n) for n, _ in STUDENTS)
        anchor = body_paragraph(doc, anchor, t, WD_ALIGN_PARAGRAPH.RIGHT if is_name else WD_ALIGN_PARAGRAPH.JUSTIFY)
    anchor = heads["Abstract"]
    for t in ABSTRACT:
        anchor = body_paragraph(doc, anchor, t)
    body_paragraph(doc, heads["Table of Contents"], "[[TOC]]", WD_ALIGN_PARAGRAPH.LEFT)
    body_paragraph(doc, heads["List of Figures"], "[[LOF]]", WD_ALIGN_PARAGRAPH.LEFT)

    # chapters
    ensure_style(doc, "Heading 1", 16)
    ensure_style(doc, "Heading 2", 14)
    ensure_style(doc, "Heading 3", 12)
    for lst in ("List Bullet", "List Number"):
        try:
            doc.styles[lst]
        except KeyError:
            doc.styles.add_style(lst, WD_STYLE_TYPE.PARAGRAPH).base_style = doc.styles["List Paragraph"]
    cap_style = ensure_style(doc, "Figure Caption", 11, bold=False, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    start = len(doc.paragraphs)
    counter = {"ch": 0, "fig": 0}

    def caption(alt):
        counter["fig"] += 1
        return f"Fig. {counter['ch']}.{counter['fig']}: {alt}"

    text = chapters(md)
    # render chapter by chapter so figure numbers restart in each chapter
    for n, part in enumerate(re.split(r"(?m)^(?=# \d+\. )", text)):
        if not part.strip():
            continue
        counter["ch"] = int(re.match(r"# (\d+)\.", part).group(1)); counter["fig"] = 0
        render_markdown(doc, part, img_width=15.5, fig_caption=caption, caption_style=cap_style)

    # the template has no list styles with numbering, so write the bullet or number into the text
    number = 0
    for p in doc.paragraphs[start:]:
        name = p.style.name
        if name in ("List Bullet", "List Number"):
            number = number + 1 if name == "List Number" else 0
            mark = f"{number}. " if name == "List Number" else "• "
            if p.runs:
                p.runs[0].text = mark + p.runs[0].text
            p.paragraph_format.left_indent = Cm(1.6 if p.paragraph_format.left_indent else 0.8)
            p.paragraph_format.first_line_indent = Cm(-0.5)
        elif p.text.strip():
            number = 0
    for p in doc.paragraphs[start:]:
        name = p.style.name
        if name == "Heading 1":
            p.paragraph_format.page_break_before = True
            continue
        if name.startswith("Heading") or name == "Caption":
            continue
        code = any(r.font.name == "Consolas" for r in p.runs) and len(p.runs) == 1
        for r in p.runs:
            if r.font.name != "Consolas":
                r.font.name = "Times New Roman"
                r.font.size = Pt(12)
        if not code and not p._p.findall(".//" + qn("a:blip")):
            p.paragraph_format.line_spacing = 1.5
            if p.alignment is None:
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for t in doc.tables[0:]:
        for row in t.rows:
            for c in row.cells:
                for p in c.paragraphs:
                    p.paragraph_format.line_spacing = 1.0
                    for r in p.runs:
                        if r.font.name != "Consolas":
                            r.font.name = "Times New Roman"; r.font.size = Pt(10.5)
    doc.save(output)
    print("DOCX:", output)


if __name__ == "__main__":
    main(*sys.argv[1:4])
