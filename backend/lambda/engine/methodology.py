"""The methodology register. Factors read their thresholds from here."""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib
import inspect
import json
import math
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parent / "contracts" / "methodology.json"
_FUNDAMENTALS = _PATH.parent / "fundamentals.json"
_KEYS = {
    "version",
    "universe",
    "factors",
    "composite",
    "screen",
    "fundamentals",
    "backtest",
    "portfolio",
    "leverage",
    "execution",
    "exits",
    "tax",
}
_FACTOR_KEYS = {"id", "group", "direction", "formula", "implementation", "status"}
_STATUSES = {"provisional", "cited", "owner_accepted"}
_NOTE_MAX = 300
_DIRECTIONS = {"higher", "lower"}
_CITATION_KEYS = ("document", "locator", "quote")
_FACTOR_MODULES = ("factors_quality", "factors_value", "factors_trend")
_FILTER_OPS = {">", ">=", "<", "<=", "=="}
_CACHE: tuple[int, dict[str, Any]] | None = None


class MethodologyError(ValueError):
    """The register is missing a required field or breaks a rule."""


def load() -> dict[str, Any]:
    """The bundled register. The file is read again only when it changes."""
    global _CACHE
    stamp = _PATH.stat().st_mtime_ns
    if _CACHE is None or _CACHE[0] != stamp:
        loaded = json.loads(_PATH.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise MethodologyError("register must be an object")
        _CACHE = (stamp, loaded)
    return copy.deepcopy(_CACHE[1])


def validate(doc: dict[str, Any]) -> None:
    """Raise ``MethodologyError`` when the register breaks a rule."""
    unknown = set(doc) - _KEYS
    if unknown:
        raise MethodologyError(f"unknown key {sorted(unknown)[0]}")
    for key in _KEYS:
        if key not in doc:
            raise MethodologyError(f"missing {key}")
    _status(doc["universe"], "universe")
    factors = doc["factors"]
    if not isinstance(factors, list):
        raise MethodologyError("factors must be a list")
    seen: set[str] = set()
    for factor in factors:
        if not isinstance(factor, dict):
            raise MethodologyError("factor must be an object")
        missing = _FACTOR_KEYS - set(factor)
        if missing:
            raise MethodologyError(f"factor missing {sorted(missing)[0]}")
        name = str(factor["id"])
        if name in seen:
            raise MethodologyError(f"duplicate id {name}")
        seen.add(name)
        if factor["direction"] not in _DIRECTIONS:
            raise MethodologyError(f"{name} direction")
        _status(factor, name)
    _status(doc["composite"], "composite")
    _status(doc["screen"], "screen")
    _status(doc["fundamentals"], "fundamentals")
    if doc["fundamentals"].get("unreportedDebt") not in {"zero", "missing"}:
        raise MethodologyError("unreportedDebt")
    weights = doc["composite"].get("groupWeights")
    if not isinstance(weights, dict) or not weights:
        raise MethodologyError("group weights")
    total = sum(float(value) for value in weights.values())
    if abs(total - 1.0) > 1e-9:
        raise MethodologyError("group weights must sum to 1")
    std_devs = doc["composite"].get("winsoriseStdDevs")
    if (
        isinstance(std_devs, bool)
        or not isinstance(std_devs, (int, float))
        or not math.isfinite(std_devs)
        or float(std_devs) <= 0
    ):
        raise MethodologyError("winsoriseStdDevs")
    _share(doc["composite"].get("minFactorsPerGroupShare"))
    _whole(doc["composite"].get("minSectorSize"), "minSectorSize")
    groups = {str(factor["group"]) for factor in factors}
    for name in weights:
        if str(name) not in groups:
            raise MethodologyError(f"group weight {name} has no factor")
    _screen(doc["screen"], {str(factor["id"]) for factor in factors})
    _backtest(doc["backtest"])
    _portfolio(doc["portfolio"])
    _leverage(doc["leverage"])
    _execution(doc["execution"])
    _exits(doc["exits"])
    _tax(doc["tax"])
    _implementations(factors)


def _backtest(block: dict[str, Any]) -> None:
    _status(block, "backtest")
    month = str(block.get("firstScreenMonth") or "")
    if len(month) != 7 or month[4] != "-" or not month[:4].isdigit() or not month[5:].isdigit():
        raise MethodologyError("firstScreenMonth")
    _whole(block.get("portfolioSizeMin"), "portfolioSizeMin")
    _whole(block.get("portfolioSizeMax"), "portfolioSizeMax")
    _whole(block.get("portfolioSize"), "portfolioSize")
    low, high, size = block["portfolioSizeMin"], block["portfolioSizeMax"], block["portfolioSize"]
    if low > high or not low <= size <= high:
        raise MethodologyError("portfolioSize")
    if block.get("weighting") != "equal":
        raise MethodologyError("weighting")
    _whole(block.get("maxNamesPerSector"), "maxNamesPerSector")
    delay = block.get("tradeDelaySessions")
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
        raise MethodologyError("tradeDelaySessions")
    cost = block.get("costBpsPerSide")
    if cost is None or not _number(cost) or float(cost) < 0:
        raise MethodologyError("costBpsPerSide")
    rate = block.get("dividendWithholdingRate")
    if rate is None or not _number(rate) or not 0 <= float(rate) <= 1:
        raise MethodologyError("dividendWithholdingRate")
    if not str(block.get("benchmark") or "").strip() or not str(block.get("cashProxy") or "").strip():
        raise MethodologyError("benchmark")


def _band(value: object, label: str, upper: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= float(value) <= upper:
        raise MethodologyError(label)


def _portfolio(block: dict[str, Any]) -> None:
    _status(block, "portfolio")
    for name in (
        "minPositions",
        "maxPositions",
        "minConvictionToBuy",
    ):
        _whole(block.get(name), name)
    if block["minPositions"] > block["maxPositions"]:
        raise MethodologyError("minPositions")
    multipliers = block.get("convictionMultipliers")
    if not isinstance(multipliers, dict) or not multipliers:
        raise MethodologyError("convictionMultipliers")
    for key, value in multipliers.items():
        if not _number(value) or float(value) <= 0:
            raise MethodologyError(f"convictionMultipliers {key}")
    for name in (
        "maxPositionWeightAtBuy",
        "maxPositionWeightHard",
        "maxSectorWeight",
        "cashBufferWeight",
        "minTradeWeight",
        "maxMonthlyTurnover",
    ):
        _band(block.get(name), name, 1.0)
    if float(block["maxPositionWeightAtBuy"]) > float(block["maxPositionWeightHard"]):
        raise MethodologyError("maxPositionWeightAtBuy")


def _leverage(block: dict[str, Any]) -> None:
    from limits import HARD_LEVERAGE_CAP

    _status(block, "leverage")
    _band(block.get("hardCap"), "hardCap", HARD_LEVERAGE_CAP)
    if float(block["hardCap"]) <= 0:
        raise MethodologyError("hardCap")
    levels = block.get("levels")
    if not isinstance(levels, list) or not levels:
        raise MethodologyError("levels")
    numbers = [float(item) for item in levels]
    if numbers != sorted(numbers) or numbers[0] != 1.0 or numbers[-1] > HARD_LEVERAGE_CAP:
        raise MethodologyError("levels")
    raw_up = block.get("stepUp")
    raw_down = block.get("stepDown")
    step_up: dict[str, Any] = raw_up if isinstance(raw_up, dict) else {}
    step_down: dict[str, Any] = raw_down if isinstance(raw_down, dict) else {}
    _band(step_up.get("maxBenchmarkVolatility20"), "maxBenchmarkVolatility20", 10.0)
    _band(step_up.get("maxPortfolioDrawdown"), "maxPortfolioDrawdown", 1.0)
    _band(step_down.get("toOneAtPortfolioDrawdown"), "toOneAtPortfolioDrawdown", 1.0)
    _band(step_down.get("toOneAtBenchmarkVolatility20"), "toOneAtBenchmarkVolatility20", 10.0)
    _band(block.get("trimWhenAboveLevelBy"), "trimWhenAboveLevelBy", 1.0)
    _band(block.get("haltBuysAtPortfolioDrawdown"), "haltBuysAtPortfolioDrawdown", 1.0)
    _band(block.get("marginRateAnnual"), "marginRateAnnual", 1.0)
    pair = step_up.get("requireSmaFastAboveSlow")
    if not isinstance(pair, list) or len(pair) != 2 or int(pair[0]) >= int(pair[1]):
        raise MethodologyError("requireSmaFastAboveSlow")


def _execution(block: dict[str, Any]) -> None:
    _status(block, "execution")
    if block.get("orderType") != "market" or block.get("timeInForce") != "day":
        raise MethodologyError("orderType")
    if block.get("wholeSharesOnly") is not True:
        raise MethodologyError("wholeSharesOnly")
    _band(block.get("maxOrderWeight"), "maxOrderWeight", 1.0)
    _whole(block.get("maxOrdersPerDay"), "maxOrdersPerDay")
    if str(block.get("holdExecuteTime") or "") != "09:45":
        raise MethodologyError("holdExecuteTime")
    if block.get("holdExecuteTimeZone") != "America/New_York":
        raise MethodologyError("holdExecuteTimeZone")
    _whole(block.get("holdExpiresAfterSessions"), "holdExpiresAfterSessions")
    _band(block.get("maxPriceMoveSinceProposal"), "maxPriceMoveSinceProposal", 1.0)


def _exits(block: dict[str, Any]) -> None:
    _status(block, "exits")
    _band(block.get("reviewAtLossFromCost"), "reviewAtLossFromCost", 1.0)
    _whole(block.get("maxSingleNameDebatesPerDay"), "maxSingleNameDebatesPerDay")


def _tax(block: dict[str, Any]) -> None:
    _status(block, "tax")
    _band(block.get("dividendWithholdingRate"), "dividendWithholdingRate", 1.0)
    estate = block.get("estate")
    if not isinstance(estate, dict):
        raise MethodologyError("estate")
    _whole(estate.get("exemptionUsd"), "exemptionUsd")
    _whole(estate.get("creditUsd"), "creditUsd")
    brackets = estate.get("brackets")
    if not isinstance(brackets, list) or not brackets:
        raise MethodologyError("brackets")
    previous = -1.0
    for row in brackets:
        if not isinstance(row, dict) or not _number(row.get("rate")) or not _number(row.get("base")):
            raise MethodologyError("brackets")
        over = float(row["over"])
        if over < previous:
            raise MethodologyError("brackets")
        previous = over


def implementation(path: str) -> Any:
    """The factor function named by ``module.function``."""
    return _callable(path)


def _share(value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= float(value) <= 1:
        raise MethodologyError("minFactorsPerGroupShare")


def _whole(value: object, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise MethodologyError(label)


def _number(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float))


def _screen(screen: dict[str, Any], factor_ids: set[str]) -> None:
    _whole(screen.get("shortlistSize"), "shortlistSize")
    filters = screen.get("hardFilters")
    if not isinstance(filters, list) or not filters:
        raise MethodologyError("hard filters")
    known = _snapshot_fields() | factor_ids
    for rule in filters:
        if not isinstance(rule, dict):
            raise MethodologyError("hard filter")
        field = str(rule.get("field") or "")
        if field not in known:
            raise MethodologyError(f"unknown screen field {field}")
        if rule.get("op") not in _FILTER_OPS or not _number(rule.get("value")):
            raise MethodologyError(f"hard filter {field}")


def _snapshot_fields() -> set[str]:
    raw = json.loads(_FUNDAMENTALS.read_text(encoding="utf-8"))
    names: set[str] = {"marketCap", "enterpriseValue"}
    for field in raw.get("flows") or {}:
        names.add(f"{field}_ttm")
    for field in raw.get("stocks") or {}:
        names.add(str(field))
        names.add(f"{field}_avg")
    return names


def _implementations(factors: list[dict[str, Any]]) -> None:
    named: set[str] = set()
    for factor in factors:
        path = str(factor["implementation"])
        named.add(path)
        function = _callable(path)
        params = factor.get("parameters") or {}
        if not isinstance(params, dict):
            raise MethodologyError(f"{factor['id']} parameters")
        for name in _parameters_read(function):
            if not _number(params.get(name)):
                raise MethodologyError(f"{factor['id']} missing {name}")
    for module_name in _FACTOR_MODULES:
        module = importlib.import_module(module_name)
        for name, value in vars(module).items():
            if name.startswith("_") or not callable(value) or getattr(value, "__module__", None) != module_name:
                continue
            if f"{module_name}.{name}" not in named:
                raise MethodologyError(f"unregistered {module_name}.{name}")


def unreported_debt() -> str:
    """The debt policy. Read from the cached register so a snapshot does not copy the file."""
    load()
    if _CACHE is None:
        return ""
    block = _CACHE[1].get("fundamentals") if isinstance(_CACHE[1], dict) else {}
    policy = block.get("unreportedDebt") if isinstance(block, dict) else ""
    return str(policy or "")


def _parameters_read(function: Any) -> list[str]:
    """Parameter names read from the mapping passed as the second argument.

    ``params["name"]``, ``params.get("name")``, and an alias of that mapping
    all count. The source file is the check.
    """
    try:
        tree = ast.parse(inspect.getsource(function))
    except (OSError, TypeError) as exc:
        raise MethodologyError(f"{getattr(function, '__name__', 'factor')} source") from exc
    func = next((node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)), None)
    names = _param_names(func)
    found: list[str] = []
    for node in ast.walk(func or tree):
        key = _param_key(node, names)
        if key and key not in found:
            found.append(key)
    return found


def _param_names(func: ast.FunctionDef | None) -> set[str]:
    names = {"params"}
    if func is not None and len(func.args.args) >= 2:
        names.add(func.args.args[1].arg)
    changed = True
    while changed and func is not None:
        changed = False
        for node in ast.walk(func):
            if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                continue
            target = node.targets[0]
            if isinstance(target, ast.Name) and isinstance(node.value, ast.Name) and node.value.id in names:
                if target.id not in names:
                    names.add(target.id)
                    changed = True
    return names


def _param_key(node: ast.AST, names: set[str]) -> str | None:
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in names:
        if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            return node.slice.value
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != "get":
        return None
    if not isinstance(node.func.value, ast.Name) or node.func.value.id not in names or not node.args:
        return None
    key = node.args[0]
    if isinstance(key, ast.Constant) and isinstance(key.value, str):
        return key.value
    return None


def _callable(path: str) -> Any:
    module_name, separator, func_name = path.partition(".")
    if not separator or not module_name.isidentifier() or not func_name.isidentifier():
        raise MethodologyError(f"unknown implementation {path}")
    try:
        function = getattr(importlib.import_module(module_name), func_name)
    except (ImportError, AttributeError) as exc:
        raise MethodologyError(f"unknown implementation {path}") from exc
    if not callable(function):
        raise MethodologyError(f"unknown implementation {path}")
    return function


def register_hash(doc: dict[str, Any]) -> str:
    """First 16 hex characters of the canonical register."""
    payload = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


_NOTE_KEYS = frozenset({"status", "acceptedNote", "citation", "confirmed", "name"})


def scoring_hash(doc: dict[str, Any]) -> str:
    """Hash of what changes a score or a backtest.

    Reported factors, citations, and notes are left out. A change to a
    scored formula, a weight, a screen rule, or a backtest setting is not.
    """
    return register_hash(_scoring_view(doc))


def _scoring_view(doc: dict[str, Any]) -> dict[str, Any]:
    weights = (doc.get("composite") or {}).get("groupWeights") or {}
    factors = []
    for item in doc.get("factors") or []:
        if not isinstance(item, dict) or item.get("group") not in weights:
            continue
        kept = {}
        for key in ("id", "direction", "formula", "parameters", "definitions", "implementation"):
            if key in item:
                kept[key] = item[key]
        factors.append(kept)

    def bare(block: object) -> dict[str, Any]:
        if not isinstance(block, dict):
            return {}
        return {key: value for key, value in block.items() if key not in _NOTE_KEYS}

    return {
        "factors": factors,
        "composite": bare(doc.get("composite")),
        "screen": bare(doc.get("screen")),
        "universe": bare(doc.get("universe")),
        "fundamentals": bare(doc.get("fundamentals")),
        "backtest": bare(doc.get("backtest")),
    }


def factor(factor_id: str) -> dict[str, Any]:
    """One factor from the bundled register."""
    found = next((item for item in load()["factors"] if item.get("id") == factor_id), None)
    if found is None:
        raise MethodologyError(f"unknown factor {factor_id}")
    return found


def parameter(factor_id: str, name: str) -> Any:
    """One parameter of a factor."""
    values = factor(factor_id).get("parameters") or {}
    if name not in values:
        raise MethodologyError(f"{factor_id} missing {name}")
    return values[name]


def composite() -> dict[str, Any]:
    """The composite block."""
    return load()["composite"]


def screen() -> dict[str, Any]:
    """The screen block."""
    return load()["screen"]


def universe() -> dict[str, Any]:
    """The universe block."""
    return load()["universe"]


def _status(item: dict[str, Any], label: str) -> None:
    status = item.get("status") if isinstance(item, dict) else None
    if status not in _STATUSES:
        raise MethodologyError(f"{label} status")
    if status == "owner_accepted":
        note = item.get("acceptedNote") if isinstance(item, dict) else None
        if not isinstance(note, str) or not note.strip() or len(note) > _NOTE_MAX:
            raise MethodologyError(f"{label} accepted note")
        if item.get("citation") is not None:
            _citation(item, label, cited=False)
        return
    if status == "cited":
        _citation(item, label, cited=True)


def _citation(item: dict[str, Any], label: str, *, cited: bool) -> None:
    citation = item.get("citation")
    missing = f"{label} cited without a citation" if cited else f"{label} citation"
    if not isinstance(citation, dict):
        raise MethodologyError(missing)
    for key in _CITATION_KEYS:
        value = citation.get(key)
        if not isinstance(value, str) or not value.strip():
            raise MethodologyError(missing)
    if len(citation["quote"]) > 200:
        raise MethodologyError(f"{label} citation quote")
