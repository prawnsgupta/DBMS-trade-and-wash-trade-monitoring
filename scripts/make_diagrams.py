"""Generates the report diagrams as SVG in docs/diagrams/ (then rendered to PNG by Edge).

    python scripts/make_diagrams.py
"""
import math
import os
from html import escape

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'diagrams')
os.makedirs(OUT, exist_ok=True)

FONT = "font-family:'Segoe UI',Arial,Helvetica,sans-serif"
INK = '#1f2937'
LINE = '#374151'


class Svg:
    def __init__(self, w, h, title=None):
        self.w, self.h, self.parts = w, h, []
        self.labels = []  # drawn last so they sit on top of lines
        if title:
            self.text(w / 2, 36, title, size=22, weight='700')

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size=15, weight='400', anchor='middle', color=INK, underline=False, italic=False):
        lines = s.split('\n')
        dy0 = -(len(lines) - 1) * size * 0.6
        for i, line in enumerate(lines):
            deco = ' text-decoration="underline"' if underline else ''
            style = f"{FONT};font-size:{size}px;font-weight:{weight}" + (';font-style:italic' if italic else '')
            self.add(f'<text x="{x:.1f}" y="{y + dy0 + i * size * 1.2:.1f}" text-anchor="{anchor}" dominant-baseline="middle" '
                     f'style="{style}" fill="{color}"{deco}>{escape(line)}</text>')

    def label(self, x, y, s, size=13, color='#111827', bg='white'):
        """Text with a white box behind it, drawn above lines."""
        lines = s.split('\n')
        w = max(len(l) for l in lines) * size * 0.56 + 10
        h = len(lines) * size * 1.2 + 4
        self.labels.append(f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{bg}" opacity="0.95" rx="3"/>')
        dy0 = -(len(lines) - 1) * size * 0.6
        for i, line in enumerate(lines):
            self.labels.append(f'<text x="{x:.1f}" y="{y + dy0 + i * size * 1.2:.1f}" text-anchor="middle" dominant-baseline="middle" '
                               f'style="{FONT};font-size:{size}px" fill="{color}">{escape(line)}</text>')

    def line(self, pts, arrow=False, width=1.6, dash=None, color=LINE):
        d = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
        extra = ' marker-end="url(#arrow)"' if arrow else ''
        if dash:
            extra += f' stroke-dasharray="{dash}"'
        self.add(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}"{extra}/>')

    def render(self, name):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
               f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="9.5" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">'
               f'<path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker></defs>'
               f'<rect width="100%" height="100%" fill="white"/>' + ''.join(self.parts) + ''.join(self.labels) + '</svg>')
        with open(os.path.join(OUT, name + '.svg'), 'w', encoding='utf-8') as f:
            f.write(svg)
        print('wrote', name, self.w, self.h)


# ---------- shapes with boundary points ----------
class Shape:
    def edge(self, tx, ty):
        raise NotImplementedError


class Rect(Shape):
    def __init__(self, cx, cy, w, h):
        self.cx, self.cy, self.w, self.h = cx, cy, w, h

    def edge(self, tx, ty):
        dx, dy = tx - self.cx, ty - self.cy
        if dx == 0 and dy == 0:
            return self.cx, self.cy
        sx = (self.w / 2) / abs(dx) if dx else math.inf
        sy = (self.h / 2) / abs(dy) if dy else math.inf
        s = min(sx, sy)
        return self.cx + dx * s, self.cy + dy * s


class Ellipse(Shape):
    def __init__(self, cx, cy, rx, ry):
        self.cx, self.cy, self.rx, self.ry = cx, cy, rx, ry

    def edge(self, tx, ty):
        dx, dy = tx - self.cx, ty - self.cy
        if dx == 0 and dy == 0:
            return self.cx, self.cy
        s = 1 / math.sqrt((dx / self.rx) ** 2 + (dy / self.ry) ** 2)
        return self.cx + dx * s, self.cy + dy * s


class Diamond(Shape):
    def __init__(self, cx, cy, w, h):
        self.cx, self.cy, self.w, self.h = cx, cy, w, h

    def edge(self, tx, ty):
        dx, dy = tx - self.cx, ty - self.cy
        if dx == 0 and dy == 0:
            return self.cx, self.cy
        s = 1 / (abs(dx) / (self.w / 2) + abs(dy) / (self.h / 2))
        return self.cx + dx * s, self.cy + dy * s


def connect(svg, a, b, arrow=False, label=None, label_at=0.5, via=None, dash=None, lsize=13):
    """Line from shape a to shape b, optionally through waypoints."""
    pts_mid = via or []
    first = pts_mid[0] if pts_mid else (b.cx, b.cy)
    last = pts_mid[-1] if pts_mid else (a.cx, a.cy)
    p1 = a.edge(*first)
    p2 = b.edge(*last)
    pts = [p1, *pts_mid, p2]
    svg.line(pts, arrow=arrow, dash=dash)
    if label:
        # place label along total length
        segs = list(zip(pts, pts[1:]))
        lens = [math.dist(p, q) for p, q in segs]
        target = sum(lens) * label_at
        for (p, q), L in zip(segs, lens):
            if target <= L or (p, q) == segs[-1]:
                t = target / L if L else 0
                svg.label(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, label, size=lsize)
                break
            target -= L
    return pts


