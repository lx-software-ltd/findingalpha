"""Scheduled and manual jobs. Each job records its own run."""

from __future__ import annotations

from typing import Any, Callable

import ingest_jobs
import job_runs
from http_common import _log_event

# Jobs with no kill switch. Later milestones add a switch name here.
SWITCHES: dict[str, str] = {
    "ingest_daily": "ingestEnabled",
    "weekly_refresh": "ingestEnabled",
    "backfill_prices": "ingestEnabled",
    "backfill_fundamentals": "ingestEnabled",
    "screen": "ingestEnabled",
    "backfill_monthly_stats": "ingestEnabled",
    "backtest": "ingestEnabled",
    "monthly_rebalance": "committeeEnabled",
    "monthly_review": "committeeEnabled",
    "reconcile": "tradingEnabled",
    "daily_check": "tradingEnabled",
    "execute_holds": "tradingEnabled",
    "post_trade": "tradingEnabled",
    "broker_smoke": "tradingEnabled",
    "broker_setup": "tradingEnabled",
    "brief_send": "briefEmailEnabled",
}

Handler = Callable[..., dict[str, Any]]


def _noop(_event: dict[str, Any], _run: job_runs.JobRun, _context: Any = None) -> dict[str, Any]:
    return {"ok": True}


def _may_resume(job: str) -> bool:
    switch = switch_for(job)
    if not switch:
        return True
    import kill_switch

    return kill_switch.is_enabled(switch)


def _tick(_event: dict[str, Any], _run: job_runs.JobRun, _context: Any = None) -> dict[str, Any]:
    import chunked

    outcome = chunked.resume_stalled(enabled=_may_resume)
    failed = outcome["failed"]
    if failed:
        detail = ", ".join(f"{item['job']} {item['error']}" for item in failed)
        return {"ok": False, "status": "failed", "error": detail}
    continued = _continue_buys()
    return {"ok": True, "buys": continued}


