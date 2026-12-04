import { AdminPageHeader } from "../components/ui";
import { useGate } from "../hooks/usePortfolio";

export function GatePage() {
  const gate = useGate();
  const data = gate.data;
  return (
    <section>
      <AdminPageHeader eyebrow="Paper" title="Gate" />
      {gate.isLoading || !data ? (
        <p>Loading the gate.</p>
      ) : (
        <>
          <p>Phase: {data.phase}. This page does not start real-money trading.</p>
          <table className="table">
            <thead>
              <tr>
                <th>Criterion</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((row) => (
                <tr key={row.id}>
                  <td>{row.id}</td>
                  <td>{row.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <pre>{data.report}</pre>
        </>
      )}
    </section>
  );
}