# ---------- ER diagram (Chen notation) ----------
def er_diagram():
    s = Svg(2000, 1420, 'Sentinel – ER diagram (Chen notation)')
    ENT_FILL, REL_FILL, ATT_FILL = '#dbeafe', '#fef3c7', '#ffffff'

    def entity(name, cx, cy, w=230, h=58):
        s.add(f'<rect x="{cx - w / 2}" y="{cy - h / 2}" width="{w}" height="{h}" fill="{ENT_FILL}" stroke="{INK}" stroke-width="2"/>')
        s.text(cx, cy, name, size=16, weight='700')
        return Rect(cx, cy, w, h)

    def rel(name, cx, cy, w=150, h=74):
        s.add(f'<polygon points="{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}" fill="{REL_FILL}" stroke="{INK}" stroke-width="2"/>')
        s.text(cx, cy, name, size=13, weight='700')
        return Diamond(cx, cy, w, h)

    def attr(owner, name, cx, cy, pk=False, rx=None):
        rx = rx or max(52, len(name) * 4.6 + 16)
        ry = 19
        e = Ellipse(cx, cy, rx, ry)
        connect(s, owner, e)
        s.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{ATT_FILL}" stroke="{INK}" stroke-width="1.4"/>')
        s.text(cx, cy, name, size=13, underline=pk, weight='700' if pk else '400')
        return e

    def card(x, y, t):
        s.label(x, y, t, size=15, color='#b91c1c')

    # entities
    ACC = entity('ACCOUNT', 700, 650)
    ORD = entity('ORDER', 700, 1060)
    INS = entity('INSTRUMENT', 230, 1060)
    EXE = entity('EXECUTION', 1170, 1060)
    RUL = entity('SURVEILLANCE_RULE', 1170, 230, w=260)
    ALR = entity('TRADE_ALERT', 1170, 650)
    RES = entity('ACCOUNT_RESTRICTION', 700, 260, w=270)
    RNG = entity('WASH_RING', 1640, 650)

    # relationships (draw lines first so shapes cover them)
    def link(ent, r, c, cpos):
        connect(s, ent, r)
        card(*cpos, c)

    PL = Diamond(700, 855, 150, 74)
    FO = Diamond(465, 1060, 130, 70)
    BF = Diamond(935, 995, 150, 70)
    SF = Diamond(935, 1125, 150, 70)
    GE = Diamond(1170, 440, 160, 74)
    FL = Diamond(935, 585, 130, 70)
    RE = Diamond(935, 715, 140, 70)
    CA = Diamond(935, 440, 130, 70)
    SU = Diamond(700, 455, 160, 74)
    EV = Diamond(1405, 650, 170, 74)
    ME = Diamond(1405, 900, 150, 74)
    TI = Diamond(700, 1330, 150, 70)

    for a, b in [(ACC, PL), (PL, ORD), (INS, FO), (FO, ORD), (ORD, BF), (BF, EXE), (ORD, SF), (SF, EXE),
                 (RUL, GE), (GE, ALR), (ACC, FL), (FL, ALR), (ACC, RE), (RE, ALR), (ALR, CA), (CA, RES),
                 (ACC, SU), (SU, RES), (ALR, EV), (EV, RNG)]:
        connect(s, a, b)
    connect(s, RNG, ME, via=[(1640, 900)])
    connect(s, ME, ACC, via=[(800, 900), (800, 679)])
    connect(s, INS, TI, via=[(230, 1330)])
    connect(s, TI, EXE, via=[(1170, 1330)])

    for r, n in [(PL, 'PLACES'), (FO, 'FOR'), (BF, 'BUY_FILL'), (SF, 'SELL_FILL'), (GE, 'GENERATES'), (FL, 'FLAGS'),
                 (RE, 'RELATES'), (CA, 'CAUSES'), (SU, 'SUBJECT_OF'), (EV, 'EVIDENCED_BY'), (ME, 'MEMBER_OF'), (TI, 'TRADED_IN')]:
        rel(n, r.cx, r.cy, r.w, r.h)

    # cardinalities
    card(718, 712, '1'); card(718, 1012, 'N')
    card(390, 1042, '1'); card(565, 1042, 'N')
    card(835, 1010, '1'); card(1035, 1012, 'N')
    card(835, 1112, '1'); card(1035, 1110, 'N')
    card(1188, 290, '1'); card(1188, 600, 'N')
    card(835, 610, '1'); card(1035, 600, 'N')
    card(828, 700, '0..1'); card(1035, 700, 'N')
    card(1060, 560, '1'); card(815, 330, 'N')
    card(718, 395, 'N'); card(718, 600, '1')
    card(1300, 633, '1'); card(1510, 633, '1')
    card(1658, 760, 'M'); card(818, 740, 'N')
    card(250, 1250, '1'); card(1188, 1250, 'N')

    # attributes
    for n, x, y, pk in [('account_id', 420, 560, True), ('trader_name', 410, 615, False), ('entity_group', 410, 670, False),
                        ('status', 430, 725, False), ('created_at', 470, 780, False)]:
        attr(ACC, n, x, y, pk)
    for n, x, y, pk in [('order_id', 450, 1200, True), ('created_at', 565, 1240, False), ('side', 680, 1200, False),
                        ('price', 785, 1240, False), ('quantity', 905, 1240, False), ('status', 1030, 1295, False)]:
        attr(ORD, n, x, y, pk)
    for n, x, y, pk in [('symbol', 90, 960, True), ('tick_size', 90, 1020, False), ('lot_size', 90, 1110, False),
                        ('is_active', 100, 1170, False)]:
        attr(INS, n, x, y, pk)
    for n, x, y, pk in [('execution_id', 1400, 1010, True), ('price', 1400, 1065, False), ('quantity', 1400, 1120, False),
                        ('executed_at', 1395, 1175, False)]:
        attr(EXE, n, x, y, pk)
    for n, x, y, pk in [('rule_id', 1430, 125, True), ('rule_code', 1470, 180, False), ('description', 1480, 235, False),
                        ('window_seconds', 1480, 290, False), ('threshold_value', 1470, 345, False), ('is_enabled', 1040, 110, False),
                        ('updated_at', 960, 205, False)]:
        attr(RUL, n, x, y, pk)
    for n, x, y, pk in [('alert_id', 1080, 815, True), ('metric_value', 1310, 815, False), ('threshold_value', 1478, 815, False),
                        ('status', 1185, 815, False), ('resolution_note', 1450, 580, False), ('created_at', 958, 815, False),
                        ('resolved_at', 1290, 560, False)]:
        attr(ALR, n, x, y, pk)
    for n, x, y, pk in [('restriction_id', 420, 160, True), ('reason', 410, 215, False), ('is_active', 410, 270, False),
                        ('created_at', 420, 325, False), ('lifted_at', 700, 135, False), ('lift_note', 870, 160, False)]:
        attr(RES, n, x, y, pk)
    for n, x, y, pk in [('ring_id', 1850, 545, True), ('symbol', 1870, 600, False), ('ring_volume', 1870, 655, False),
                        ('max_net_ratio', 1865, 710, False), ('window_seconds', 1855, 765, False), ('detected_at', 1640, 545, False)]:
        attr(RNG, n, x, y, pk)
    attr(ME, 'position', 1560, 965)

    # entity boxes on top of attribute lines
    for e, n in [(ACC, 'ACCOUNT'), (ORD, 'ORDER'), (INS, 'INSTRUMENT'), (EXE, 'EXECUTION'), (RUL, 'SURVEILLANCE_RULE'),
                 (ALR, 'TRADE_ALERT'), (RES, 'ACCOUNT_RESTRICTION'), (RNG, 'WASH_RING')]:
        entity(n, e.cx, e.cy, e.w, e.h)

    # legend
    lx, ly = 1500, 1170
    s.add(f'<rect x="{lx}" y="{ly}" width="460" height="215" fill="#f9fafb" stroke="#d1d5db"/>')
    s.text(lx + 20, ly + 25, 'Legend', size=15, weight='700', anchor='start')
    s.add(f'<rect x="{lx + 20}" y="{ly + 45}" width="70" height="30" fill="{ENT_FILL}" stroke="{INK}"/>')
    s.text(lx + 105, ly + 60, 'Entity (table)', anchor='start', size=13)
    s.add(f'<polygon points="{lx + 55},{ly + 85} {lx + 90},{ly + 103} {lx + 55},{ly + 121} {lx + 20},{ly + 103}" fill="{REL_FILL}" stroke="{INK}"/>')
    s.text(lx + 105, ly + 103, 'Relationship', anchor='start', size=13)
    s.add(f'<ellipse cx="{lx + 55}" cy="{ly + 145}" rx="35" ry="15" fill="white" stroke="{INK}"/>')
    s.text(lx + 105, ly + 145, 'Attribute (underlined = primary key)', anchor='start', size=13)
    s.text(lx + 20, ly + 185, '1, N, M, 0..1 = cardinality (red)', anchor='start', size=13, color='#b91c1c')
    s.render('er-diagram')


