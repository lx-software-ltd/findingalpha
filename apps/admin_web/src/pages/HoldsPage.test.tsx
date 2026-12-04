import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HoldsPage } from "./HoldsPage";

const fetchJson = vi.fn();

vi.mock("../lib/apiAdminClient", () => ({
  adminFetchJson: (...args: unknown[]) => fetchJson(...args),
}));

describe("holds", () => {
  beforeEach(() => {
    fetchJson.mockReset();
  });

  it("shows the quantity and the Hong Kong execute time", async () => {
    fetchJson.mockResolvedValue({
      holds: [
        {
          holdId: "hold-aaa",
          symbol: "AAA",
          side: "buy",
          status: "pending",
          quantity: "4",
          executeAt: "2026-12-07T09:45:00-05:00",
        },
      ],
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <HoldsPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByText("4")).toBeTruthy();
    expect(screen.getByText("7 Dec 2026, 22:45 HKT")).toBeTruthy();
  });
});
