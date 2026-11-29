"""One committee run. Analyst, then debate, one company at a time, resumable."""

from __future__ import annotations

import logging
from typing import Any, Callable

import committee_contract
import committee_prompts
import committee_runtime
import committee_schema
import doctrine
import fact_sheet
import llm_budget
import timeutil

logger = logging.getLogger(__name__)

_FINISHED = {"succeeded", "stopped_budget"}
Chat = Callable[[list[dict[str, str]], str, str], Any]


def complete_role(
    role: str,
    messages: list[dict[str, str]],
    chat: Chat,
    budget: Any,
    enabled: Callable[[], bool],
    models: dict[str, str],
    meta: dict[str, Any],
    symbol: str,
    halted: dict[str, str],
    validate: Callable[[dict[str, Any]], tuple[dict[str, Any], list[str]]],
) -> tuple[str | None, dict[str, Any], list[str]]:
    """Ask one role, retry once, and return the text, the clean object, and the errors."""
    return _role(role, messages, chat, budget, enabled, models, meta, symbol, halted, validate)


def run(
    run_id: str,
    context: Any = None,
    *,
    symbols: list[str] | None = None,
    held: list[str] | None = None,
    write_thesis: bool = True,
    rebalance: bool = False,
    chat: Chat | None = None,
    budget: Any = None,
    enabled: Callable[[], bool] | None = None,
    sheet_for: Callable[[str], dict[str, Any]] | None = None,
    pack: dict[str, Any] | None = None,
    models: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run or resume ``run_id``. A finished run returns without calling a model."""
    import store

    pk = f"COMMITTEE#{run_id}"
    meta = store.get(pk, "META")
    if meta and meta.get("status") in _FINISHED:
        return {"ok": True, "status": meta["status"], "unchanged": True}
    if not meta:
        meta = _open(run_id, symbols, held, write_thesis, rebalance, pack, sheet_for)
    clock = context or committee_runtime.Clock()
    ask = chat or committee_runtime.live_chat
    guard = enabled or committee_runtime.switch_on
    books = budget or llm_budget
    chosen = models or committee_runtime.models()
    halted: dict[str, str] = {}
    wrapped = committee_runtime.HaltClock(clock, halted)

    def analyst(symbol: str) -> None:
        if halted:
            return
        _analyst(meta, str(symbol), ask, books, guard, chosen, sheet_for, halted)

    outcome = _drive(f"committee-analyst-{run_id}", list(meta["symbols"]), analyst, wrapped, {"runId": run_id})
    if halted.get("reason") == "budget":
        return _stop(meta, "stopped_budget")
    if halted.get("reason") == "disabled" or outcome.get("status") in {"paused", "running"}:
        return _leave(meta, outcome)
    if outcome.get("status") != "done":
        return _leave(meta, outcome)
    if "debate" not in meta:
        meta["debate"] = _select(meta)
        store.put(meta)

    def debate(symbol: str) -> None:
        if halted:
            return
        _debate(meta, str(symbol), ask, books, guard, chosen, sheet_for, halted)

    outcome = _drive(f"committee-debate-{run_id}", list(meta["debate"]), debate, wrapped, {"runId": run_id})
    if halted.get("reason") == "budget":
        return _stop(meta, "stopped_budget")
    if outcome.get("status") != "done":
        return _leave(meta, outcome)
    return _stop(meta, "succeeded")


def _open(
    run_id: str,
    symbols: list[str] | None,
    held: list[str] | None,
    write_thesis: bool,
    rebalance: bool,
    pack: dict[str, Any] | None,
    sheet_for: Callable[[str], dict[str, Any]] | None,
) -> dict[str, Any]:
    import store

    names = list(symbols) if symbols is not None else committee_runtime.shortlist()
    holding = list(held) if held is not None else committee_runtime.held()
    ordered = list(dict.fromkeys([*holding, *names]))[: int(committee_contract.load()["stages"]["analystInputSize"])]
    if pack is not None:
        _put_pack(run_id, pack)
    else:
        _pack(run_id)
    stamp = timeutil.now_iso()
    meta = {
        "pk": f"COMMITTEE#{run_id}",
        "sk": "META",
        "runId": run_id,
        "status": "running",
        "symbols": ordered,
        "held": holding,
        "writeThesis": write_thesis,
        "rebalance": rebalance,
        "createdAt": stamp,
        "gsi1pk": "COMMITTEE_RUNS",
        "gsi1sk": stamp,
        "registerHash": committee_runtime.register_hash(sheet_for, ordered),
    }
    store.put(meta)
    return meta


def _analyst(
    meta: dict[str, Any],
    symbol: str,
    chat: Chat,
    budget: Any,
    enabled: Callable[[], bool],
    models: dict[str, str],
    sheet_for: Any,
    halted: dict[str, str],
) -> None:
    sheet = _sheet(symbol, sheet_for, meta)
    bundle = _pack(meta["runId"])
    known = committee_schema.known_ids(sheet, bundle)
    _raw, clean, errors = _role(
        "analyst",
        committee_prompts.analyst_messages(sheet, bundle),
        chat,
        budget,
        enabled,
        models,
        meta,
        symbol,
        halted,
        lambda payload: committee_schema.validate_analyst(payload, known),
    )
    if halted and not clean:
        return
    invalid = bool(errors) or clean.get("verdict") not in {"advance", "reject"}
    if invalid:
        clean = {"verdict": "reject", "score": 1, "thesis": "", "evidence": [], "risks": [], "invalid": True}
    _save_case(meta, symbol, sheet, {"analyst": clean, "analystInvalid": invalid})


def _debate(
    meta: dict[str, Any],
    symbol: str,
    chat: Chat,
    budget: Any,
    enabled: Callable[[], bool],
    models: dict[str, str],
    sheet_for: Any,
    halted: dict[str, str],
) -> None:
    import store

    case = store.get(f"COMMITTEE#{meta['runId']}", f"CASE#{symbol}") or {"symbol": symbol}
    sheet = _sheet(symbol, sheet_for, meta)
    bundle = _pack(meta["runId"])
    raw_analyst = case.get("analyst")
    analyst: dict[str, Any] = raw_analyst if isinstance(raw_analyst, dict) else {}
    known = committee_schema.known_ids(sheet, bundle)
    _bear_raw, bear, _bear_errors = _role(
        "bear",
        committee_prompts.bear_messages(sheet, bundle, analyst),
        chat,
        budget,
        enabled,
        models,
        meta,
        symbol,
        halted,
        lambda payload: committee_schema.validate_bear(payload, known),
    )
    if halted and not bear:
        return
    _chair_raw, chair, chair_errors = _role(
        "chair",
        committee_prompts.chair_messages(sheet, bundle, analyst, bear),
        chat,
        budget,
        enabled,
        models,
        meta,
        symbol,
        halted,
        lambda payload: committee_schema.validate_chair(payload, known, analyst),
    )
    if halted and not chair:
        case["bear"] = bear
        store.put({**case, "pk": f"COMMITTEE#{meta['runId']}", "sk": f"CASE#{symbol}", "symbol": symbol})
        return
    if chair_errors or not chair:
        chair = {**chair, "decision": "avoid", "invalid": True}
    case.update(
        {
            "bear": bear,
            "chair": chair,
            "held": symbol in set(meta.get("held") or []),
            "registerHash": meta.get("registerHash") or sheet.get("registerHash") or "",
        }
    )
    case["citationDetail"] = _citation_detail(bundle, chair.get("citations") or [])
    store.put(case)
    if meta.get("writeThesis") and chair.get("decision"):
        import thesis_store

        thesis_store.apply({**case, "runId": meta["runId"]})


def _role(
    role: str,
    messages: list[dict[str, str]],
    chat: Chat,
    budget: Any,
    enabled: Callable[[], bool],
    models: dict[str, str],
    meta: dict[str, Any],
    symbol: str,
    halted: dict[str, str],
    validate: Callable[[dict[str, Any]], tuple[dict[str, Any], list[str]]],
) -> tuple[str | None, dict[str, Any], list[str]]:
    model = models["analyst"] if role == "analyst" else models["chair"]
    text = _call(role, messages, chat, budget, enabled, model, bool(meta.get("rebalance")), halted)
    if text is None:
        return None, {}, ["missing"]
    _archive(meta["runId"], symbol, role, messages, text)
    clean, errors = _parsed(text, validate)
    if not errors:
        return text, clean, []
    retry = [*messages, {"role": "user", "content": "The previous reply was invalid: " + ", ".join(errors)}]
    second = _call(role, retry, chat, budget, enabled, model, bool(meta.get("rebalance")), halted)
    if second is None:
        return text, clean, errors
    _archive(meta["runId"], symbol, f"{role}-retry", retry, second)
    clean, errors = _parsed(second, validate)
    return second, clean, errors


def _call(
    role: str,
    messages: list[dict[str, str]],
    chat: Chat,
    budget: Any,
    enabled: Callable[[], bool],
    model: str,
    rebalance: bool,
    halted: dict[str, str],
) -> str | None:
    if not enabled():
        halted["reason"] = "disabled"
        return None
    try:
        budget.check(rebalance)
    except llm_budget.BudgetExceeded:
        halted["reason"] = "budget"
        return None
    result = chat(messages, role, model)
    text, usage = (
        result if isinstance(result, tuple) else (str(result), {"cost": 0, "promptTokens": 0, "completionTokens": 0})
    )
    budget.record(usage if isinstance(usage, dict) else {}, role, model)
    return text


def _parsed(
    raw: str | None, validate: Callable[[dict[str, Any]], tuple[dict[str, Any], list[str]]]
) -> tuple[dict[str, Any], list[str]]:
    if raw is None:
        return {}, ["missing"]
    parsed, errors = committee_schema.parse_reply(raw)
    if errors or parsed is None:
        return {}, errors or ["not json"]
    return validate(parsed)


def _select(meta: dict[str, Any]) -> list[str]:
    import store

    size = int(committee_contract.load()["stages"]["debateSize"])
    held = [symbol for symbol in meta.get("held") or [] if symbol in set(meta["symbols"])]
    cases = {str(item.get("symbol")): item for item in store.query_pk(f"COMMITTEE#{meta['runId']}", "CASE#")}
    pool: list[tuple[int, float, str]] = []
    for symbol in meta["symbols"]:
        if symbol in held:
            continue
        analyst = (cases.get(symbol) or {}).get("analyst") or {}
        if analyst.get("verdict") == "advance" and not analyst.get("invalid"):
            pool.append(
                (-int(analyst.get("score") or 0), -float((cases.get(symbol) or {}).get("composite") or 0), symbol)
            )
    pool.sort()
    room = max(size - len(held), 0)
    return [*held, *[symbol for _score, _composite, symbol in pool[:room]]]


def _save_case(meta: dict[str, Any], symbol: str, sheet: dict[str, Any], fields: dict[str, Any]) -> None:
    import store

    current = store.get(f"COMMITTEE#{meta['runId']}", f"CASE#{symbol}") or {
        "pk": f"COMMITTEE#{meta['runId']}",
        "sk": f"CASE#{symbol}",
        "symbol": symbol,
        "composite": _composite(sheet),
        "registerHash": sheet.get("registerHash") or "",
    }
    current.update(fields)
    current["composite"] = _composite(sheet)
    store.put(current)


def _composite(sheet: dict[str, Any]) -> float:
    for fact in sheet.get("facts") or []:
        if fact.get("label") == "Composite":
            try:
                return float(str(fact.get("value")).replace("unknown", "nan"))
            except ValueError:
                return 0.0
    return 0.0


def _sheet(symbol: str, sheet_for: Callable[[str], dict[str, Any]] | None, meta: dict[str, Any]) -> dict[str, Any]:
    if sheet_for is not None:
        return sheet_for(symbol)
    return fact_sheet.build(
        symbol, str(meta.get("createdAt") or "")[:10], register_hash=str(meta.get("registerHash") or "")
    )


def _put_pack(run_id: str, pack: dict[str, Any]) -> None:
    import config
    import s3io

    s3io.put_json(config.data_bucket_name(), f"committee/{run_id}/doctrine.json", pack)


def _citation_detail(pack: dict[str, Any], citations: list[Any]) -> list[dict[str, str]]:
    by_id = {str(item.get("id")): item for item in pack.get("passages") or [] if isinstance(item, dict)}
    return [
        {
            "id": str(ref),
            "document": str(by_id[str(ref)].get("document") or ""),
            "locator": str(by_id[str(ref)].get("locator") or ""),
        }
        for ref in citations
        if str(ref) in by_id
    ]


def _pack(run_id: str) -> dict[str, Any]:
    import config
    import s3io

    key = f"committee/{run_id}/doctrine.json"
    bucket = config.data_bucket_name()
    if s3io.exists(bucket, key):
        loaded = s3io.get_json(bucket, key)
        if isinstance(loaded, dict):
            return loaded
    built = doctrine.pack()
    s3io.put_json(bucket, key, built)
    return built


def _archive(run_id: str, symbol: str, role: str, messages: list[dict[str, str]], text: str) -> None:
    import config
    import s3io

    try:
        s3io.put_json(
            config.data_bucket_name(),
            f"committee/{run_id}/{symbol}/{role}.json",
            {"messages": messages, "response": text},
        )
    except Exception:
        logger.warning("committee prompt archive failed symbol=%s role=%s", symbol, role)


def _drive(
    job: str, items: list[Any], process: Callable[[Any], None], context: Any, params: dict[str, Any]
) -> dict[str, Any]:
    import chunked
    import store

    row = store.get(f"JOB#{job}", "STATE") or {}
    if row.get("status") == "done":
        return {"status": "done", "cursor": len(items), "total": len(items)}
    try:
        return chunked.run(job, items, process, context, params=params)
    except chunked.Busy:
        return {"status": "running", "cursor": 0, "total": len(items)}


def _stop(meta: dict[str, Any], status: str) -> dict[str, Any]:
    import store

    cases = [item for item in store.query_pk(meta["pk"], "CASE#")]
    counts = {"buy": 0, "hold": 0, "avoid": 0, "invalid": 0}
    for case in cases:
        chair = case.get("chair") or {}
        decision = chair.get("decision")
        if decision in counts:
            counts[decision] += 1
        if case.get("analystInvalid") or chair.get("invalid"):
            counts["invalid"] += 1
    meta["status"] = status
    meta["counts"] = counts
    meta["finishedAt"] = timeutil.now_iso()
    store.put(meta)
    return {"ok": status != "stopped_budget", "status": status, "counts": counts, "runId": meta["runId"]}


def _leave(meta: dict[str, Any], outcome: dict[str, Any]) -> dict[str, Any]:
    import store

    meta["status"] = "running"
    store.put(meta)
    return {
        "ok": True,
        "status": outcome.get("status") or "running",
        "cursor": outcome.get("cursor"),
        "total": outcome.get("total"),
        "runId": meta["runId"],
    }
