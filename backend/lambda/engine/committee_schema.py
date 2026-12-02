"""Validators for the three committee roles. Unknown keys are dropped."""

from __future__ import annotations

import json
from typing import Any

import committee_contract
import openrouter_client

_ANALYST_VERDICTS = {"advance", "reject"}
_SEVERITY = {"fatal", "serious", "minor"}
_DECISIONS = {"buy", "hold", "avoid"}


def parse_reply(text: str) -> tuple[dict[str, Any] | None, list[str]]:
    """A code fence parses. Extra prose outside the object fails."""
    cleaned = openrouter_client.strip_code_fences(text)
    if not cleaned.startswith("{") or not cleaned.endswith("}"):
        return None, ["extra prose"]
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        return None, ["not json"]
    if not isinstance(value, dict):
        return None, ["not an object"]
    return value, []


def validate_analyst(payload: dict[str, Any], known: set[str]) -> tuple[dict[str, Any], list[str]]:
    limits = committee_contract.load()["limits"]
    errors: list[str] = []
    verdict = payload.get("verdict")
    if verdict not in _ANALYST_VERDICTS:
        errors.append("verdict")
    score = payload.get("score")
    if not _score(score):
        errors.append("score")
    thesis = payload.get("thesis") if isinstance(payload.get("thesis"), str) else ""
    if not thesis or len(thesis) > int(limits["thesisChars"]):
        errors.append("thesis")
    evidence, evidence_errors = _claims(payload.get("evidence"), known, int(limits["claims"]))
    errors.extend(evidence_errors)
    risks, risk_errors = _strings(payload.get("risks"), "risks", int(limits["claims"]))
    errors.extend(risk_errors)
    clean = {"verdict": verdict, "score": score, "thesis": thesis, "evidence": evidence, "risks": risks}
    return clean, errors


def validate_bear(payload: dict[str, Any], known: set[str]) -> tuple[dict[str, Any], list[str]]:
    limits = committee_contract.load()["limits"]
    errors: list[str] = []
    objections, objection_errors = _claims(payload.get("objections"), known, int(limits["claims"]))
    errors.extend(objection_errors)
    breakers, breaker_errors = _strings(payload.get("thesisBreakers"), "thesisBreakers", int(limits["claims"]))
    errors.extend(breaker_errors)
    severity = payload.get("severity")
    if severity not in _SEVERITY:
        errors.append("severity")
    return {"objections": objections, "thesisBreakers": breakers, "severity": severity}, errors


