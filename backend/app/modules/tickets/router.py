
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.modules.orders.models import Order
from app.modules.orders.controller import get_ticket_details
from app.modules.tickets.models import Ticket
from app.modules.tickets.pdf_service import (
    generate_order_pdf,
    generate_ticket_pdf,
)


router = APIRouter(
    prefix="/tickets",
    tags=["Tickets"],
)


def get_authorized_order(
    db: Session,
    order_code: str,
    email: str,
):
    order = db.scalar(
        select(Order).where(
            Order.code == order_code,
            Order.buyer_email == email,
        )
    )

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    return order


@router.get("/orders/{order_code}/pdf")
def download_order_pdf(
    order_code: str,
    email: str = Query(..., min_length=5, max_length=255),
    db: Session = Depends(get_db),
):
    order = get_authorized_order(db, order_code, email)

    tickets = get_ticket_details(db, order.id)

    if not tickets:
        raise HTTPException(
            status_code=404,
            detail="No tickets found for this order",
        )

    pdf = generate_order_pdf(tickets)

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{order.code}.pdf"'
            )
        },
    )


@router.get("/orders/{order_code}/{ticket_id}/pdf")
def download_ticket_pdf(
    order_code: str,
    ticket_id: UUID,
    email: str = Query(..., min_length=5, max_length=255),
    db: Session = Depends(get_db),
):
    order = get_authorized_order(db, order_code, email)

    ticket = db.scalar(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.order_id == order.id,
        )
    )

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    tickets = get_ticket_details(db, order.id)

    ticket_details = next(
        (
            item for item in tickets
            if item["id"] == ticket.id
        ),
        None,
    )

    if ticket_details is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket details not found",
        )

    pdf = generate_ticket_pdf(ticket_details)

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ticket.code}.pdf"'
            )
        },
    )
