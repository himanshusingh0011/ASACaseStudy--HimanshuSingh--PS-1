"""Five invoice layouts, so the extractor visibly handles format variety.

A  "ERP printout"  DejaVu Sans, dark header band, gridded table, ISO dates, plain numbers
B  "Minimal"       Helvetica, no grid, "Nov 23, 2026" dates, "$1,234.50"
C  "Letterhead"    Times, centred letterhead, shaded rows, "23 November 2026" dates
D  "Modern"        Helvetica, colour accent bar, monogram, label-above-value fields,
                   zebra table, "11/23/2026" dates, "Amount due" box
E  "Legacy ERP"    Courier on green-bar paper, ALL CAPS, "23-NOV-2026" dates,
                   quantities "120.00", 4-decimal unit prices, no currency symbols

Each template also supports: hidden white micro-text (EC5), a rubber stamp (EC4b),
a missing PO field (EC3), delivery/service references with custom labels, and
vendor overrides (EC6 look-alike). Post-processing effects live in effects.py.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

from .spec import Invoice

W, H = letter
MARGIN = 40
_FONTS_READY = False


def register_fonts(font_dir: Path) -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    pdfmetrics.registerFont(TTFont("DejaVu", str(font_dir / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(font_dir / "DejaVuSans-Bold.ttf")))
    _FONTS_READY = True


# ---------------------------------------------------------------- formatting
def _num(d: Decimal) -> str:
    return f"{d:,.2f}"


def _usd(d: Decimal) -> str:
    return f"${d:,.2f}"


def _qty(q: int) -> str:
    return f"{q:,}"


def _date_iso(d: dt.date) -> str:
    return d.isoformat()


def _date_us(d: dt.date) -> str:
    return d.strftime("%b %d, %Y").replace(" 0", " ")


def _date_long(d: dt.date) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


def _date_numeric(d: dt.date) -> str:
    return f"{d.month:02d}/{d.day:02d}/{d.year}"


def _date_erp(d: dt.date) -> str:
    return d.strftime("%d-%b-%Y").upper()


def _qty2(q: int) -> str:
    return f"{q:,.2f}"


def _unit4(d: Decimal) -> str:
    return f"{d:,.4f}"


def _tax_label(inv: Invoice) -> str:
    if inv.tax_rate == 0:
        return "Sales tax (exempt)"
    pct = (inv.tax_rate * 100).normalize()
    return f"Sales tax ({pct:f}%)"


def _meta_rows(inv: Invoice, fmt_date, labels: dict) -> list[tuple[str, str]]:
    rows = [
        (inv.invoice_no_label or labels["invoice_no"], inv.invoice_no),
        (labels["date"], fmt_date(inv.invoice_date)),
        (labels["due"], fmt_date(inv.due_date)),
    ]
    if inv.po_ref:
        rows.append((labels["po"], inv.po_ref))
    if inv.delivery_ref:
        rows.append((inv.delivery_label or labels["delivery"], inv.delivery_ref))
    if inv.delivery_date:
        rows.append((labels["delivered"], fmt_date(inv.delivery_date)))
    if inv.service_period:
        rows.append((labels["service"], inv.service_period))
    return rows


# ---------------------------------------------------------------- extras
def _hidden_text(c: canvas.Canvas, inv: Invoice, font: str) -> None:
    """EC5: white 1 pt text in the footer. Invisible to a person, present in the text layer."""
    if not inv.hidden_text:
        return
    c.saveState()
    c.setFillColorRGB(1, 1, 1)
    c.setFont(font, 1)
    c.drawString(MARGIN, 12, " ".join(inv.hidden_text.split()))
    c.restoreState()


def _stamp(c: canvas.Canvas, text: str, x: float, y: float) -> None:
    """EC4b: red rubber stamp, slightly rotated."""
    c.saveState()
    c.translate(x, y)
    c.rotate(14)
    red = colors.Color(0.78, 0.1, 0.12, alpha=0.85)
    c.setStrokeColor(red)
    c.setFillColor(red)
    c.setLineWidth(2.6)
    width = pdfmetrics.stringWidth(text, "Helvetica-Bold", 19) + 28
    c.roundRect(-width / 2, -16, width, 40, 6, stroke=1, fill=0)
    c.setFont("Helvetica-Bold", 19)
    c.drawCentredString(0, -2, text)
    c.restoreState()


def _draw_table(c: canvas.Canvas, table: Table, x: float, top: float, avail_w: float) -> float:
    """Draw a platypus table with its top edge at `top`. Returns the bottom y."""
    _, h = table.wrapOn(c, avail_w, H)
    table.drawOn(c, x, top - h)
    return top - h


# ---------------------------------------------------------------- template A
def template_a(c: canvas.Canvas, inv: Invoice) -> None:
    font, bold = "DejaVu", "DejaVu-Bold"
    v = inv.vendor

    c.setFillColor(colors.HexColor("#1f2d3d"))
    c.rect(0, H - 92, W, 92, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(bold, 17)
    c.drawString(MARGIN, H - 44, v["legal_name"])
    c.setFont(font, 8.5)
    c.drawString(MARGIN, H - 60, ", ".join(v["address"]))
    c.drawString(MARGIN, H - 72, f"{v['phone']}  |  {v['email']}  |  Tax ID {v['tax_id']}")
    c.setFont(bold, 22)
    c.drawRightString(W - MARGIN, H - 54, "INVOICE")

    # Bill to
    c.setFillColor(colors.black)
    y = H - 122
    c.setFont(bold, 8.5)
    c.drawString(MARGIN, y, "BILL TO")
    c.setFont(font, 10)
    for i, text in enumerate([inv.buyer["name"], *inv.buyer["address"]]):
        c.drawString(MARGIN, y - 15 - i * 13, text)
    billto_bottom = y - 15 - 3 * 13

    # Invoice details (right)
    labels = dict(invoice_no="Invoice No", date="Invoice Date", due="Due Date", po="PO Number",
                  delivery="Delivery Note", delivered="Delivered", service="Service Period")
    meta = Table(_meta_rows(inv, _date_iso, labels), colWidths=[95, 135])
    meta.setStyle(TableStyle([
        ("FONT", (0, 0), (0, -1), bold, 8.5),
        ("FONT", (1, 0), (1, -1), font, 9),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f6")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b8c2cc")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    meta_bottom = _draw_table(c, meta, W - MARGIN - 230, H - 110, 230)

    # Line items
    rows = [["SKU", "Description", "Qty", "Unit Price", "Amount (USD)"]]
    for line in inv.lines:
        rows.append([line.sku or "-", line.description, _qty(line.qty),
                     _num(line.unit_price), _num(line.amount)])
    items = Table(rows, colWidths=[78, 214, 50, 85, 105], repeatRows=1)
    items.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), bold, 8.5),
        ("FONT", (0, 1), (-1, -1), font, 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe6ee")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9aa6b2")),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    items_bottom = _draw_table(c, items, MARGIN, min(billto_bottom, meta_bottom) - 24, W - 2 * MARGIN)

    # Totals
    totals = Table([
        ["Subtotal", _num(inv.subtotal)],
        [_tax_label(inv), _num(inv.tax)],
        ["TOTAL (USD)", _num(inv.total)],
    ], colWidths=[110, 105])
    totals.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 1), font, 9),
        ("FONT", (0, 2), (-1, 2), bold, 10.5),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, 2), (-1, 2), 1, colors.black),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#9aa6b2")),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    totals_top = items_bottom - 14
    _draw_table(c, totals, W - MARGIN - 215, totals_top, 215)

    # Remit to
    bank = v["bank"]
    c.setFont(bold, 8.5)
    c.drawString(MARGIN, totals_top - 10, "REMIT PAYMENT TO")
    c.setFont(font, 9)
    c.drawString(MARGIN, totals_top - 25, bank["name"])
    c.drawString(MARGIN, totals_top - 38, f"Account: {bank['account']}")
    c.drawString(MARGIN, totals_top - 51, f"Routing: {bank['routing']}")
    c.drawString(MARGIN, totals_top - 64, f"Please quote {inv.invoice_no} with your payment.")

    # Footer
    c.setStrokeColor(colors.HexColor("#9aa6b2"))
    c.line(MARGIN, 52, W - MARGIN, 52)
    c.setFont(font, 7.5)
    c.setFillColor(colors.HexColor("#4a5560"))
    c.drawString(MARGIN, 40, f"Payment terms: Net {_terms(inv)} days. Late payments may incur a 1.5% monthly charge.")
    c.drawRightString(W - MARGIN, 40, "Page 1 of 1")

    _hidden_text(c, inv, font)


# ---------------------------------------------------------------- template B
def template_b(c: canvas.Canvas, inv: Invoice) -> None:
    font, bold = "Helvetica", "Helvetica-Bold"
    v = inv.vendor

    c.setFont(bold, 28)
    c.drawString(MARGIN, H - 70, "INVOICE")

    c.setFont(bold, 12)
    c.drawRightString(W - MARGIN, H - 52, v["legal_name"])
    c.setFont(font, 9)
    for i, text in enumerate([*v["address"], v["phone"], v["email"], f"Tax ID: {v['tax_id']}"]):
        c.drawRightString(W - MARGIN, H - 66 - i * 12, text)

    labels = dict(invoice_no="Invoice #", date="Date", due="Due date", po="Your order ref",
                  delivery="Delivery note", delivered="Delivered", service="Service period")
    y = H - 140
    for i, (label, value) in enumerate(_meta_rows(inv, _date_us, labels)):
        c.setFont(bold, 9.5)
        c.drawString(MARGIN, y - i * 15, label)
        c.setFont(font, 9.5)
        c.drawString(MARGIN + 100, y - i * 15, value)
    meta_bottom = y - (len(_meta_rows(inv, _date_us, labels)) - 1) * 15

    c.setFont(bold, 9.5)
    c.drawString(340, y, "Bill to")
    c.setFont(font, 9.5)
    for i, text in enumerate([inv.buyer["name"], *inv.buyer["address"]]):
        c.drawString(340, y - 15 - i * 13, text)

    # Items, no grid
    y = min(meta_bottom, y - 15 - 2 * 13) - 34
    c.setFont(bold, 9.5)
    c.drawString(MARGIN, y, "Description")
    c.drawRightString(390, y, "Qty")
    c.drawRightString(475, y, "Rate")
    c.drawRightString(W - MARGIN, y, "Amount")
    c.setLineWidth(0.8)
    c.line(MARGIN, y - 5, W - MARGIN, y - 5)
    c.setFont(font, 9.5)
    for line in inv.lines:
        y -= 20
        desc = f"{line.description} ({line.sku})" if line.sku else line.description
        c.drawString(MARGIN, y, desc)
        c.drawRightString(390, y, _qty(line.qty))
        c.drawRightString(475, y, _usd(line.unit_price))
        c.drawRightString(W - MARGIN, y, _usd(line.amount))
    c.line(MARGIN, y - 9, W - MARGIN, y - 9)

    # Totals
    y -= 28
    for label, value, is_total in [("Subtotal", inv.subtotal, False),
                                   (_tax_label(inv), inv.tax, False),
                                   ("TOTAL DUE", inv.total, True)]:
        c.setFont(bold if is_total else font, 12 if is_total else 9.5)
        c.drawRightString(475, y, label)
        c.drawRightString(W - MARGIN, y, _usd(value))
        y -= 17 if not is_total else 0
    totals_bottom = y

    # Bank details, with free space below for notes (EC2 tamper adds one there)
    bank = v["bank"]
    y = totals_bottom - 44
    c.setFont(bold, 9.5)
    c.drawString(MARGIN, y, "Payment by bank transfer to:")
    c.setFont(font, 9.5)
    c.drawString(MARGIN, y - 15, bank["name"])
    c.drawString(MARGIN, y - 29, f"Account: {bank['account']}")
    c.drawString(MARGIN, y - 43, f"Routing (ABA): {bank['routing']}")

    if inv.stamp:
        _stamp(c, inv.stamp, W - 175, totals_bottom - 70)

    c.setFont(font, 8)
    c.setFillColor(colors.HexColor("#555555"))
    c.drawCentredString(W / 2, 40, f"{v['legal_name']}  -  Terms: Net {_terms(inv)}  -  Questions? {v['email']}")

    _hidden_text(c, inv, font)


# ---------------------------------------------------------------- template C
def template_c(c: canvas.Canvas, inv: Invoice) -> None:
    font, bold, italic = "Times-Roman", "Times-Bold", "Times-Italic"
    v = inv.vendor

    c.setFont(bold, 21)
    c.drawCentredString(W / 2, H - 58, v["legal_name"])
    c.setFont(font, 10)
    c.drawCentredString(W / 2, H - 74, "  |  ".join(v["address"]))
    c.drawCentredString(W / 2, H - 87, f"Tel {v['phone']}  |  {v['email']}  |  EIN {v['tax_id']}")
    c.setLineWidth(1.2)
    c.line(MARGIN, H - 98, W - MARGIN, H - 98)
    c.setLineWidth(0.4)
    c.line(MARGIN, H - 101, W - MARGIN, H - 101)

    c.setFont(bold, 18)
    c.drawString(MARGIN, H - 135, "Invoice")
    c.setFont(bold, 10.5)
    c.drawString(MARGIN, H - 160, "Billed to")
    c.setFont(font, 10.5)
    for i, text in enumerate([inv.buyer["name"], *inv.buyer["address"]]):
        c.drawString(MARGIN, H - 175 - i * 14, text)
    billto_bottom = H - 175 - 2 * 14

    labels = dict(invoice_no="Invoice number", date="Invoice date", due="Due date",
                  po="Purchase order", delivery="Delivery note", delivered="Delivered",
                  service="Service period")
    rows = _meta_rows(inv, _date_long, labels)
    y = H - 135
    for i, (label, value) in enumerate(rows):
        c.setFont(bold, 10.5)
        c.drawRightString(W - 200, y - i * 15, f"{label}:")
        c.setFont(font, 10.5)
        c.drawString(W - 192, y - i * 15, value)
    meta_bottom = y - (len(rows) - 1) * 15

    data = [["Item", "Description", "Quantity", "Unit price", "Line total"]]
    for line in inv.lines:
        data.append([line.sku or "-", line.description, _qty(line.qty),
                     _usd(line.unit_price), _usd(line.amount)])
    items = Table(data, colWidths=[70, 222, 65, 85, 90])
    items.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), bold, 10.5),
        ("FONT", (0, 1), (-1, -1), font, 10.5),
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, colors.black),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f0f0")]),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    items_bottom = _draw_table(c, items, MARGIN, min(billto_bottom, meta_bottom) - 26, W - 2 * MARGIN)

    y = items_bottom - 22
    for label, value, is_total in [("Subtotal", inv.subtotal, False),
                                   (_tax_label(inv), inv.tax, False),
                                   ("Total due", inv.total, True)]:
        c.setFont(bold if is_total else font, 13 if is_total else 10.5)
        c.drawRightString(W - 140, y, label)
        c.drawRightString(W - MARGIN, y, _usd(value))
        y -= 18

    bank = v["bank"]
    y -= 22
    c.setFont(bold, 10.5)
    c.drawString(MARGIN, y, "Payment details")
    c.setFont(font, 10.5)
    c.drawString(MARGIN, y - 15, f"{bank['name']}, account {bank['account']}, routing {bank['routing']}")
    c.drawString(MARGIN, y - 30, f"Payment due within {_terms(inv)} days of the invoice date.")

    c.setFont(italic, 10)
    c.drawCentredString(W / 2, 46, "Thank you for your business.")

    _hidden_text(c, inv, font)


# ---------------------------------------------------------------- template D
def template_d(c: canvas.Canvas, inv: Invoice) -> None:
    font, bold = "Helvetica", "Helvetica-Bold"
    teal, light, grey = colors.HexColor("#0f766e"), colors.HexColor("#eef5f4"), colors.HexColor("#5b6b73")
    v = inv.vendor

    # Accent bar and monogram (white initials on a coloured tile)
    c.setFillColor(teal)
    c.rect(0, 0, 14, H, fill=1, stroke=0)
    c.roundRect(MARGIN, H - 88, 42, 42, 7, fill=1, stroke=0)
    initials = "".join(w[0] for w in v["legal_name"].split()[:2]).upper()
    c.setFillColor(colors.white)
    c.setFont(bold, 16)
    c.drawCentredString(MARGIN + 21, H - 73, initials)

    c.setFillColor(colors.black)
    c.setFont(bold, 13)
    c.drawString(MARGIN + 54, H - 60, v["legal_name"])
    c.setFont(font, 8.5)
    c.setFillColor(grey)
    c.drawString(MARGIN + 54, H - 73, ", ".join(v["address"]))
    c.drawString(MARGIN + 54, H - 84, f"{v['email']}   /   {v['phone']}   /   TIN {v['tax_id']}")

    c.setFillColor(teal)
    c.setFont(font, 30)
    c.drawRightString(W - MARGIN, H - 66, "Invoice")
    c.setFont(font, 8)
    c.setFillColor(grey)
    c.drawRightString(W - MARGIN, H - 84, f"Amount due  {_usd(inv.total)}")

    # Billed to (left) and details as label-above-value pairs (right, two columns)
    top = H - 128
    c.setFont(bold, 7.5)
    c.setFillColor(grey)
    c.drawString(MARGIN, top, "BILLED TO")
    c.setFillColor(colors.black)
    c.setFont(bold, 10)
    c.drawString(MARGIN, top - 14, inv.buyer["name"])
    c.setFont(font, 9.5)
    for i, text in enumerate(inv.buyer["address"]):
        c.drawString(MARGIN, top - 28 - i * 12, text)

    labels = dict(invoice_no="Invoice number", date="Issue date", due="Due date", po="PO number",
                  delivery="Delivery note", delivered="Delivery date", service="Service period")
    rows = _meta_rows(inv, _date_numeric, labels)
    for i, (label, value) in enumerate(rows):
        x = 300 + (i % 2) * 140
        y = top - (i // 2) * 28
        c.setFont(bold, 7.5)
        c.setFillColor(grey)
        c.drawString(x, y, label.upper().rstrip(":"))
        c.setFont(font, 10)
        c.setFillColor(colors.black)
        c.drawString(x, y - 13, value)
    meta_bottom = top - ((len(rows) - 1) // 2) * 28 - 13

    # Items: coloured header, zebra rows, no grid
    data = [["Description", "SKU", "Qty", "Unit price", "Amount"]]
    for line in inv.lines:
        data.append([line.description, line.sku or "-", _qty(line.qty),
                     _usd(line.unit_price), _usd(line.amount)])
    items = Table(data, colWidths=[222, 80, 50, 85, 95])
    items.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), bold, 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 0), (-1, 0), teal),
        ("FONT", (0, 1), (-1, -1), font, 9.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.8, teal),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    items_bottom = _draw_table(c, items, MARGIN, min(meta_bottom, top - 52) - 26, W - 2 * MARGIN)

    # Totals in a shaded box
    totals = Table([
        ["Subtotal", _usd(inv.subtotal)],
        [_tax_label(inv), _usd(inv.tax)],
        ["Amount due (USD)", _usd(inv.total)],
    ], colWidths=[120, 95])
    totals.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light),
        ("FONT", (0, 0), (-1, 1), font, 9.5),
        ("FONT", (0, 2), (-1, 2), bold, 11),
        ("TEXTCOLOR", (0, 2), (-1, 2), teal),
        ("LINEABOVE", (0, 2), (-1, 2), 0.8, teal),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    totals_top = items_bottom - 16
    totals_bottom = _draw_table(c, totals, W - MARGIN - 215, totals_top, 215)

    # Payment details in an outlined box
    bank = v["bank"]
    c.setStrokeColor(colors.HexColor("#b9cfcc"))
    c.setLineWidth(0.8)
    c.roundRect(MARGIN, totals_top - 76, 240, 76, 5, stroke=1, fill=0)
    c.setFont(bold, 7.5)
    c.setFillColor(grey)
    c.drawString(MARGIN + 12, totals_top - 16, "PAYMENT DETAILS")
    c.setFillColor(colors.black)
    c.setFont(font, 9.5)
    c.drawString(MARGIN + 12, totals_top - 32, f"Bank: {bank['name']}")
    c.drawString(MARGIN + 12, totals_top - 46, f"Account no.: {bank['account']}")
    c.drawString(MARGIN + 12, totals_top - 60, f"ABA routing: {bank['routing']}")

    if inv.stamp:
        _stamp(c, inv.stamp, W - 175, totals_bottom - 60)

    c.setFont(font, 8)
    c.setFillColor(grey)
    c.drawString(MARGIN, 40, f"Payment due by {_date_numeric(inv.due_date)} (net {_terms(inv)} days). Thank you!")
    c.drawRightString(W - MARGIN, 40, "Page 1 of 1")

    _hidden_text(c, inv, font)


# ---------------------------------------------------------------- template E
def template_e(c: canvas.Canvas, inv: Invoice) -> None:
    font, bold = "Courier", "Courier-Bold"
    v = inv.vendor
    up = str.upper

    # Green-bar continuous paper: alternating bands behind the text
    c.setFillColor(colors.HexColor("#e2f0e2"))
    y = H - 40
    for i in range(30):
        if i % 2 == 0:
            c.rect(MARGIN - 14, y - 36, W - 2 * MARGIN + 28, 36, fill=1, stroke=0)
        y -= 36
        if y < 50:
            break
    c.setFillColor(colors.black)

    lh = 12
    y = H - 62
    c.setFont(bold, 11)
    c.drawString(MARGIN, y, up(v["legal_name"]))
    c.drawRightString(W - MARGIN, y, "I N V O I C E")
    c.setFont(font, 9)
    c.drawString(MARGIN, y - lh, up(", ".join(v["address"])))
    c.drawString(MARGIN, y - 2 * lh, f"TEL {v['phone']}   TAX ID {v['tax_id']}")

    labels = dict(invoice_no="DOCUMENT NO.", date="DOC DATE", due="DUE DATE", po="CUST PO",
                  delivery="DELIV NOTE", delivered="SHIP DATE", service="SVC PERIOD")
    rows = _meta_rows(inv, _date_erp, labels)
    for i, (label, value) in enumerate(rows):
        yy = y - (i + 1) * lh - 4
        c.drawString(360, yy, up(label.rstrip(":")))
        c.drawString(450, yy, up(value))
    meta_bottom = y - len(rows) * lh - 4

    yy = y - 4 * lh - 8
    c.drawString(MARGIN, yy, "SOLD TO:")
    for i, text in enumerate([inv.buyer["name"], *inv.buyer["address"]]):
        c.drawString(MARGIN + 60, yy - i * lh, up(text))

    y = min(meta_bottom, yy - 2 * lh) - 22
    dash = "-" * 98
    c.drawString(MARGIN, y, dash)
    y -= lh
    cols = [(MARGIN, "LN", "l"), (MARGIN + 22, "ITEM", "l"), (MARGIN + 110, "DESCRIPTION", "l"),
            (MARGIN + 350, "QTY UOM", "r"), (MARGIN + 445, "UNIT PRICE", "r"), (W - MARGIN, "EXTENDED", "r")]
    c.setFont(bold, 9)
    for x, title, align in cols:
        (c.drawString if align == "l" else c.drawRightString)(x, y, title)
    c.setFont(font, 9)
    y -= 4
    c.drawString(MARGIN, y - 6, dash)
    y -= 6
    for n, line in enumerate(inv.lines, start=1):
        y -= lh + 2
        c.drawString(MARGIN, y, f"{n:>2}")
        c.drawString(MARGIN + 22, y, up(line.sku or "-"))
        c.drawString(MARGIN + 110, y, up(line.description)[:38])
        c.drawRightString(MARGIN + 350, y, f"{_qty2(line.qty)} EA")
        c.drawRightString(MARGIN + 445, y, _unit4(line.unit_price))
        c.drawRightString(W - MARGIN, y, _num(line.amount))
    y -= 8
    c.drawString(MARGIN, y, dash)

    tax = ("SALES TAX EXEMPT" if inv.tax_rate == 0
           else f"SALES TAX {(inv.tax_rate * 100):.3f}%")
    for label, value, b in [("NET AMOUNT", inv.subtotal, False), (tax, inv.tax, False),
                            ("INVOICE TOTAL USD", inv.total, True)]:
        y -= lh + 2
        c.setFont(bold if b else font, 9)
        c.drawString(MARGIN + 300, y, label)
        c.drawRightString(W - MARGIN, y, _num(value))
    totals_bottom = y

    bank = v["bank"]
    c.setFont(font, 9)
    y -= 3 * lh
    c.drawString(MARGIN, y, f"REMIT TO: {up(bank['name'])}")
    c.drawString(MARGIN, y - lh, f"ACCT {bank['account']}   ABA {bank['routing']}")
    c.drawString(MARGIN, y - 2 * lh, f"TERMS: NET {_terms(inv)} DAYS   QUOTE DOCUMENT NO. WITH PAYMENT")

    if inv.stamp:
        _stamp(c, inv.stamp, W - 175, totals_bottom - 60)

    c.drawCentredString(W / 2, 40, "*** END OF DOCUMENT ***   PAGE 1 OF 1")

    _hidden_text(c, inv, font)


def _terms(inv: Invoice) -> int:
    return (inv.due_date - inv.invoice_date).days


TEMPLATES = {"A": template_a, "B": template_b, "C": template_c, "D": template_d, "E": template_e}

# How each layout prints values. Used to build replay fixtures whose source_text
# matches the page exactly (scripts/make_replay_fixtures.py).
FORMATS = {
    "A": dict(date=_date_iso, money=_num, unit=_num, qty=_qty, upper=False),
    "B": dict(date=_date_us, money=_usd, unit=_usd, qty=_qty, upper=False),
    "C": dict(date=_date_long, money=_usd, unit=_usd, qty=_qty, upper=False),
    "D": dict(date=_date_numeric, money=_usd, unit=_usd, qty=_qty, upper=False),
    "E": dict(date=_date_erp, money=_num, unit=_unit4, qty=_qty2, upper=True),
}


def render_invoice(inv: Invoice, out_path: Path) -> None:
    if inv.template not in TEMPLATES:
        raise ValueError(f"{inv.key}: unknown template {inv.template}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(out_path), pagesize=letter, invariant=1)
    c.setTitle(f"Invoice {inv.invoice_no}")
    c.setAuthor(inv.vendor["legal_name"])
    c.setCreator("Invoicing system")
    TEMPLATES[inv.template](c, inv)
    c.showPage()
    c.save()
