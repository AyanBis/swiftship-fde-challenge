"""Order-to-tracking and order-to-invoice deterministic matching helpers."""

import uuid
from collections import defaultdict

from app.models.logistics import Invoice, Order, TrackingEvent


def build_order_tracking_index(
    orders: list[Order],
    events: list[TrackingEvent],
) -> tuple[dict[uuid.UUID, list[TrackingEvent]], list[TrackingEvent]]:
    """Group tracking events by order_id sorted chronologically by event_timestamp.

    Out-of-order webhooks are ordered by event_timestamp (operational chronology),
    not received_at (webhook arrival order). Events without a matching order are
    returned separately as orphan tracking events.
    """
    order_by_tracking = {
        o.tracking_number: o.id for o in orders if o.tracking_number
    }
    by_order: dict[uuid.UUID, list[TrackingEvent]] = defaultdict(list)
    orphans: list[TrackingEvent] = []

    for evt in events:
        target_order_id = evt.order_id or order_by_tracking.get(evt.tracking_number)
        if target_order_id is None:
            orphans.append(evt)
        else:
            by_order[target_order_id].append(evt)

    for order_id in by_order:
        by_order[order_id].sort(
            key=lambda e: (e.event_timestamp, e.received_at, str(e.id))
        )

    return dict(by_order), orphans


def build_order_invoice_index(
    orders: list[Order],
    invoices: list[Invoice],
) -> tuple[dict[uuid.UUID, list[Invoice]], list[Invoice]]:
    """Group invoices by order_id sorted deterministically by invoice_date and source_invoice_id."""
    order_by_tracking = {
        o.tracking_number: o.id for o in orders if o.tracking_number
    }
    order_by_source_id = {o.source_order_id: o.id for o in orders}

    by_order: dict[uuid.UUID, list[Invoice]] = defaultdict(list)
    orphans: list[Invoice] = []

    for inv in invoices:
        target_order_id = (
            inv.order_id
            or order_by_tracking.get(inv.tracking_number)
            or (order_by_source_id.get(inv.source_order_id) if inv.source_order_id else None)
        )
        if target_order_id is None:
            orphans.append(inv)
        else:
            by_order[target_order_id].append(inv)

    for order_id in by_order:
        by_order[order_id].sort(key=lambda i: (i.invoice_date, i.source_invoice_id))

    return dict(by_order), orphans
