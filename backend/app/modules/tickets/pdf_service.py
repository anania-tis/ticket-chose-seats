
import base64
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def build_ticket_elements(ticket: dict) -> list:
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "TicketTitle",
        parent=styles["Title"],
        fontSize=20,
        textColor=colors.HexColor("#17365D"),
        spaceAfter=12,
    )

    elements = [
        Paragraph("BILHETE DE ENTRADA", title_style),
        Paragraph(ticket["event_name"], styles["Heading2"]),
        Spacer(1, 8 * mm),
    ]

    event_date = ticket["event_date"].strftime(
        "%d/%m/%Y às %H:%M"
    )

    ticket_data = [
        ["Comprador", ticket["buyer_name"]],
        ["Evento", ticket["event_name"]],
        ["Local", ticket["venue"]],
        ["Data", event_date],
        ["Sector", ticket["sector"]],
        ["Fila", ticket["row"]],
        ["Lugar", str(ticket["seat_number"])],
        ["Código", ticket["code"]],
        ["Preço", f"{ticket['price_cents'] / 100:,.2f} Kz"],
    ]

    table = Table(ticket_data, colWidths=[45 * mm, 110 * mm])

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8EEF5")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    elements.extend([
        table,
        Spacer(1, 10 * mm),
    ])

    qr_data = ticket["qr_code"].split(",", 1)[1]
    qr_bytes = base64.b64decode(qr_data)

    qr_image = Image(
        BytesIO(qr_bytes),
        width=45 * mm,
        height=45 * mm,
    )

    elements.extend([
        Paragraph("QR Code de validação", styles["Heading3"]),
        qr_image,
        Spacer(1, 5 * mm),
        Paragraph(
            "Apresente este bilhete na entrada do evento.",
            styles["Normal"],
        ),
    ])

    return elements


def generate_ticket_pdf(ticket: dict) -> bytes:
    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    document.build(build_ticket_elements(ticket))

    return buffer.getvalue()


def generate_order_pdf(tickets: list[dict]) -> bytes:
    if not tickets:
        raise ValueError("The order has no tickets")

    buffer = BytesIO()
    elements = []

    for index, ticket in enumerate(tickets):
        if index > 0:
            elements.append(PageBreak())

        elements.extend(build_ticket_elements(ticket))

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    document.build(elements)

    return buffer.getvalue()
