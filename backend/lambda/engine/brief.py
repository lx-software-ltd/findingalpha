"""A brief is built from records. The model does not write the email."""

from __future__ import annotations

import html
import os
from typing import Any

_MARKS = ("sendStartedAt", "sentAt", "messageId", "sendError")
_PORTFOLIO_LABELS = (
    ("returnSinceStart", "Return since start"),
    ("returnThisMonth", "Return this month"),
    ("benchmark", "SPY"),
    ("level", "Leverage level"),
    ("gross", "Gross exposure"),
    ("drawdown", "Drawdown"),
    ("positions", "Positions"),
    ("status", "Book"),
)


def compile(date: str, kind: str, view: dict[str, Any]) -> dict[str, Any]:
    """Sections of plain items. Amounts in dollars are not included."""
    planned = list(view.get("planned") or [])
    count = len(planned)
    if count:
        word = "order" if count == 1 else "orders"
        headline = f"{count} {word} planned for the next session at 09:45 New York time"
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
    from mail_kit.subjects import internal_subject

    planned = brief.get("planned") or []
    label = "Rebalance brief" if brief.get("kind") == "rebalance" else "Daily brief"
    area = f"{label} {brief['date']}"
    if planned:
        word = "order" if len(planned) == 1 else "orders"
        happened = f"{len(planned)} {word} planned"
    else:
        happened = "no action"
    return internal_subject("Finding Alpha", area, happened)


def sections(brief: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Titled lines shared by the text and the HTML body."""
    found: list[tuple[str, list[str]]] = [
        ("Planned", [_planned_line(item) for item in brief.get("planned") or []]),
        ("Last session", [_executed_line(item) for item in brief.get("executed") or []]),
        ("Portfolio", _portfolio_lines(brief.get("portfolio") or {})),
        (
            "Watch",
            [
                str(item.get("text") or item) if isinstance(item, dict) else str(item)
                for item in brief.get("watch") or []
            ],
        ),
        ("System", _system_lines(brief.get("system") or {})),
    ]
    if brief.get("kind") == "rebalance":
        found.append(("Rebalance", [_rebalance_line(item) for item in brief.get("rebalance") or []]))
    return [(title, lines) for title, lines in found if lines]


def render_text(brief: dict[str, Any]) -> str:
    lines = [str(brief["headline"]), ""]
    for title, items in sections(brief):
        lines.append(f"{title}:")
        lines.extend(f"- {item}" for item in items)
        lines.append("")
    link = _link()
    if link:
        lines.append(f"Dashboard: {link}")
    return "\n".join(lines).rstrip() + "\n"


def render_html(brief: dict[str, Any]) -> str:
    """One column. Every value is escaped, so a thesis cannot become markup."""
    style = "font-family:Arial,sans-serif;max-width:640px"
    parts = [f'<div style="{style}">', f"<p><strong>{html.escape(str(brief.get('headline') or ''))}</strong></p>"]
    for title, items in sections(brief):
        parts.append(f"<h3>{html.escape(title)}</h3><ul>")
        parts.extend(f"<li>{html.escape(item)}</li>" for item in items)
        parts.append("</ul>")
    link = _link()
    if link:
        safe = html.escape(link, quote=True)
        parts.append(f'<p><a href="{safe}">Open the dashboard</a></p>')
    parts.append("</div>")
    return "".join(parts)


def store_brief(brief: dict[str, Any], records: Any) -> None:
    """Save the brief. A brief compiled again keeps its send marks, so it is not sent twice."""
    kind = "REBALANCE" if brief["kind"] == "rebalance" else "DAILY"
    current = records.get(f"BRIEF#{brief['date']}", kind) or {}
    item = {
        "pk": f"BRIEF#{brief['date']}",
        "sk": kind,
        "gsi1pk": "BRIEFS",
        "gsi1sk": f"{brief['date']}#{kind}",
        **brief,
    }
    for mark in _MARKS:
        if current.get(mark):
            item[mark] = current[mark]
    records.put(item)


def _planned_line(item: dict[str, Any]) -> str:
    words = [str(item.get("symbol") or ""), str(item.get("side") or ""), _reason(item.get("reason"))]
    if item.get("weight"):
        words.append(f"{item['weight']} of the book")
    if item.get("thesis"):
        words.append(f"- {item['thesis']}")
    return " ".join(word for word in words if word)


def _executed_line(item: dict[str, Any]) -> str:
    return " ".join(str(item.get(key) or "") for key in ("symbol", "side", "status") if item.get(key))


def _portfolio_lines(portfolio: dict[str, Any]) -> list[str]:
    return [f"{label}: {portfolio[key]}" for key, label in _PORTFOLIO_LABELS if portfolio.get(key) not in (None, "")]


def _system_lines(system: dict[str, Any]) -> list[str]:
    lines = [f"Failed job: {item}" for item in system.get("failedJobs") or []]
    lines.extend(f"Breaker tripped: {item}" for item in system.get("breakers") or [])
    off = system.get("switchesOff") or []
    if off:
        lines.append("Switches off: " + ", ".join(str(item) for item in off))
    if system.get("paperDays") is not None:
        lines.append(f"Days of paper trading: {system['paperDays']}")
    if system.get("modelSpend"):
        lines.append(f"Model spend: {system['modelSpend']}")
    if system.get("proposal"):
        lines.append(f"Rebalance proposal: {system['proposal']}")
    return lines


def _rebalance_line(item: dict[str, Any]) -> str:
    kind = str(item.get("kind") or "")
    text = str(item.get("text") or "")
    if kind in {"entering", "leaving"}:
        return f"{kind.capitalize()} {item.get('symbol')}: {text}".rstrip(": ")
    if kind == "decisions":
        return f"Committee decisions: {text}"
    return text


def _reason(value: Any) -> str:
    return str(value or "").replace("_", " ")


def dashboard_link() -> str:
    """HTTPS dashboard URL, or empty when the origin is not set."""
    origin = os.environ.get("ADMIN_WEB_ORIGIN", "").strip().rstrip("/")
    if not origin.startswith("https://"):
        return ""
    return f"{origin}/portfolio"


def _link() -> str:
    return dashboard_link()
