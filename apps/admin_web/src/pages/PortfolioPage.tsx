import { AdminPageHeader } from "../components/ui";
import { usePortfolio } from "../hooks/usePortfolio";

export function PortfolioPage() {
  const portfolio = usePortfolio();
  const data = portfolio.data;
  const positions = data?.positions ?? [];
  return (
    <section>
      <AdminPageHeader eyebrow="Paper" title="Portfolio" />
      {portfolio.isLoading || !data ? (
        <p>Loading the paper book.</p>
      ) : (
        <>
          {positions.length === 0 ? (
            <p>No orders have been sent. The book opens when the owner runs setup.</p>
          ) : (
            <table className="table">
              <caption>Open paper positions</caption>
              <thead>
                <tr>
                  <th scope="col">Symbol</th>
                  <th scope="col">Quantity</th>
                </tr>
              </thead>
              <tbody>
                {positions.map((position) => (
                  <tr key={position.symbol}>
                    <td>{position.symbol}</td>
                    <td>{position.quantity ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p>{data.estateLabel}</p>
          <p>
            Positions: {positions.length}. Snapshots: {data.history.length}.
          </p>
        </>
      )}
    </section>
  );
}
