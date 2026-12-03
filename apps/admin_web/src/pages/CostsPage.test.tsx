import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CostsPage } from "./CostsPage";

const fetchJson = vi.fn();

vi.mock("../lib/apiAdminClient", async () => {
  const actual = await vi.importActual<typeof import("../lib/apiAdminClient")>("../lib/apiAdminClient");
  return { ...actual, adminFetchJson: (...args: unknown[]) => fetchJson(...args) };
});

describe("CostsPage", () => {
  beforeEach(() => {
    fetchJson.mockReset();
    fetchJson.mockResolvedValue({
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
  });

  it("shows each budget against its cap", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <CostsPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Costs" })).toBeTruthy();
    expect(await screen.findByRole("progressbar", { name: "Today" })).toBeTruthy();
    expect(screen.getByRole("progressbar", { name: "Rebalance day" })).toBeTruthy();
    expect(screen.getByText("$0.40 of $8.00")).toBeTruthy();
    expect(screen.getByText("$2.50 of $25.00")).toBeTruthy();
    expect(screen.getByText("$13.01 of $45.00")).toBeTruthy();
  });
});
