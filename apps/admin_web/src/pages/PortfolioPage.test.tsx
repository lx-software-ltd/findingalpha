import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PortfolioPage } from "./PortfolioPage";
import { GatePage } from "./GatePage";

const fetchJson = vi.fn();

vi.mock("../lib/apiAdminClient", () => ({
  adminFetchJson: (...args: unknown[]) => fetchJson(...args),
}));

function renderPage(page: "portfolio" | "gate") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      {page === "portfolio" ? <PortfolioPage /> : <GatePage />}
    </QueryClientProvider>,
  );
}

describe("paper pages", () => {
  beforeEach(() => {
    fetchJson.mockReset();
  });

  it("shows the estate line as a contingent figure", async () => {
    fetchJson.mockImplementation(async (path: string) => {
      if (path.endsWith("/summary")) return { estateLabel: "Contingent exposure, not a cost" };
      if (path.endsWith("/positions")) return { positions: [] };
      return { history: [] };
    });
    renderPage("portfolio");
    expect(await screen.findByText("Contingent exposure, not a cost")).toBeTruthy();
    expect(screen.getByText("No orders have been sent. The book opens when the owner runs setup.")).toBeTruthy();
  });

  it("lists a position when the book holds one", async () => {
    fetchJson.mockImplementation(async (path: string) => {
      if (path.endsWith("/summary")) return { estateLabel: "Contingent exposure, not a cost" };
      if (path.endsWith("/positions")) return { positions: [{ symbol: "AAA", quantity: "4" }] };
      return { history: [] };
    });
    renderPage("portfolio");
    expect(await screen.findByText("AAA")).toBeTruthy();
    expect(screen.getByText("4")).toBeTruthy();
    expect(screen.queryByText("No orders have been sent. The book opens when the owner runs setup.")).toBeNull();
  });

  it("shows the gate without a live phase", async () => {
    fetchJson.mockResolvedValue({
      phase: "build",
      results: [{ id: "paperDays", status: "not_measurable" }],
      report: "This report does not start real-money trading.",
    });
    renderPage("gate");
    expect(await screen.findByText("Phase: build. This page does not start real-money trading.")).toBeTruthy();
    expect(screen.getByText("not_measurable")).toBeTruthy();
  });
});
