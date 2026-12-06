"""The ticket visibility boundary shared by management queues and reports."""

from sqlalchemy import text


_VISIBLE_TICKET_SQL = """
    tickets.archived_at IS NULL
    AND COALESCE(tickets.custom_fields #> '{support_workspace_visibility,hidden}', 'false'::jsonb)
        IN ('false'::jsonb, 'null'::jsonb)
"""

MANAGEMENT_VISIBLE_TICKET = text(_VISIBLE_TICKET_SQL)


def is_management_ticket_visible(ticket) -> bool:
    """Mirror the SQL scope for a loaded ticket, including malformed legacy flags."""
    fields = getattr(ticket, "custom_fields", None)
    visibility = fields.get("support_workspace_visibility") if isinstance(fields, dict) else None
    hidden = visibility.get("hidden") if isinstance(visibility, dict) else None
    return getattr(ticket, "archived_at", None) is None and (hidden is None or hidden is False)


def report_ticket_source(*, visible_only: bool, aliased: bool = False) -> str:
    """Use a filtered ticket relation for SQL aggregates with no result-level redaction."""
    alias = "t" if aliased else "tickets"
    if visible_only:
        return f"(SELECT * FROM tickets WHERE {_VISIBLE_TICKET_SQL}) AS {alias}"
    return "tickets AS t" if aliased else "tickets"
