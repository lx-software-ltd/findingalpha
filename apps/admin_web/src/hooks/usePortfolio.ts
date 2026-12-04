import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminFetchJson } from "../lib/apiAdminClient";

export type PortfolioView = {
  readonly estateLabel: string;
  readonly positions: readonly { readonly symbol: string; readonly quantity?: string }[];
  readonly history: readonly { readonly date: string }[];
};

export type HoldRow = {
  readonly holdId: string;
  readonly symbol: string;
  readonly side: string;
  readonly status: string;
  readonly executeAt: string;
  readonly quantity?: string;
};

export type BriefRow = {
  readonly briefId?: string;
  readonly kind?: string;
  readonly subject?: string;
  readonly sentAt?: string;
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
      const positions = await adminFetchJson<{ positions: { symbol: string; quantity?: string }[] }>(
        "/v1/admin/portfolio/positions",
      );
      const history = await adminFetchJson<{ history: { date: string }[] }>("/v1/admin/portfolio/history");
      return { estateLabel: summary.estateLabel, positions: positions.positions, history: history.history };
    },
  });
}

export function useHolds() {
  return useQuery({
    queryKey: ["holds"],
    queryFn: () => adminFetchJson<{ holds: HoldRow[] }>("/v1/admin/holds"),
  });
}

export function useVetoHold() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { readonly holdId: string; readonly note: string }) =>
      adminFetchJson<{ hold: HoldRow }>(`/v1/admin/holds/${input.holdId}/veto`, {
        method: "POST",
        body: JSON.stringify({ note: input.note }),
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["holds"] });
    },
  });
}

export function useBriefs() {
  return useQuery({
    queryKey: ["briefs"],
    queryFn: () => adminFetchJson<{ briefs: BriefRow[] }>("/v1/admin/briefs"),
  });
}

export function useGate() {
  return useQuery({
    queryKey: ["gate"],
    queryFn: () => adminFetchJson<GateView>("/v1/admin/gate"),
  });
}
