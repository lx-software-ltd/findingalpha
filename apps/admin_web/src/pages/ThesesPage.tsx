import { useState } from "react";
import ReactMarkdown from "react-markdown";
import { AdminPageHeader, AdminTabList } from "../components/ui";
import { useCommitteeRun, useCommitteeRuns, useProposals, useTheses, type ThesisRow } from "../hooks/useCommittee";
import { adminTabButtonId } from "../lib/adminTabs";

type Tab = "theses" | "runs" | "proposals";

const TABS = [
  { id: "theses" as const, label: "Active theses" },
  { id: "runs" as const, label: "Committee runs" },
  { id: "proposals" as const, label: "Proposals" },
];

export function ThesesPage() {
  const [tab, setTab] = useState<Tab>("theses");
  const [open, setOpen] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const theses = useTheses();
  const runs = useCommitteeRuns();
  const detail = useCommitteeRun(runId);
  const proposals = useProposals();

  return (
    <section>
      <AdminPageHeader eyebrow="Research" title="Theses" />
      <AdminTabList tabs={TABS} active={tab} onChange={setTab} label="Committee sections" idPrefix="committee" panelId="committee-panel" />
      <div id="committee-panel" role="tabpanel" aria-labelledby={adminTabButtonId("committee", tab)}>
        {tab === "theses" ? <ThesisList rows={theses.data?.theses ?? []} open={open} onOpen={setOpen} loading={theses.isLoading} /> : null}
        {tab === "runs" ? (
          <RunList
            rows={runs.data?.runs ?? []}
            open={runId}
            detail={detail.data}
            onOpen={(id) => setRunId(runId === id ? null : id)}
            loading={runs.isLoading}
          />
        ) : null}
        {tab === "proposals" ? <ProposalList rows={proposals.data?.proposals ?? []} loading={proposals.isLoading} /> : null}
      </div>
    </section>
  );
}

function ThesisList({
  rows,
  open,
  onOpen,
  loading,
}: {
  readonly rows: readonly ThesisRow[];
  readonly open: string | null;
  readonly onOpen: (symbol: string | null) => void;
  readonly loading: boolean;
}) {
  if (loading) return <p>Loading theses.</p>;
  if (rows.length === 0) return <p>No active theses.</p>;
  return (
    <ul className="list-unstyled">
      {rows.map((row) => (
        <li key={row.symbol} className="mb-3">
          <button type="button" className="btn btn-link p-0" onClick={() => onOpen(open === row.symbol ? null : row.symbol)}>
            {row.symbol} {row.decision} conviction {row.conviction}
          </button>
          <div className="text-secondary small">{row.createdAt}</div>
          {open === row.symbol ? <ThesisDetail row={row} /> : null}
        </li>
      ))}
    </ul>
  );
}

function ThesisDetail({ row }: { readonly row: ThesisRow }) {
  return (
    <div className="mt-2">
      <ReactMarkdown>{row.thesis}</ReactMarkdown>
      <p className="mb-1">Kill criteria</p>
      <ul>
        {(row.killCriteria ?? []).map((item) => (
          <li key={item.id}>
            {item.id} {item.threshold}
          </li>
        ))}
      </ul>
      <p className="mb-1">Citations</p>
      <ul>
        {(row.citationDetail ?? []).map((item) => (
          <li key={item.id}>{`${item.id} ${item.document} ${item.locator}`}</li>
        ))}
      </ul>
      <p className="mb-1">Bear</p>
      <ul>
        {(row.objections ?? []).map((item) => (
          <li key={item.claim}>{item.claim}</li>
        ))}
      </ul>
    </div>
  );
}

function RunList({
  rows,
  open,
  detail,
  onOpen,
  loading,
}: {
  readonly rows: readonly { runId: string; createdAt: string; status: string; counts?: { buy: number; hold: number; avoid: number } }[];
  readonly open: string | null;
  readonly detail: { cases?: readonly { symbol: string; chair?: { decision?: string } }[] } | undefined;
  readonly onOpen: (id: string) => void;
  readonly loading: boolean;
}) {
  if (loading) return <p>Loading runs.</p>;
  if (rows.length === 0) return <p>No committee runs.</p>;
  return (
    <ul className="list-unstyled">
      {rows.map((row) => (
        <li key={row.runId} className="mb-3">
          <button type="button" className="btn btn-link p-0" onClick={() => onOpen(row.runId)}>
            {row.createdAt} {row.status}
          </button>
          <div className="text-secondary small">
            buy {row.counts?.buy ?? 0}, hold {row.counts?.hold ?? 0}, avoid {row.counts?.avoid ?? 0}
          </div>
          {open === row.runId && detail?.cases ? (
            <ul>
              {detail.cases.map((item) => (
                <li key={item.symbol}>{`${item.symbol} ${item.chair?.decision ?? "unreviewed"}`}</li>
              ))}
            </ul>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function ProposalList({
  rows,
  loading,
}: {
  readonly rows: readonly { id: string; status: string; entryId: string; change: string; reasoning: string }[];
  readonly loading: boolean;
}) {
  if (loading) return <p>Loading proposals.</p>;
  if (rows.length === 0) return <p>No proposals.</p>;
  return (
    <ul>
      {rows.map((row) => (
        <li key={row.id}>
          <ReactMarkdown>{`**${row.entryId}** (${row.status}): ${row.change}`}</ReactMarkdown>
          <ReactMarkdown>{row.reasoning}</ReactMarkdown>
        </li>
      ))}
    </ul>
  );
}