def validate_chair(
    payload: dict[str, Any],
    known: set[str],
    analyst: dict[str, Any] | None = None,
    sheet: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    limits = committee_contract.load()["limits"]
    errors: list[str] = []
    decision = payload.get("decision")
    if decision not in _DECISIONS:
        errors.append("decision")
    conviction = payload.get("conviction")
    if not _score(conviction):
        errors.append("conviction")
    thesis = payload.get("thesis") if isinstance(payload.get("thesis"), str) else ""
    if not thesis or len(thesis) > int(limits["thesisChars"]):
        errors.append("thesis")
    criteria, criteria_errors = _kill(payload.get("killCriteria"))
    errors.extend(criteria_errors)
    qualitative, qualitative_errors = _strings(
        payload.get("qualitativeKillCriteria"),
        "qualitativeKillCriteria",
        int(limits["qualitativeKillCriteria"]),
    )
    errors.extend(qualitative_errors)
    citations = payload.get("citations")
    citation_ids: list[str] = []
    if not isinstance(citations, list):
        errors.append("citations")
    else:
        for ref in citations:
            if not isinstance(ref, str) or ref not in known or not ref.startswith("K"):
                errors.append("citations")
                break
            citation_ids.append(ref)
    rationale = payload.get("rationale") if isinstance(payload.get("rationale"), str) else ""
    if not rationale or len(rationale) > int(limits["thesisChars"]):
        errors.append("rationale")
    if decision == "buy":
        if not citation_ids:
            errors.append("buy citations")
        if _fact_refs(analyst) < 2:
            errors.append("buy facts")
        if not criteria:
            errors.append("buy kill criteria")
    refusal = buy_refusal_error(sheet, decision)
    if refusal:
        errors.append(refusal)
    clean = {
        "decision": decision,
        "conviction": conviction,
        "thesis": thesis,
        "killCriteria": criteria,
        "qualitativeKillCriteria": qualitative,
        "citations": citation_ids,
        "rationale": rationale,
    }
    return clean, errors


def known_ids(sheet: dict[str, Any], pack: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    for key in ("facts", "prices", "filings", "news"):
        for item in sheet.get(key) or []:
            if isinstance(item, dict) and item.get("id"):
                found.add(str(item["id"]))
    for key in ("passages", "lessons"):
        for item in pack.get(key) or []:
            if isinstance(item, dict) and item.get("id"):
                found.add(str(item["id"]))
    return found


def _score(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5


def _claims(value: Any, known: set[str], limit: int) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(value, list) or len(value) > limit:
        return [], ["claims"]
    clean: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("claim"), str) or not item["claim"]:
            errors.append("claim")
            continue
        refs = item.get("refs")
        if not isinstance(refs, list) or not refs:
            continue
        if any(not isinstance(ref, str) or ref not in known for ref in refs):
            errors.append("refs")
            continue
        clean.append({"claim": item["claim"], "refs": list(refs)})
    if value and not clean and not errors:
        errors.append("refs")
    return clean, errors


def _strings(value: Any, name: str, limit: int) -> tuple[list[str], list[str]]:
    if not isinstance(value, list) or len(value) > limit:
        return [], [name]
    if any(not isinstance(item, str) or not item for item in value):
        return [], [name]
    return list(value), []


def _kill(value: Any) -> tuple[list[dict[str, Any]], list[str]]:
    contract = {item["id"]: item for item in committee_contract.load()["killCriteria"]}
    if not isinstance(value, list):
        return [], ["killCriteria"]
    clean: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in value:
        if not isinstance(item, dict) or item.get("id") not in contract:
            errors.append("killCriteria")
            if isinstance(item, dict):
                errors.append(f"killCriteria {item.get('id')} is not a listed id")
            continue
        threshold = item.get("threshold")
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            errors.append("threshold")
            continue
        rule = contract[str(item["id"])]
        if not (float(rule["min"]) <= float(threshold) <= float(rule["max"])):
            errors.append("threshold")
            low, high = rule["min"], rule["max"]
            errors.append(f"threshold {item['id']} was {threshold}, outside {low} to {high}")
            continue
        clean.append({"id": item["id"], "threshold": threshold})
    return clean, errors


def buy_refusal_error(sheet: dict[str, Any] | None, decision: Any) -> str | None:
    """A buy is refused only when every listed year-on-year fact is a negative percent."""
    if decision != "buy" or not isinstance(sheet, dict):
        return None
    labels = _refusal_labels()
    if len(labels) < 2:
        return None
    found: list[str] = []
    for label in labels:
        value = _labeled(sheet, label)
        if not _negative_percent(value):
            return None
        found.append(f"{label} was {value}")
    return "buyRefusal " + ". ".join(found)


def settle_chair(chair: dict[str, Any], errors: list[str], *, held: bool) -> dict[str, Any]:
    """Keep a clean reply. A refused buy is avoid, or hold when the name is already held."""
    if chair and not errors:
        return chair
    refusal = bool(chair) and chair.get("decision") == "buy" and bool(errors)
    if refusal and all(str(item).startswith("buyRefusal") for item in errors):
        return {**chair, "decision": "hold" if held else "avoid", "buyRefused": True}
    return {**chair, "decision": "avoid", "invalid": True}


def _refusal_labels() -> list[str]:
    raw = committee_contract.load().get("buyRefusal") or {}
    facts = raw.get("facts") if isinstance(raw, dict) else None
    if not isinstance(facts, list):
        return []
    return [str(item) for item in facts if isinstance(item, str) and item]


def _labeled(sheet: dict[str, Any], label: str) -> str | None:
    for fact in sheet.get("facts") or []:
        if isinstance(fact, dict) and fact.get("label") == label:
            value = fact.get("value")
            return str(value) if value is not None else None
    return None


def _negative_percent(value: str | None) -> bool:
    if not isinstance(value, str) or not value.endswith("%"):
        return False
    try:
        return float(value[:-1].strip()) < 0
    except ValueError:
        return False


def _fact_refs(analyst: dict[str, Any] | None) -> int:
    """Distinct fact ids. Repeating ``F1`` does not count as a second fact."""
    if not analyst:
        return 0
    found: set[str] = set()
    for item in analyst.get("evidence") or []:
        if not isinstance(item, dict):
            continue
        for ref in item.get("refs") or []:
            if isinstance(ref, str) and ref.startswith("F"):
                found.add(ref)
    return len(found)
