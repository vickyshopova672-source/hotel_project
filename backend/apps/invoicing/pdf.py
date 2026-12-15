"""An invoice as PDF, in any language of the program.

Issued documents are printed from the data copied into them, so the same document always has the
same contents. Drafts show the present data of the two sides.
"""

from datetime import date
from decimal import Decimal
from functools import cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _
from django.utils.translation import override
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.nomenclatures.models import Country

from .calculation import vat_totals
from .models import Invoice, InvoiceLine, State
from .services import describe_recipient, describe_supplier

FONTS = Path(__file__).parent / "fonts"
WIDTH = A4[0] - 30 * mm
GREY, LINE = colors.HexColor("#5c6370"), colors.HexColor("#c8ccd2")


@cache
def _styles() -> dict[str, ParagraphStyle]:
    pdfmetrics.registerFont(TTFont("Body", FONTS / "DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("Body-Bold", FONTS / "DejaVuSans-Bold.ttf"))
    text = ParagraphStyle("text", fontName="Body", fontSize=8.5, leading=12)
    return {
        "text": text,
        "bold": ParagraphStyle("bold", text, fontName="Body-Bold"),
        "small": ParagraphStyle("small", text, fontSize=7.5, leading=10, textColor=GREY),
        "title": ParagraphStyle("title", text, fontName="Body-Bold", fontSize=15, leading=20),
        "state": ParagraphStyle(
            "state",
            text,
            fontName="Body-Bold",
            fontSize=12,
            leading=18,
            textColor=colors.red,
            alignment=TA_CENTER,
        ),
        "right": ParagraphStyle("right", text, alignment=TA_RIGHT),
        "right_bold": ParagraphStyle("right_bold", text, fontName="Body-Bold", alignment=TA_RIGHT),
    }


def _p(text, style: str = "text") -> Paragraph:
    """What users have typed is never read as markup."""
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), _styles()[style])


def _money(amount: Decimal) -> str:
    return f"{number_format(amount, 2, use_l10n=True)} €"


def _plain(amount: Decimal, least: int) -> str:
    """With ``least`` decimals, or more if they are not zeros."""
    decimals = max(least, -amount.normalize().as_tuple().exponent)
    return number_format(amount, decimals, use_l10n=True)


def _date(value: date | None) -> str:
    return date_format(value, "d.m.Y") if value else ""


def _country(code: str, language: str) -> str:
    country = Country.all_objects.filter(code=code).first()
    return country.name_in(language) if country else code


def _party(title: str, party: dict, language: str) -> list:
    name = party["name"]
    if language != "bg" and party.get("name_latin"):
        name = party["name_latin"]
    city = " ".join(filter(None, [party["postal_code"], party["city"]]))
    address = ", ".join(filter(None, [city, party["address"], _country(party["country"], language)]))
    rows = [
        (_("Company number"), party["eik"]),
        (_("VAT No."), party["vat_number"]),
        (_("Address"), address),
        (_("Manager"), party["manager_name"]),
    ]
    return [_p(title, "small"), _p(name, "bold")] + [
        _p(f"{label}: {value}") for label, value in rows if value
    ]


