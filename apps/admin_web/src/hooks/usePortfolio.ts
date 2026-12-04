import { useQuery } from "@tanstack/react-query";
import { adminFetchJson } from "../lib/apiAdminClient";

export type PortfolioView = {
  readonly estateLabel: string;
  readonly positions: readonly { readonly symbol: string }[];
  readonly history: readonly { readonly date: string }[];
};

export type GateView = {
  readonly phase: string;
  readonly results: readonly { readonly id: string; readonly status: string }[];
  readonly report: string;
};

export function usePortfolio() {
  return useQuery({
    queryKey: ["portfolio"],
    queryFn: async (): Promise<PortfolioView> => {
      const summary = await adminFetchJson<{ estateLabel: string }>("/v1/admin/portfolio/summary");
      const positions = await adminFetchJson<{ positions: { symbol: string }[] }>("/v1/admin/portfolio/positions");
      const history = await adminFetchJson<{ history: { date: string }[] }>("/v1/admin/portfolio/history");
      return { estateLabel: summary.estateLabel, positions: positions.positions, history: history.history };
    },
  });
}

export function useGate() {
  return useQuery({
    queryKey: ["gate"],
    queryFn: () => adminFetchJson<GateView>("/v1/admin/gate"),
  });
}
