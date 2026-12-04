import { AdminPageHeader } from "../components/ui";
import { useBriefs } from "../hooks/usePortfolio";

export function BriefsPage() {
  const briefs = useBriefs();
  const rows = briefs.data?.briefs ?? [];
  return (
    <section>
      <AdminPageHeader eyebrow="Paper" title="Briefs" />
      {briefs.isLoading ? <p>Loading briefs.</p> : null}
      {!briefs.isLoading && rows.length === 0 ? <p>No briefs have been sent.</p> : null}
      {rows.length > 0 ? (
        <table className="table">
          <caption>Briefs already sent</caption>
          <thead>
            <tr>
              <th scope="col">Kind</th>
              <th scope="col">Subject</th>
              <th scope="col">Sent</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.briefId ?? `${row.kind ?? ""}-${row.sentAt ?? ""}`}>
                <td>{row.kind ?? ""}</td>
                <td>{row.subject ?? ""}</td>
                <td>{row.sentAt ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
