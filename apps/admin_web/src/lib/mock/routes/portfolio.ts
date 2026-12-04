import { json, mockHolds, rememberMockHolds } from "./context";
import type { MockCtx } from "./types";

export function handlePortfolio(ctx: MockCtx): Response | null {
  const veto = /^\/v1\/admin\/holds\/([^/]+)\/veto$/.exec(ctx.path);
  if (ctx.method === "POST" && veto) {
    const holdId = decodeURIComponent(veto[1] ?? "");
    const row = mockHolds.find((item) => item.holdId === holdId && item.status === "pending");
    if (!row) return json(409, { error: "hold is not pending" });
    row.status = "vetoed";
    rememberMockHolds();
    return json(200, { hold: row });
  }
  if (ctx.method !== "GET") return null;
  if (ctx.path === "/v1/admin/portfolio/summary") {
    return json(200, { snapshot: {}, estateLabel: "Contingent exposure, not a cost" });
  }
  if (ctx.path === "/v1/admin/portfolio/positions") return json(200, { positions: [{ symbol: "AAA", quantity: "4" }] });
  if (ctx.path === "/v1/admin/portfolio/history") return json(200, { history: [] });
  if (ctx.path === "/v1/admin/ledger") return json(200, { entries: [] });
  if (ctx.path === "/v1/admin/holds") return json(200, { holds: mockHolds });
  if (ctx.path === "/v1/admin/briefs") {
    return json(200, {
      briefs: [{ briefId: "brief-1", kind: "rebalance", subject: "Paper rebalance", sentAt: "2026-12-05T10:00:00Z" }],
    });
  }
  if (ctx.path === "/v1/admin/breakers") return json(200, { breakers: [] });
  if (ctx.path === "/v1/admin/gate") {
    return json(200, {
      phase: "build",
      results: [{ id: "paperDays", status: "not_measurable" }],
      report: "This report does not start real-money trading.",
    });
  }
  return null;
}
