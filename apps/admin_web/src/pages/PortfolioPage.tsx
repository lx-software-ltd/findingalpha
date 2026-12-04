import { AdminPageHeader } from "../components/ui";
import { usePortfolio } from "../hooks/usePortfolio";

export function PortfolioPage() {
  const portfolio = usePortfolio();
  const data = portfolio.data;
  return (
    <section>
      <AdminPageHeader eyebrow="Paper" title="Portfolio" />
      {portfolio.isLoading || !data ? (
        <p>Loading the paper book.</p>
      ) : (
        <>
          <p>No orders have been sent. The book opens when the owner runs setup.</p>
          <p>{data.estateLabel}</p>
          <p>Positions: {data.positions.length}. Snapshots: {data.history.length}.</p>
        </>
      )}
    </section>
  );
}
