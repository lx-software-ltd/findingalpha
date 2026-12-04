import { json } from "./context";
import type { MockCtx } from "./types";

export function handlePortfolio(ctx: MockCtx): Response | null {
  if (ctx.method !== "GET") return null;
  if (ctx.path === "/v1/admin/portfolio/summary") {
    return json(200, { snapshot: {}, estateLabel: "Contingent exposure, not a cost" });
  }
  if (ctx.path === "/v1/admin/portfolio/positions") return json(200, { positions: [] });
  if (ctx.path === "/v1/admin/portfolio/history") return json(200, { history: [] });
  if (ctx.path === "/v1/admin/ledger") return json(200, { entries: [] });
  if (ctx.path === "/v1/admin/holds") return json(200, { holds: [] });
  if (ctx.path === "/v1/admin/briefs") return json(200, { briefs: [] });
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
