import { useQuery } from "@tanstack/react-query";
import { adminFetchJson } from "../lib/apiAdminClient";
import { queryKeys } from "../lib/queryKeys";

export type ThesisRow = {
  readonly symbol: string;
  readonly decision: string;
  readonly conviction: number;
  readonly thesis: string;
  readonly createdAt: string;
  readonly killCriteria: readonly { readonly id: string; readonly threshold: number }[];
  readonly citations: readonly string[];
  readonly citationDetail: readonly { readonly id: string; readonly document: string; readonly locator: string }[];
  readonly objections: readonly { readonly claim: string; readonly refs: readonly string[] }[];
  readonly status: string;
};

export type CommitteeRun = {
  readonly runId: string;
  readonly createdAt: string;
  readonly status: string;
  readonly counts?: { readonly buy: number; readonly hold: number; readonly avoid: number };
  readonly cases?: readonly { readonly symbol: string; readonly chair?: { readonly decision?: string } }[];
};

export type Proposal = {
  readonly id: string;
  readonly status: string;
  readonly entryId: string;
  readonly change: string;
  readonly reasoning: string;
  readonly citations: readonly string[];
};

export type CostSummary = {
  readonly dayUsd: number;
  readonly dayCapUsd: number;
  readonly monthUsd: number;
  readonly monthCapUsd: number;
  readonly rebalanceDayCapUsd: number;
  readonly awsMonthlyUsd: number;
  readonly totalUsd: number;
  readonly ceilingUsd: number;
  readonly knowledgeBase: {
    readonly bytes: number;
    readonly retrievals: number;
    readonly storageUsd: number;
    readonly retrievalUsd: number;
  };
};

export function useTheses() {
  return useQuery({
    queryKey: queryKeys.theses,
    queryFn: () => adminFetchJson<{ theses: ThesisRow[] }>("/v1/admin/theses"),
  });
}

export function useCommitteeRuns() {
  return useQuery({
    queryKey: queryKeys.committeeRuns,
    queryFn: () => adminFetchJson<{ runs: CommitteeRun[] }>("/v1/admin/committee/runs"),
  });
}

export function useCommitteeRun(runId: string | null) {
  return useQuery({
    queryKey: queryKeys.committeeRun(runId ?? ""),
    enabled: Boolean(runId),
    queryFn: () => adminFetchJson<CommitteeRun>(`/v1/admin/committee/runs/${runId}`),
  });
}

export function useProposals() {
  return useQuery({
    queryKey: queryKeys.proposals,
    queryFn: () => adminFetchJson<{ proposals: Proposal[] }>("/v1/admin/proposals"),
  });
}

export function useCosts() {
  return useQuery({
    queryKey: queryKeys.costs,
    queryFn: () => adminFetchJson<CostSummary>("/v1/admin/costs"),
  });
}
