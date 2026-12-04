"""A brief is built from records. The model does not write the email."""

from __future__ import annotations

import html
from typing import Any


def compile(date: str, kind: str, view: dict[str, Any]) -> dict[str, Any]:
    """Sections of plain items. Amounts in dollars are not included."""
    planned = list(view.get("planned") or [])
    count = len(planned)
    if count:
        headline = f"{count} orders planned for the next session at 09:45 New York time"
    else:
        headline = "No action today"
    return {
        "date": date,
        "kind": kind,
        "headline": headline,
        "planned": planned,
        "executed": list(view.get("executed") or []),
        "portfolio": dict(view.get("portfolio") or {}),
        "watch": list(view.get("watch") or []),
        "system": dict(view.get("system") or {}),
        "rebalance": list(view.get("rebalance") or []) if kind == "rebalance" else [],
    }


def subject(brief: dict[str, Any]) -> str:
    """The subject line. It names the date and whether anything is planned."""
    planned = brief.get("planned") or []
    if planned:
        word = "order" if len(planned) == 1 else "orders"
        return f"findingalpha {brief['date']}: {len(planned)} {word} planned"
    return f"findingalpha {brief['date']}: no action"


def render_text(brief: dict[str, Any]) -> str:
    lines = [brief["headline"], ""]
    for item in brief.get("planned") or []:
        lines.append(f"{item.get('symbol')} {item.get('side')} {item.get('reason')}")
    return "\n".join(lines)


def render_html(brief: dict[str, Any]) -> str:
    """One column. Every value is escaped, so a thesis cannot become markup."""
    parts = ["<div>", f"<p>{html.escape(str(brief.get('headline') or ''))}</p>", "<ul>"]
    for item in brief.get("planned") or []:
        text = f"{item.get('symbol')} {item.get('side')} {item.get('reason')} {item.get('thesis') or ''}"
        parts.append(f"<li>{html.escape(text)}</li>")
    parts.extend(["</ul>", "</div>"])
    return "".join(parts)


def store_brief(brief: dict[str, Any], records: Any) -> None:
    kind = "REBALANCE" if brief["kind"] == "rebalance" else "DAILY"
    records.put(
        {
            "pk": f"BRIEF#{brief['date']}",
            "sk": kind,
            "gsi1pk": "BRIEFS",
            "gsi1sk": f"{brief['date']}#{kind}",
            **brief,
        }
    )
