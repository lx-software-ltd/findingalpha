import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThesesPage } from "./ThesesPage";

const fetchJson = vi.fn();

vi.mock("../lib/apiAdminClient", async () => {
  const actual = await vi.importActual<typeof import("../lib/apiAdminClient")>("../lib/apiAdminClient");
  return { ...actual, adminFetchJson: (...args: unknown[]) => fetchJson(...args) };
});

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ThesesPage />
    </QueryClientProvider>,
  );
}

describe("ThesesPage", () => {
  beforeEach(() => {
    fetchJson.mockReset();
    fetchJson.mockImplementation((path: string) => {
      if (path === "/v1/admin/theses") {
        return Promise.resolve({
          theses: [
            {
              symbol: "AAA",
              decision: "buy",
              conviction: 4,
              thesis: "Own the business.",
              createdAt: "2026-11-01T00:00:00.000Z",
              killCriteria: [{ id: "roicBelow", threshold: 0.08 }],
              citations: ["K1"],
              citationDetail: [{ id: "K1", document: "quality.pdf", locator: "12" }],
              objections: [{ claim: "Growth could slow", refs: ["F1"] }],
              status: "active",
            },
          ],
        });
      }
      if (path === "/v1/admin/committee/runs") {
        return Promise.resolve({
          runs: [{ runId: "run-1", createdAt: "2026-11-01T08:00:00.000Z", status: "succeeded", counts: { buy: 1, hold: 0, avoid: 0 } }],
        });
      }
      if (path === "/v1/admin/committee/runs/run-1") {
        return Promise.resolve({ runId: "run-1", cases: [{ symbol: "AAA", chair: { decision: "buy" } }] });
      }
      if (path === "/v1/admin/proposals") {
        return Promise.resolve({
          proposals: [{ id: "p1", status: "open", entryId: "roic", change: "Raise the floor.", reasoning: "The exit taught this.", citations: ["K1"] }],
        });
      }
      return Promise.resolve({});
    });
  });

  it("opens a thesis, a run, and a proposal", async () => {
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByRole("heading", { name: "Theses" })).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: /AAA buy/ }));
    expect(await screen.findByText("Own the business.")).toBeTruthy();
    expect(screen.getByText("K1 quality.pdf 12")).toBeTruthy();
    expect(screen.getByText("Growth could slow")).toBeTruthy();
    await user.click(screen.getByRole("tab", { name: "Committee runs" }));
    await user.click(await screen.findByRole("button", { name: /succeeded/ }));
    expect(await screen.findByText("AAA buy")).toBeTruthy();
    await user.click(screen.getByRole("tab", { name: "Proposals" }));
    expect(await screen.findByText(/Raise the floor/)).toBeTruthy();
  });
});