def _grid(rows: list, widths: list[float], style: list | None = None, **options) -> Table:
    table = Table(rows, colWidths=[width * WIDTH for width in widths], **options)
    padding = [("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), *padding, *(style or [])]))
    return table


def _heading(invoice: Invoice) -> list:
    facts = [
        (_("Issued on"), _date(invoice.issued_on)),
        (_("Date of the tax event"), _date(invoice.tax_event_on)),
    ]
    if invoice.due_on:
        facts.append((_("Pay until"), _date(invoice.due_on)))
    number = f"№ {invoice.full_number}" if invoice.number else ""
    title = [_p(invoice.get_kind_display().upper(), "title"), _p(number, "bold")]
    if invoice.corrects:
        title.append(
            _p(
                _("to invoice No. %(number)s of %(day)s")
                % {"number": invoice.corrects.full_number, "day": _date(invoice.corrects.issued_on)}
            )
        )
        title.append(_p(f"{_('Reason')}: {invoice.correction_reason}"))
    flow = [
        _grid([[title, [_p(f"{label}: {value}", "right") for label, value in facts if value]]], [0.6, 0.4])
    ]
    if invoice.state != State.ISSUED:
        state = _("DRAFT, NOT A DOCUMENT") if invoice.state == State.DRAFT else _("CANCELLED")
        flow.append(_p(state, "state"))
    return flow


def _line_table(invoice: Invoice, lines: list[InvoiceLine], language: str) -> Table:
    heads = [
        ("№", "bold"),
        (_("Description"), "bold"),
        (_("Unit"), "bold"),
        (_("Quantity"), "right_bold"),
        (_("Unit price without VAT"), "right_bold"),
        (_("VAT"), "right_bold"),
        (_("Amount without VAT"), "right_bold"),
    ]
    rows = [[_p(text, style) for text, style in heads]]
    for line in lines:
        rows.append(
            [
                _p(line.position),
                _p(line.description_in(language)),
                _p(line.get_unit_display()),
                _p(_plain(line.quantity, 0), "right"),
                _p(_plain(line.unit_net, 2), "right"),
                _p(f"{_plain(line.vat_rate, 0)}%", "right"),
                _p(_money(line.net), "right"),
            ]
        )
    return _grid(
        rows,
        [0.05, 0.37, 0.12, 0.1, 0.14, 0.07, 0.15],
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f5")),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
        ],
        repeatRows=1,
    )


def _totals(invoice: Invoice, lines: list[InvoiceLine]) -> Table:
    rows = []
    for total in vat_totals(lines):
        rate = f"{_plain(total.rate, 0)}%"
        rows.append((_("Taxable amount, %(rate)s") % {"rate": rate}, total.net, "right"))
        if total.rate:
            rows.append((_("VAT %(rate)s") % {"rate": rate}, total.vat, "right"))
    rows.append((_("Amount to pay"), invoice.total, "right_bold"))
    return _grid(
        [["", _p(label, style), _p(_money(amount), style)] for label, amount, style in rows],
        [0.4, 0.4, 0.2],
        [("LINEABOVE", (1, -1), (-1, -1), 0.8, colors.black)],
    )


def _ending(invoice: Invoice, lines: list[InvoiceLine], supplier: dict, language: str) -> list:
    flow = []
    grounds = sorted({line.vat_ground for line in lines if line.vat_ground})
    if grounds:
        flow.append(_p(f"{_('Ground for not charging VAT')}: {'; '.join(grounds)}"))
    if invoice.payment_method:
        flow.append(_p(f"{_('Payment method')}: {invoice.payment_method.name_in(language)}"))
    if supplier.get("iban"):
        bank = [supplier["bank_name"], f"IBAN {supplier['iban']}"]
        bank += [f"BIC {supplier['bic']}"] if supplier["bic"] else []
        flow.append(_p(f"{_('Bank account')}: {', '.join(bank)}"))
    if invoice.remarks:
        flow.append(_p(invoice.remarks))
    if invoice.state == State.CANCELLED:
        flow.append(_p(f"{_('Reason for the cancellation')}: {invoice.cancellation_reason}"))
    if invoice.issued_by:
        flow += [Spacer(1, 6 * mm), _p(f"{_('Issued by')}: {invoice.issued_by}")]
    return flow


def _page_number(canvas, document) -> None:
    canvas.setFont("Body", 7)
    canvas.setFillColor(GREY)
    canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, str(document.page))


def invoice_pdf(invoice: Invoice, language: str) -> bytes:
    draft = invoice.state == State.DRAFT
    supplier = describe_supplier(invoice.company) if draft else invoice.supplier
    recipient = describe_recipient(invoice.client) if draft else invoice.recipient
    lines = list(invoice.lines.all())
    _styles()
    output = BytesIO()
    with override(language):
        document = SimpleDocTemplate(
            output,
            pagesize=A4,
            leftMargin=15 * mm,
            rightMargin=15 * mm,
            topMargin=15 * mm,
            bottomMargin=16 * mm,
            title=f"{invoice.get_kind_display()} {invoice.full_number}".strip(),
            author=supplier["name"],
        )
        parties = [
            _party(_("Recipient"), recipient, language),
            _party(_("Supplier"), supplier, language),
        ]
        box = [("BOX", (0, 0), (0, 0), 0.5, LINE), ("BOX", (1, 0), (1, 0), 0.5, LINE)]
        box += [("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]
        document.build(
            [
                *_heading(invoice),
                Spacer(1, 5 * mm),
                _grid([parties], [0.5, 0.5], box),
                Spacer(1, 6 * mm),
                _line_table(invoice, lines, language),
                Spacer(1, 3 * mm),
                KeepTogether([_totals(invoice, lines), Spacer(1, 5 * mm)]),
                *_ending(invoice, lines, supplier, language),
            ],
            onFirstPage=_page_number,
            onLaterPages=_page_number,
        )
    return output.getvalue()