def _daily(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    try:
        import cycle_data

        names = cycle_data.news_symbols()
    except Exception as exc:
        _log_event("warning", tag="news_symbols", error=type(exc).__name__)
        names = []
    return ingest_jobs.ingest_daily(event, context, news_symbols=names)


def _weekly(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    result = ingest_jobs.weekly_refresh(event, context)
    if result.get("status") == "done" or _build_finished(result):
        result["monthly"] = _append_monthly(event, context)
    return result


def _build_finished(result: dict[str, Any]) -> bool:
    """The universe build finished, even when adjusted prices are still running."""
    build = result.get("build")
    return isinstance(build, dict) and build.get("status") == "done"


def _append_monthly(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Rewrite the open month without failing the weekly refresh that already finished.

    A short remainder is left for the next weekly run. An error is recorded
    on the result and does not change the weekly status.
    """
    remaining = 10**9
    if context is not None and hasattr(context, "get_remaining_time_in_millis"):
        remaining = int(context.get_remaining_time_in_millis())
    if remaining < 120_000:
        return {"ok": False, "status": "deferred"}
    try:
        import monthly_stats

        return monthly_stats.append_latest(event, context)
    except Exception as exc:
        _log_event("error", tag="monthly_stats", error=type(exc).__name__)
        return {"ok": False, "status": "failed"}


def _prices(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    return ingest_jobs.backfill_prices(event, context)


def _fundamentals(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    return ingest_jobs.backfill_fundamentals(event, context)


def _filings(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    return ingest_jobs.resume_filings(event, context)


def _universe_refresh(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    return ingest_jobs.resume_universe(event, context)


def _universe_build(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    return ingest_jobs.resume_build(event, context)


def _adjusted(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    result = ingest_jobs.resume_adjusted(event, context)
    if result.get("status") == "done":
        result["monthly"] = _append_monthly(event, context)
    return result


def _screen(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import screen

    return screen.run(event, context)


def _monthly(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import monthly_stats

    return monthly_stats.run(event, context)


def _backtest(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import backtest

    return backtest.run(event, context)


def _kb_sync(event: dict[str, Any], _run: job_runs.JobRun, _context: Any = None) -> dict[str, Any]:
    import kb_sync

    return kb_sync.run(event)


def _kb_eval(event: dict[str, Any], _run: job_runs.JobRun, _context: Any = None) -> dict[str, Any]:
    import kb_eval

    return kb_eval.run(event)


def _budget_status(run: job_runs.JobRun, result: dict[str, Any]) -> None:
    if result.get("status") == "stopped_budget":
        run.status = "failed"
        run.error_class = "stopped_budget"
        run.error_message = "model budget exhausted"


def _rebalance(event: dict[str, Any], run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import committee
    import screen

    screened = screen.run(event, context)
    if screened.get("status") != "done":
        return screened
    result = committee.run(_run_id(run), context, rebalance=True)
    _budget_status(run, result)
    return result


def _review(event: dict[str, Any], run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import monthly_review

    return monthly_review.run(_run_id(run), context)


def _dry_run(event: dict[str, Any], run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import committee
    import committee_runtime

    if not committee_runtime.switch_on():
        run.skip()
        return {"ok": True, "status": "skipped_disabled"}
    symbols = (event.get("params") or {}).get("symbols")
    if not isinstance(symbols, list) or len(symbols) != 3:
        return {"ok": False, "status": "failed", "error": "three symbols"}
    result = committee.run(_run_id(run), context, symbols=list(symbols), held=[], write_thesis=False)
    _budget_status(run, result)
    return result


def _committee_eval(event: dict[str, Any], run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import committee_eval
    import committee_runtime

    if not committee_runtime.switch_on():
        run.skip()
        return {"ok": True, "status": "skipped_disabled"}
    return committee_eval.run(_run_id(run), context)


def _resume_committee(event: dict[str, Any], _run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
    import committee
    import store

    raw_params = event.get("params")
    params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}
    if "runId" not in params:
        job = str(event.get("job") or "")
        state = store.get(f"JOB#{job}", "STATE") or {}
        stored = state.get("params") if isinstance(state, dict) else None
        params = stored if isinstance(stored, dict) else {}
    run_id = str(params.get("runId") or "")
    if not run_id:
        return {"ok": False, "status": "failed", "error": "missing run"}
    result = committee.run(run_id, context)
    _budget_status(_run, result)
    return result


def _run_id(run: job_runs.JobRun) -> str:
    return run.start.replace(":", "-")


def _continue_buys() -> dict[str, Any]:
    """Submit buys whose sells have filled. A broker error does not fail the tick."""
    import kill_switch

    if not kill_switch.is_enabled("tradingEnabled"):
        return {"status": "skipped_disabled"}
    try:
        import cycle_load
        import execution

        spec = cycle_load.continue_call()
        if "broker" not in spec:
            return spec
        return execution.continue_open(**spec)
    except Exception as exc:
        _log_event("warning", tag="continue_buys", error=type(exc).__name__)
        return {"status": "failed", "error": type(exc).__name__}


def _trading(name: str) -> Handler:
    """Look up a trading job without importing it until it runs."""

    def handler(event: dict[str, Any], run: job_runs.JobRun, context: Any = None) -> dict[str, Any]:
        import trading_jobs

        return getattr(trading_jobs, name)(event, run, context)

    return handler


JOBS: dict[str, Handler] = {
    "noop": _noop,
    "tick": _tick,
    "ingest_daily": _daily,
    "weekly_refresh": _weekly,
    "backfill_prices": _prices,
    "backfill_fundamentals": _fundamentals,
    ingest_jobs.UNIVERSE_REFRESH_JOB: _universe_refresh,
    ingest_jobs.UNIVERSE_BUILD_JOB: _universe_build,
    ingest_jobs.ADJUSTED_JOB: _adjusted,
    "screen": _screen,
    "backfill_monthly_stats": _monthly,
    "backtest": _backtest,
    "kb_sync_check": _kb_sync,
    "kb_eval": _kb_eval,
    "monthly_rebalance": _rebalance,
    "monthly_review": _review,
    "committee_dry_run": _dry_run,
    "committee_eval": _committee_eval,
    "portfolio_propose": _trading("portfolio_propose"),
    "broker_setup": _trading("broker_setup"),
    "broker_smoke": _trading("broker_smoke"),
    "leverage_overlay": _trading("leverage_overlay"),
    "reconcile": _trading("reconcile"),
    "daily_check": _trading("daily_check"),
    "execute_holds": _trading("execute_holds"),
    "post_trade": _trading("post_trade"),
    "brief_compile": _trading("brief_compile"),
    "brief_send": _trading("brief_send"),
    "breaker_drill": _trading("breaker_drill"),
    "record_drill": _trading("record_drill"),
}


def handler_for(job: str) -> Handler | None:
    """The function for a job, including a per-day filings refresh."""
    found = JOBS.get(job)
    if found is not None:
        return found
    if job.startswith("committee-analyst-") or job.startswith("committee-debate-"):
        return _resume_committee
    if job.startswith(ingest_jobs.FILINGS_JOB_PREFIX):
        return _filings
    return None


def switch_for(job: str) -> str:
    if job.startswith("committee-analyst-") or job.startswith("committee-debate-"):
        return "committeeEnabled"
    if job.startswith(ingest_jobs.FILINGS_JOB_PREFIX) or job in {
        ingest_jobs.UNIVERSE_REFRESH_JOB,
        ingest_jobs.UNIVERSE_BUILD_JOB,
        ingest_jobs.ADJUSTED_JOB,
    }:
        return "ingestEnabled"
    return SWITCHES.get(job, "")


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    job = str((event or {}).get("job") or "")
    handler = handler_for(job)
    if handler is None:
        _log_event("error", tag="unknown_job", job=job)
        return {"ok": False, "error": "unknown job"}
    switch = switch_for(job)
    with job_runs.record(job) as run:
        if switch:
            import kill_switch

            if not kill_switch.is_enabled(switch):
                run.skip()
                return {"ok": True, "status": "skipped_disabled"}
        result = handler(event, run, context)
        job_runs.apply_result(run, result)
        return result