# ---------- relational schema ----------
TABLES = {
    'accounts': [('account_id', 'PK'), ('trader_name', ''), ('entity_group', ''), ('status', ''), ('created_at', '')],
    'instruments': [('symbol', 'PK'), ('tick_size', ''), ('lot_size', ''), ('is_active', '')],
    'orders': [('order_id', 'PK'), ('account_id', 'FK'), ('symbol', 'FK'), ('side', ''), ('price', ''), ('quantity', ''), ('status', ''), ('created_at', '')],
    'executions': [('execution_id', 'PK'), ('symbol', 'FK'), ('buy_order_id', 'FK'), ('sell_order_id', 'FK'), ('buy_account_id', 'FK'),
                   ('sell_account_id', 'FK'), ('price', ''), ('quantity', ''), ('executed_at', '')],
    'surveillance_rules': [('rule_id', 'PK'), ('rule_code', 'UQ'), ('description', ''), ('window_seconds', ''), ('threshold_value', ''), ('is_enabled', ''), ('updated_at', '')],
    'trade_alerts': [('alert_id', 'PK'), ('rule_code', 'FK'), ('primary_account_id', 'FK'), ('related_account_id', 'FK'), ('symbol', 'FK'),
                     ('metric_value', ''), ('threshold_value', ''), ('status', ''), ('resolution_note', ''), ('created_at', ''), ('resolved_at', '')],
    'account_restrictions': [('restriction_id', 'PK'), ('account_id', 'FK'), ('source_alert_id', 'FK'), ('reason', ''), ('is_active', ''),
                             ('created_at', ''), ('lifted_at', ''), ('lift_note', '')],
    'wash_rings': [('ring_id', 'PK'), ('alert_id', 'FK,UQ'), ('symbol', 'FK'), ('members[]', ''), ('entity_groups[]', ''), ('ring_volume', ''),
                   ('max_net_ratio', ''), ('window_seconds', ''), ('detected_at', '')],
    'wash_ring_members': [('ring_id', 'PK,FK'), ('position', 'PK'), ('account_id', 'FK')],
    'rag_documents': [('doc_id', 'PK'), ('source_key', 'UQ'), ('source_type', ''), ('title', ''), ('content', ''), ('content_hash', ''),
                      ('embed_model', ''), ('embedding[]', ''), ('search_tsv', ''), ('updated_at', '')],
}


