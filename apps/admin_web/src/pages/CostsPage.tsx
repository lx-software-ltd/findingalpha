import { AdminPageHeader } from "../components/ui";
import { useCosts } from "../hooks/useCommittee";

export function CostsPage() {
  const costs = useCosts();
  const data = costs.data;
  return (
    <section>
      <AdminPageHeader eyebrow="Research" title="Costs" />
      {costs.isLoading || !data ? (
        <p>Loading costs.</p>
      ) : (
        <>
          <BudgetBar label="Today" value={data.dayUsd} cap={data.dayCapUsd} />
          <BudgetBar label="Rebalance day" value={data.dayUsd} cap={data.rebalanceDayCapUsd} />
          <BudgetBar label="This month" value={data.monthUsd} cap={data.monthCapUsd} />
          <BudgetBar label="Knowledge base storage" value={data.knowledgeBase.storageUsd} cap={15} />
          <BudgetBar label="Knowledge base retrievals" value={data.knowledgeBase.retrievalUsd} cap={5} />
          <BudgetBar label="AWS estimate" value={data.awsMonthlyUsd} cap={data.awsMonthlyUsd || 1} />
          <BudgetBar label="Month total" value={data.totalUsd} cap={data.ceilingUsd} />
          <p className="text-secondary">
            Knowledge base {data.knowledgeBase.retrievals.toLocaleString("en-US")} retrievals. The rebalance-day bar uses the same day's spend as Today, measured against the rebalance cap.
          </p>
        </>
      )}
    </section>
  );
}

function BudgetBar({ label, value, cap }: { readonly label: string; readonly value: number; readonly cap: number }) {
  const width = cap > 0 ? Math.min(100, (value / cap) * 100) : 0;
  return (
    <div className="mb-3">
      <div className="d-flex justify-content-between">
        <span>{label}</span>
        <span>
          ${value.toFixed(2)} of ${cap.toFixed(2)}
        </span>
      </div>
      <div className="progress" role="progressbar" aria-label={label} aria-valuenow={Math.round(width)} aria-valuemin={0} aria-valuemax={100}>
        <div className="progress-bar" style={{ width: `${width}%` }} />
      </div>
    </div>
  );
}
