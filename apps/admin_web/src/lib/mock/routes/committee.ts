import { json } from "./context";
import type { MockCtx } from "./types";

const thesis = {
  symbol: "AAA",
  decision: "buy",
  conviction: 4,
  thesis: "Own the business for one to three years.",
  createdAt: "2026-11-01T00:00:00.000Z",
  status: "active",
  killCriteria: [{ id: "roicBelow", threshold: 0.08 }],
  citations: ["K1"],
  citationDetail: [{ id: "K1", document: "quality.pdf", locator: "12" }],
  objections: [{ claim: "Growth could slow", refs: ["F1"] }],
};

export function handleCommittee(ctx: MockCtx): Response | null {
  if (ctx.method !== "GET") return null;
  if (ctx.path === "/v1/admin/theses") return json(200, { theses: [thesis] });
  if (ctx.path === "/v1/admin/theses/AAA") return json(200, { symbol: "AAA", versions: [thesis] });
  if (ctx.path === "/v1/admin/committee/runs") {
    return json(200, {
      runs: [{ runId: "run-1", createdAt: "2026-11-01T08:00:00.000Z", status: "succeeded", counts: { buy: 1, hold: 0, avoid: 2 } }],
    });
  }
  if (ctx.path === "/v1/admin/committee/runs/run-1") {
    return json(200, { runId: "run-1", status: "succeeded", cases: [{ symbol: "AAA", chair: { decision: "buy" } }] });
  }
  if (ctx.path === "/v1/admin/proposals") {
    return json(200, {
      proposals: [{ id: "p1", status: "open", entryId: "roic", change: "Raise the floor.", reasoning: "One exit was enough.", citations: ["K1"] }],
    });
  }
  if (ctx.path === "/v1/admin/costs") {
    return json(200, {
      dayUsd: 0.4,
      dayCapUsd: 1,
      monthUsd: 2.5,
      monthCapUsd: 25,
      rebalanceDayCapUsd: 8,
      awsMonthlyUsd: 8,
      totalUsd: 13.01,
      ceilingUsd: 45,
      knowledgeBase: { bytes: 500_000_000, retrievals: 12, storageUsd: 2.5, retrievalUsd: 0.01 },
    });
  }
  return null;
}