def relational_schema():
    s = Svg(1900, 1250, 'Sentinel – relational schema (PostgreSQL)')
    pos = {'accounts': (90, 470), 'instruments': (90, 900), 'orders': (520, 760), 'executions': (980, 790),
           'surveillance_rules': (1440, 80), 'trade_alerts': (520, 80), 'account_restrictions': (90, 80),
           'wash_rings': (1440, 380), 'wash_ring_members': (1440, 850), 'rag_documents': (1440, 80 - 10)}
    RW, RH, HH = 300, 26, 34
    boxes = {}
    pos['rag_documents'] = (1440, 900 + 160)
    pos['wash_ring_members'] = (1000, 1120 - 50)
    pos['rag_documents'] = (1440, 820)
    for t, (x, y) in pos.items():
        cols = TABLES[t]
        boxes[t] = (x, y, RW, HH + RH * len(cols))
    # foreign keys: (table, column) -> table
    fks = [('orders', 'account_id', 'accounts'), ('orders', 'symbol', 'instruments'),
           ('executions', 'buy_order_id', 'orders'), ('executions', 'sell_order_id', 'orders'),
           ('executions', 'buy_account_id', 'accounts'), ('executions', 'sell_account_id', 'accounts'), ('executions', 'symbol', 'instruments'),
           ('trade_alerts', 'rule_code', 'surveillance_rules', 'rule_code'), ('trade_alerts', 'primary_account_id', 'accounts'),
           ('trade_alerts', 'related_account_id', 'accounts'), ('trade_alerts', 'symbol', 'instruments'),
           ('account_restrictions', 'account_id', 'accounts'), ('account_restrictions', 'source_alert_id', 'trade_alerts'),
           ('wash_rings', 'alert_id', 'trade_alerts'), ('wash_rings', 'symbol', 'instruments'),
           ('wash_ring_members', 'ring_id', 'wash_rings'), ('wash_ring_members', 'account_id', 'accounts')]

    def row_y(t, col):
        x, y, w, h = boxes[t]
        names = [c for c, _ in TABLES[t]]
        return y + HH + RH * names.index(col) + RH / 2

    def pk_y(t):
        return boxes[t][1] + HH + RH / 2

    colors = ['#2563eb', '#059669', '#d97706', '#7c3aed', '#dc2626', '#0891b2', '#4b5563']
    for i, fk in enumerate(fks):
        t, col, target = fk[:3]
        x, y, w, h = boxes[t]
        tx, ty, tw, th = boxes[target]
        sy, ey = row_y(t, col), (row_y(target, fk[3]) if len(fk) > 3 else pk_y(target))
        c = colors[i % len(colors)]
        if tx + tw < x:   # target on the left
            sx, ex = x, tx + tw
            mid = (sx + ex) / 2 + (i % 4) * 8 - 12
        elif tx > x + w:  # target on the right
            sx, ex = x + w, tx
            mid = (sx + ex) / 2 + (i % 4) * 8 - 12
        else:             # same column: route on the right side
            sx, ex = x + w, tx + tw
            mid = max(sx, ex) + 25 + (i % 3) * 10
        s.add(f'<polyline points="{sx},{sy} {mid},{sy} {mid},{ey} {ex},{ey}" fill="none" stroke="{c}" stroke-width="1.5" '
              f'marker-end="url(#arrow)" opacity="0.85"/>')
    for t, (x, y, w, h) in boxes.items():
        s.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="white" stroke="{INK}" stroke-width="1.6" rx="4"/>')
        s.add(f'<rect x="{x}" y="{y}" width="{w}" height="{HH}" fill="#1e3a8a" rx="4"/>')
        s.text(x + w / 2, y + HH / 2, t, size=15, weight='700', color='white')
        for i, (c, k) in enumerate(TABLES[t]):
            ry = y + HH + RH * i
            if i % 2:
                s.add(f'<rect x="{x + 1}" y="{ry}" width="{w - 2}" height="{RH}" fill="#f3f4f6"/>')
            s.text(x + 12, ry + RH / 2, c, size=13, anchor='start', weight='700' if 'PK' in k else '400', underline='PK' in k)
            if k:
                s.text(x + w - 10, ry + RH / 2, k, size=11, anchor='end', color='#b45309' if 'FK' in k else '#1d4ed8', weight='700')
    s.text(950, 1225, 'PK = primary key (underlined)   FK = foreign key (arrow points to the referenced primary key)   UQ = unique', size=13, color='#4b5563')
    s.render('relational-schema')


# ---------- DFD helpers ----------
def dfd_process(s, cx, cy, num, name, r=72):
    s.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#e0f2fe" stroke="{INK}" stroke-width="2"/>')
    s.text(cx, cy - r * 0.42, num, size=14, weight='700')
    s.add(f'<line x1="{cx - r * 0.8}" y1="{cy - r * 0.22}" x2="{cx + r * 0.8}" y2="{cy - r * 0.22}" stroke="{INK}" stroke-width="1"/>')
    s.text(cx, cy + r * 0.18, name, size=13 if r < 100 else 16, weight='600')
    return Ellipse(cx, cy, r, r)


def dfd_external(s, cx, cy, name, w=200, h=64):
    s.add(f'<rect x="{cx - w / 2 + 6}" y="{cy - h / 2 + 6}" width="{w}" height="{h}" fill="#9ca3af"/>')
    s.add(f'<rect x="{cx - w / 2}" y="{cy - h / 2}" width="{w}" height="{h}" fill="#f3f4f6" stroke="{INK}" stroke-width="2"/>')
    s.text(cx, cy, name, size=14, weight='700')
    return Rect(cx, cy, w, h)


