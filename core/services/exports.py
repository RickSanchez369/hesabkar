"""Word (.docx) export of a financial report. All numbers come from reports.ReportData."""

from urllib.parse import quote

from django.utils.text import slugify
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

FONT = "Vazirmatn"
HEADERS_CUSTOMERS = ["نام مشتری", "مجموع قواره", "پرداختی", "بدهی"]
HEADERS_EXPENSES = ["تاریخ", "کاربر", "مبلغ", "توضیح"]
HEADERS_STONES = ["تاریخ", "نوع سنگ", "مقدار (کارتن)", "قیمت هر کارتن (دلار)", "هزینه کل (تومان)"]
HEADERS_USERS = ["کاربر", "دریافتی واقعی", "بدهی", "فروش کل", "تعداد چک"]


def _money(value):
    return f"{int(value):,}"


def _table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, headers, strict=True):
        cell.text = text
    for row in rows:
        cells = table.add_row().cells
        for cell, text in zip(cells, row, strict=True):
            cell.text = str(text)
    return table


def _mark_rtl(paragraph):
    props = paragraph._p.get_or_add_pPr()
    if props.find(qn("w:bidi")) is None:
        props.append(OxmlElement("w:bidi"))
    for run in paragraph.runs:
        run_props = run._r.get_or_add_rPr()
        if run_props.find(qn("w:rtl")) is None:
            run_props.append(OxmlElement("w:rtl"))
        fonts = run_props.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            run_props.insert(0, fonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs"):
            fonts.set(qn(attr), FONT)
        run.font.size = run.font.size or Pt(11)


def _make_rtl(doc):
    """Right-to-left paragraphs and tables. Alignment is left at its default on purpose:
    in a bidi paragraph the default start edge is already the right-hand side."""
    for paragraph in doc.paragraphs:
        _mark_rtl(paragraph)
    for table in doc.tables:
        props = table._tbl.tblPr
        if props.find(qn("w:bidiVisual")) is None:
            props.append(OxmlElement("w:bidiVisual"))
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    _mark_rtl(paragraph)


def build_docx(data):
    """Return a python-docx Document for a reports.ReportData."""
    doc = Document()
    doc.add_heading("گزارش مالی سیستم کارگاه", 0)
    doc.add_paragraph(
        f"بازه گزارش: {data.start_date.strftime('%Y/%m/%d')} تا {data.end_date.strftime('%Y/%m/%d')}"
    )
    doc.add_paragraph(f"نرخ دلار: {_money(data.usd_rate)} تومان")
    creator = data.created_by.username if data.created_by else "—"
    doc.add_paragraph(f"ثبت‌کننده گزارش: {creator}")

    doc.add_heading("خلاصه گزارش مالی", level=1)
    for label, value in [
        ("مجموع قواره‌های فروش‌رفته", data.total_pieces_sold),
        ("جمع فروش", f"{_money(data.total_sales_amount)} تومان"),
        ("جمع هزینه سنگ", f"{_money(data.total_stone_cost)} تومان"),
        ("جمع سایر هزینه‌ها", f"{_money(data.total_expenses)} تومان"),
        ("سود خالص", f"{_money(data.net_profit)} تومان"),
    ]:
        doc.add_paragraph(f"{label}: {value}", style="List Bullet")

    doc.add_heading("مشتریان دارای فاکتور در بازه", level=1)
    _table(
        doc,
        HEADERS_CUSTOMERS,
        [
            (c["name"], c["total_quantity"], _money(c["total_paid"]), _money(c["total_debt"]))
            for c in data.customers_data.values()
        ],
    )

    doc.add_heading("هزینه‌های انجام‌شده", level=1)
    _table(
        doc,
        HEADERS_EXPENSES,
        [
            (e.date, e.user.username if e.user else "—", _money(e.amount), e.note or "—")
            for e in data.expenses
        ],
    )

    doc.add_heading("لیست سنگ‌های مصرف‌شده", level=1)
    if data.stone_consumptions:
        _table(
            doc,
            HEADERS_STONES,
            [
                (s["date"], s["stone"], s["quantity"], s["price_usd"], _money(s["cost_toman"]))
                for s in data.stone_consumptions
            ],
        )
    else:
        doc.add_paragraph("هیچ تراکنش مصرفی در این بازه ثبت نشده است.")

    doc.add_heading("عملکرد کاربران", level=1)
    sales = {}
    for invoice in data.invoices:
        sales[invoice.issuer_id] = sales.get(invoice.issuer_id, 0) + invoice.total_price
    _table(
        doc,
        HEADERS_USERS,
        [
            (
                u["username"],
                _money(u["net_received"]),
                _money(u["total_debt"]),
                _money(sales.get(uid, 0)),
                u["check_count"],
            )
            for uid, u in data.users_data.items()
        ],
    )
    for u in data.users_data.values():
        if u["checks"]:
            doc.add_paragraph(f"چک‌های {u['username']}:", style="List Bullet")
            for check in u["checks"]:
                doc.add_paragraph(
                    f"تاریخ: {check['date']} - توضیح: {check['note']}", style="List Bullet 2"
                )

    _make_rtl(doc)
    return doc


def content_disposition(start, end):
    """Attachment header with an ASCII fallback name plus the RFC 5987 Persian name."""
    ascii_name = f"financial-report_{slugify(str(start))}_{slugify(str(end))}.docx"
    persian_name = f"گزارش_مالی_{start}_تا_{end}.docx"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(persian_name)}"