def dfd_store(s, cx, cy, code, name, w=210, h=44):
    x0, y0 = cx - w / 2, cy - h / 2
    s.add(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#fefce8" stroke="none"/>')
    s.add(f'<polyline points="{x0 + w},{y0} {x0},{y0} {x0},{y0 + h} {x0 + w},{y0 + h}" fill="none" stroke="{INK}" stroke-width="2"/>')
    s.add(f'<line x1="{x0 + 46}" y1="{y0}" x2="{x0 + 46}" y2="{y0 + h}" stroke="{INK}" stroke-width="1.5"/>')
    s.text(x0 + 23, cy, code, size=13, weight='700')
    s.text(x0 + 46 + (w - 46) / 2, cy, name, size=13)
    return Rect(cx, cy, w, h)


def flow(s, a, b, label=None, via=None, at=0.5, offset=0):
    """Directed flow; offset shifts the line sideways so two-way flows do not overlap."""
    if offset and not via:
        dx, dy = b.cx - a.cx, b.cy - a.cy
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L * offset, dx / L * offset
        ga = a.edge(a.cx + dx, a.cy + dy)
        gb = b.edge(b.cx - dx, b.cy - dy)
        p1 = (ga[0] + nx, ga[1] + ny)
        p2 = (gb[0] + nx, gb[1] + ny)
        s.line([p1, p2], arrow=True)
        if label:
            s.label(p1[0] + (p2[0] - p1[0]) * at, p1[1] + (p2[1] - p1[1]) * at, label, size=12)
        return
    connect(s, a, b, arrow=True, label=label, label_at=at, via=via, lsize=12)


def dfd_level0():
    s = Svg(1500, 900, 'DFD Level 0 – context diagram')
    P = Ellipse(750, 470, 150, 150)
    T = Rect(170, 230, 230, 70)
    C = Rect(1330, 230, 230, 70)
    A = Rect(1330, 710, 230, 70)
    L = Rect(170, 710, 230, 70)
    flow(s, T, P, 'orders, cancellations,\nmatched fills', offset=-24, at=0.3)
    flow(s, P, T, 'order accepted /\nrejected (restricted)', offset=-24, at=0.3)
    flow(s, C, P, 'rule thresholds,\nresolve / lift notes', offset=24, at=0.3)
    flow(s, P, C, 'alerts, restrictions,\ncase files, wash rings', offset=24, at=0.3)
    flow(s, A, P, 'SQL / NoSQL queries,\nquestions', offset=-24, at=0.3)
    flow(s, P, A, 'query results,\ncited answers, reports', offset=-24, at=0.3)
    flow(s, P, L, 'text to embed,\nprompt + context', offset=24, at=0.3)
    flow(s, L, P, 'embeddings,\nanswer text', offset=24, at=0.3)
    dfd_process(s, 750, 470, '0', 'Sentinel Trade\nSurveillance System', r=150)
    dfd_external(s, 170, 230, 'Trader /\nTrading venue', 230, 70)
    dfd_external(s, 1330, 230, 'Compliance\nOfficer', 230, 70)
    dfd_external(s, 1330, 710, 'Surveillance\nAnalyst', 230, 70)
    dfd_external(s, 170, 710, 'Local LLM\n(Ollama)', 230, 70)
    s.text(750, 870, 'Rectangle = external entity   Circle = process   Arrow = data flow', size=13, color='#4b5563')
    s.render('dfd-level0')


def dfd_level1():
    s = Svg(1900, 1380, 'DFD Level 1 – main processes')
    # externals
    T = Rect(100, 230, 170, 64)
    CO = Rect(1790, 1000, 190, 64)
    AN = Rect(620, 1300, 220, 64)
    LL = Rect(100, 1000, 170, 64)
    # processes
    P1 = Ellipse(360, 230, 72, 72)
    P2 = Ellipse(760, 230, 72, 72)
    P3 = Ellipse(1160, 230, 72, 72)
    P4 = Ellipse(1560, 230, 72, 72)
    P6 = Ellipse(1160, 760, 72, 72)
    P5 = Ellipse(1560, 760, 72, 72)
    P7 = Ellipse(760, 1000, 72, 72)
    P8 = Ellipse(360, 1000, 72, 72)
    # stores
    D2 = Rect(360, 75, 210, 44)
    D1 = Rect(360, 470, 210, 44)
    D3 = Rect(620, 470, 210, 44)
    D4 = Rect(900, 470, 210, 44)
    D5 = Rect(1160, 470, 210, 44)
    D6 = Rect(1400, 470, 210, 44)
    D8 = Rect(1640, 470, 210, 44)
    D7 = Rect(1640, 330 + 250 + 20, 210, 44)
    D9 = Rect(360, 1190, 210, 44)
    D10 = Rect(1060, 1000, 230, 44)
    D7 = Rect(1780, 330, 200, 44)

    flow(s, T, P1, 'order', offset=-18)
    flow(s, P1, T, 'accept / reject', offset=-18)
    flow(s, D2, P1, 'instrument active?')
    flow(s, D1, P1, 'account status', offset=-10)
    flow(s, P1, D3, 'new order', at=0.45)
    flow(s, P1, P2, 'valid order')
    flow(s, P2, D3, 'fill / cancel', at=0.5)
    flow(s, P2, D4, 'execution', at=0.5)
    flow(s, P2, P3, 'new execution,\ncancel event')
    flow(s, D5, P3, 'window, threshold')
    flow(s, D4, P3, 'recent executions', at=0.4)
    flow(s, P3, D6, 'alert', at=0.5)
    flow(s, P3, D8, 'ring', at=0.62)
    flow(s, P3, P4, 'violation')
    flow(s, P4, D7, 'restriction')
    flow(s, P4, D1, 'status = Restricted', via=[(1560, 130), (520, 130), (520, 430)], at=0.42)
    flow(s, CO, P6, 'thresholds', via=[(1250, 1000), (1250, 880), (1160, 880)], at=0.3)
    flow(s, P6, D5, 'rule settings')
    flow(s, CO, P5, 'resolve / lift note', offset=-18, at=0.4)
    flow(s, P5, CO, 'alert list', offset=-18, at=0.4)
    flow(s, D6, P5, 'open alerts', at=0.5)
    flow(s, P5, D7, 'lift restriction', via=[(1700, 680), (1780, 680)], at=0.4)
    flow(s, AN, P7, 'SQL / NoSQL\nquery', offset=-22, at=0.35)
    flow(s, P7, AN, 'results', offset=-22, at=0.35)
    flow(s, D4, P7, 'rows', at=0.5)
    flow(s, D6, P7, 'alerts', via=[(1400, 640), (700, 640)], at=0.3)
    flow(s, P7, D10, 'case files,\nnotes', offset=-24)
    flow(s, D10, P7, 'documents', offset=-18)
    flow(s, AN, P8, 'question', offset=-20, at=0.4)
    flow(s, P8, AN, 'cited answer', offset=-20, at=0.4)
    flow(s, D9, P8, 'top chunks', offset=-45)
    flow(s, P8, D9, 'embeddings', offset=-45)
    flow(s, P8, LL, 'prompt', offset=-18)
    flow(s, LL, P8, 'answer', offset=-18)
    flow(s, D1, P8, 'records', at=0.5)

    for p, n, t in [(P1, '1.0', 'Validate\norder'), (P2, '2.0', 'Match & record\nexecution'), (P3, '3.0', 'Detect\nviolations'),
                    (P4, '4.0', 'Enforce\nrestriction'), (P5, '5.0', 'Manage\ncases'), (P6, '6.0', 'Configure\nrules'),
                    (P7, '7.0', 'Query & report\n(SQL / NoSQL)'), (P8, '8.0', 'RAG\nassistant')]:
        dfd_process(s, p.cx, p.cy, n, t)
    for d, c, n in [(D1, 'D1', 'Accounts'), (D2, 'D2', 'Instruments'), (D3, 'D3', 'Orders'), (D4, 'D4', 'Executions'),
                    (D5, 'D5', 'Rules'), (D6, 'D6', 'Alerts'), (D7, 'D7', 'Restrictions'), (D8, 'D8', 'Wash rings'),
                    (D9, 'D9', 'RAG index')]:
        dfd_store(s, d.cx, d.cy, c, n, w=d.w)
    dfd_store(s, D10.cx, D10.cy, 'D10', 'MongoDB case files\n& audit log', w=D10.w, h=54)
    dfd_external(s, T.cx, T.cy, 'Trader /\nTrading venue', 170)
    dfd_external(s, CO.cx, CO.cy, 'Compliance\nOfficer', 190)
    dfd_external(s, AN.cx, AN.cy, 'Surveillance\nAnalyst', 220)
    dfd_external(s, LL.cx, LL.cy, 'Local LLM\n(Ollama)', 170)
    s.render('dfd-level1')


def dfd_level2():
    s = Svg(1700, 1080, 'DFD Level 2 – process 3.0 Detect violations')
    IN = Rect(130, 330, 200, 64)
    OUT = Rect(1580, 560, 190, 64)
    P31 = Ellipse(470, 330, 72, 72)
    P32 = Ellipse(870, 160, 72, 72)
    P33 = Ellipse(870, 400, 72, 72)
    P34 = Ellipse(870, 640, 72, 72)
    P35 = Ellipse(870, 880, 72, 72)
    P36 = Ellipse(1290, 560, 80, 80)
    D5 = Rect(470, 120, 200, 44)
    D4 = Rect(470, 560, 200, 44)
    D1 = Rect(470, 760, 200, 44)
    D3 = Rect(470, 960, 200, 44)
    D6 = Rect(1290, 860, 200, 44)
    D8 = Rect(1290, 300, 200, 44)

    flow(s, IN, P31, 'execution or\ncancel event')
    flow(s, D5, P31, 'enabled rules,\nwindows, thresholds')
    flow(s, P31, P32, 'execution +\nSELF_TRADE rule', at=0.55)
    flow(s, P31, P33, 'execution +\nWASH_CYCLE rule', at=0.55)
    flow(s, P31, P34, 'execution +\nWASH_RING rule', at=0.7)
    flow(s, P31, P35, 'cancel +\nCANCEL_SPIKE rule', via=[(600, 880)], at=0.75)
    flow(s, D4, P33, 'executions in\nRANGE window', at=0.7)
    flow(s, D4, P34, 'seller→buyer edges', at=0.5)
    flow(s, D1, P33, 'entity_group', at=0.35)
    flow(s, D1, P34, 'entity groups', at=0.5)
    flow(s, D3, P35, 'cancels in\nwindow', at=0.5)
    flow(s, P32, P36, 'buyer = seller,\nqty ≥ threshold', at=0.65)
    flow(s, P33, P36, 'rolling qty ≥ threshold', at=0.78)
    flow(s, P34, P36, 'closed loop,\nnet ≤ 10%', at=0.65)
    flow(s, P35, P36, 'count ≥ threshold', at=0.5)
    flow(s, P34, D8, 'ring members', via=[(1050, 640), (1050, 300)], at=0.93)
    flow(s, P36, D6, 'trade_alerts row')
    flow(s, P36, OUT, 'violation\n(alert id, accounts)')

    for p, n, t in [(P31, '3.1', 'Load enabled\nrules'), (P32, '3.2', 'Self-trade\ncheck'), (P33, '3.3', 'Rolling-window\nwash check'),
                    (P34, '3.4', 'Wash-ring\ngraph search'), (P35, '3.5', 'Cancel-spike\ncount')]:
        dfd_process(s, p.cx, p.cy, n, t)
    dfd_process(s, P36.cx, P36.cy, '3.6', 'Raise\nalert', r=80)
    for d, c, n in [(D5, 'D5', 'Rules'), (D4, 'D4', 'Executions'), (D1, 'D1', 'Accounts'), (D3, 'D3', 'Orders'),
                    (D6, 'D6', 'Alerts'), (D8, 'D8', 'Wash rings')]:
        dfd_store(s, d.cx, d.cy, c, n, w=d.w)
    dfd_external(s, IN.cx, IN.cy, 'from 2.0 Match &\nrecord execution', 200)
    dfd_external(s, OUT.cx, OUT.cy, 'to 4.0 Enforce\nrestriction', 190)
    s.render('dfd-level2-detect')


# ---------- architecture ----------
def box(s, x, y, w, h, title, lines=(), fill='#eff6ff', stroke=INK, tsize=16):
    s.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="2" rx="10"/>')
    s.text(x + w / 2, y + 26, title, size=tsize, weight='700')
    for i, l in enumerate(lines):
        s.text(x + w / 2, y + 56 + i * 21, l, size=13, color='#374151')
    return Rect(x + w / 2, y + h / 2, w, h)


def architecture():
    s = Svg(1600, 900, 'System architecture')
    B = box(s, 600, 70, 400, 110, 'Web browser', ['Console · Alerts · Rules · Diagnostics · Database', 'SQL · NoSQL · Rings · Assistant'], '#f3f4f6')
    N = box(s, 420, 260, 760, 210, 'Next.js 16 app (Node.js, TypeScript) – port 3000',
            ['React pages (src/app/*/page.tsx, src/components/*)', 'API routes: /api/console, /simulate, /alerts, /rules, /diagnostics,',
             '/database, /sql, /nosql, /rings, /assistant', 'src/lib: db.ts (pg pool) · nosql.ts (MongoDB) · rag.ts · ollama.ts'], '#e0e7ff')
    P = box(s, 60, 580, 520, 215, 'PostgreSQL 18 – port 5433 (system of record)',
            ['10 tables with PK, FK, CHECK, UNIQUE constraints', 'Triggers: order guard, SELF_TRADE / WASH_CYCLE,',
             'WASH_RING, CANCEL_SPIKE, immutable audit', 'Functions: find_wash_rings (recursive CTE), rag_search',
             'Views: v_open_alerts, v_account_risk, inferred_links', 'Roles: surveillance_analyst, compliance_officer'], '#dcfce7')
    M = box(s, 640, 580, 400, 215, 'MongoDB 7 – port 27018',
            ['Docker container sentinel-mongo', 'case_files: one document per alert', '(accounts, restrictions, ring,',
             'evidence, investigator notes)', 'audit_events: append-only event log', 'indexes incl. text index'], '#fef3c7')
    O = box(s, 1100, 580, 440, 215, 'Ollama – port 11434 (local AI)',
            ['llama3.1:8b – answer generation', 'nomic-embed-text – 768-d embeddings', 'runs on the local GPU,',
             'no data leaves the machine'], '#fce7f3')
    connect(s, B, N, arrow=True, label='HTTP / JSON')
    connect(s, N, P, arrow=True, label='SQL (parameterised),\ntransactions')
    connect(s, N, M, arrow=True, label='find / aggregate,\nsync upserts')
    connect(s, N, O, arrow=True, label='/api/embed, /api/chat')
    s.line([(580, 700), (640, 700)], arrow=True, dash='6,4')
    s.text(800, 850, 'Dashed arrow = sync: PostgreSQL alerts → MongoDB case files (PostgreSQL stays the source of truth)', size=13, color='#4b5563')
    s.render('architecture')


def rag_pipeline():
    s = Svg(1700, 720, 'RAG pipeline (retrieval-augmented generation)')
    s.text(60, 95, 'INDEXING (before each question, only changed documents)', size=15, weight='700', anchor='start', color='#1d4ed8')
    a = box(s, 60, 120, 280, 120, 'Sources', ['knowledge/*.md sections', 'schema.sql + ring.sql objects', 'one text per DB record'], '#f3f4f6', tsize=15)
    b = box(s, 420, 120, 240, 120, 'Chunks', ['title + content', 'SHA-256 hash to', 'skip unchanged'], '#eff6ff', tsize=15)
    c = box(s, 740, 120, 260, 120, 'Embed', ['nomic-embed-text', '"search_document:"', '→ 768 numbers'], '#fce7f3', tsize=15)
    d = box(s, 1080, 120, 340, 120, 'rag_documents (PostgreSQL)', ['embedding DOUBLE PRECISION[]', 'search_tsv tsvector + GIN index', 'upsert by source_key'], '#dcfce7', tsize=15)
    for x, y in [(a, b), (b, c), (c, d)]:
        connect(s, x, y, arrow=True)
    s.text(60, 320, 'ANSWERING (per question)', size=15, weight='700', anchor='start', color='#1d4ed8')
    q = box(s, 60, 345, 200, 100, 'Question', ['"Why is Atlas', 'Quant restricted?"'], '#f3f4f6', tsize=15)
    e = box(s, 320, 345, 200, 100, 'Embed query', ['"search_query:"', 'prefix'], '#fce7f3', tsize=15)
    v = box(s, 580, 300, 260, 90, 'Vector search', ['cosine_similarity() rank'], '#dcfce7', tsize=15)
    t = box(s, 580, 410, 260, 90, 'Full-text search', ['ts_rank_cd over GIN index'], '#dcfce7', tsize=15)
    r = box(s, 900, 345, 250, 100, 'Reciprocal Rank', ['Fusion: Σ 1/(60+rank)', '→ top 7 chunks'], '#dcfce7', tsize=15)
    l = box(s, 900, 520, 250, 100, 'Live SQL snapshot', ['exact totals, statuses,', 'restriction causes'], '#dcfce7', tsize=15)
    p = box(s, 1210, 345, 200, 100, 'Prompt', ['rules + snapshot', '+ numbered sources'], '#eff6ff', tsize=15)
    g = box(s, 1460, 345, 200, 100, 'llama3.1:8b', ['temperature 0.1', 'answer + [1] [live]'], '#fce7f3', tsize=15)
    connect(s, q, e, arrow=True)
    connect(s, e, v, arrow=True)
    connect(s, e, t, arrow=True)
    connect(s, v, r, arrow=True)
    connect(s, t, r, arrow=True)
    connect(s, r, p, arrow=True)
    connect(s, l, p, arrow=True)
    connect(s, p, g, arrow=True)
    connect(s, d, v, arrow=True, via=[(1250, 280), (710, 280)], label='stored vectors', label_at=0.5)
    s.text(850, 680, 'Record numbers in the question (e.g. "alert 3") are also fetched directly by key.', size=13, color='#4b5563')
    s.render('rag-pipeline')


def wash_ring():
    s = Svg(1100, 760, 'Wash ring: a closed trading loop across unrelated owners')
    nodes = {'H': (550, 160, 'Harbor Point LLC', 'group HARBOR'), 'Q': (870, 560, 'Quill Street Partners', 'group QUILL'),
             'O': (230, 560, 'Osprey Holdings', 'group OSPREY')}
    shapes = {k: Ellipse(x, y, 130, 58) for k, (x, y, _, _) in nodes.items()}
    for a, b, lab in [('H', 'Q', '① sells 150 TSLA'), ('Q', 'O', '② sells 150 TSLA'), ('O', 'H', '③ sells 150 TSLA\n(closes the loop)')]:
        connect(s, shapes[a], shapes[b], arrow=True, label=lab)
    for k, (x, y, n, g) in nodes.items():
        s.add(f'<ellipse cx="{x}" cy="{y}" rx="130" ry="58" fill="#dbeafe" stroke="{INK}" stroke-width="2"/>')
        s.text(x, y - 10, n, size=16, weight='700')
        s.text(x, y + 14, g, size=13, color='#4b5563')
    s.add('<rect x="150" y="650" width="800" height="80" fill="#fef2f2" stroke="#dc2626" rx="8"/>')
    s.text(550, 676, 'Each member bought 150 and sold 150 → net position change 0% for every member', size=15, weight='700', color='#991b1b')
    s.text(550, 704, 'Different entity groups, loop volume 150 ≥ threshold 100 → WASH_RING alert, all three accounts restricted', size=14, color='#991b1b')
    s.render('wash-ring')


def normalization():
    s = Svg(1600, 880, 'Normalisation of EXECUTIONS: functional dependencies and BCNF decomposition')
    cols = ['execution_id', 'symbol', 'buy_order_id', 'sell_order_id', 'buy_account_id', 'sell_account_id', 'price', 'quantity', 'executed_at']
    x0, y0, cw, ch = 60, 160, 150, 46
    cx = {}
    for i, c in enumerate(cols):
        x = x0 + i * cw
        cx[c] = x + cw / 2
        s.add(f'<rect x="{x}" y="{y0}" width="{cw}" height="{ch}" fill="{"#dbeafe" if c == "execution_id" else "white"}" stroke="{INK}" stroke-width="1.6"/>')
        s.text(x + cw / 2, y0 + ch / 2, c, size=13, weight='700' if c == 'execution_id' else '400', underline=c == 'execution_id')
    s.text(60, 82, 'executions (as stored)', size=15, weight='700', anchor='start')
    # FD 1: execution_id -> all (above)
    top = y0 - 0
    s.line([(cx['execution_id'], y0), (cx['execution_id'], 112), (cx['executed_at'], 112)], width=1.6)
    for c in cols[1:]:
        s.line([(cx[c], 112), (cx[c], y0)], arrow=True)
    s.label(760, 112, 'FD1: execution_id → all attributes (key)', size=13)
    # FD 2 and 3 below
    yb = y0 + ch
    s.line([(cx['buy_order_id'], yb), (cx['buy_order_id'], 270), (cx['buy_account_id'] - 20, 270)], width=1.6, color='#b45309')
    s.line([(cx['buy_account_id'] - 20, 270), (cx['buy_account_id'] - 20, yb)], arrow=True, color='#b45309')
    s.line([(cx['buy_order_id'], 270), (cx['symbol'] + 10, 270), (cx['symbol'] + 10, yb)], arrow=True, color='#b45309')
    s.label(cx['buy_order_id'] + 30, 290, 'FD2: buy_order_id → buy_account_id, symbol', size=13, color='#92400e')
    s.line([(cx['sell_order_id'], yb), (cx['sell_order_id'], 330), (cx['sell_account_id'] + 20, 330)], width=1.6, color='#7c3aed')
    s.line([(cx['sell_account_id'] + 20, 330), (cx['sell_account_id'] + 20, yb)], arrow=True, color='#7c3aed')
    s.line([(cx['sell_order_id'], 330), (cx['symbol'] - 10, 330), (cx['symbol'] - 10, yb)], arrow=True, color='#7c3aed')
    s.label(cx['sell_order_id'] + 30, 350, 'FD3: sell_order_id → sell_account_id, symbol', size=13, color='#5b21b6')
    s.text(750, 400, 'FD2 and FD3 are transitive (execution_id → buy_order_id → buy_account_id): the stored table is in 2NF but not 3NF/BCNF.',
           size=14, color='#374151')
    # decomposition
    s.text(60, 460, 'BCNF decomposition (lossless, dependency-preserving)', size=15, weight='700', anchor='start')
    rels = [('executions_core', ['execution_id', 'buy_order_id', 'sell_order_id', 'price', 'quantity', 'executed_at'], 'key: execution_id'),
            ('orders (already exists)', ['order_id', 'account_id', 'symbol', 'side', 'price', 'quantity', 'status', 'created_at'], 'key: order_id')]
    y = 490
    for name, cs, key in rels:
        s.text(60, y + 23, name, size=14, weight='700', anchor='start')
        for i, c in enumerate(cs):
            x = 300 + i * 140
            s.add(f'<rect x="{x}" y="{y}" width="140" height="44" fill="{"#dbeafe" if i == 0 else "white"}" stroke="{INK}" stroke-width="1.4"/>')
            s.text(x + 70, y + 22, c, size=13, underline=i == 0, weight='700' if i == 0 else '400')
        s.text(300 + len(cs) * 140 + 15, y + 22, key, size=13, anchor='start', color='#4b5563')
        y += 80
    s.text(60, 680, 'buy_account_id, sell_account_id and symbol are obtained by joining executions_core with orders.', size=14, anchor='start', color='#374151')
    s.add('<rect x="60" y="710" width="1480" height="140" fill="#f0fdf4" stroke="#16a34a" rx="8"/>')
    s.text(80, 740, 'Design decision: keep the three columns as controlled redundancy', size=15, weight='700', anchor='start', color='#166534')
    s.text(80, 770, '• The surveillance triggers filter executions by symbol and account inside a time window on every insert; avoiding two joins keeps them fast.', size=13, anchor='start', color='#166534')
    s.text(80, 795, '• Composite foreign keys (buy_order_id, buy_account_id, symbol) → orders(order_id, account_id, symbol) make the copies impossible to contradict.', size=13, anchor='start', color='#166534')
    s.text(80, 820, '• Executions are immutable (UPDATE/DELETE blocked by trigger), so update and delete anomalies cannot occur.', size=13, anchor='start', color='#166534')
    s.render('normalization')


if __name__ == '__main__':
    er_diagram()
    relational_schema()
    dfd_level0()
    dfd_level1()
    dfd_level2()
    architecture()
    rag_pipeline()
    wash_ring()
    normalization()
