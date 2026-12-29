import { FiAlertCircle, FiCalendar, FiCheckCircle, FiCreditCard, FiLayers } from "react-icons/fi";
import { EmptyState, Progress, StatCard, StatusBadge, fmtDate, inr } from "./ui";

export function SummaryStats({ summary }) {
  if (!summary) return null;
  const pctPaid = summary.total_fee > 0 ? (summary.total_paid / summary.total_fee) * 100 : 0;
  const nextDue = summary.next_due_date;
  return (
    <>
      <div className="row g-3 mb-3">
        <div className="col-sm-6 col-xl-3">
          <StatCard label="Total fee" value={inr(summary.total_fee)} hint={summary.has_fee_structure ? "From your fee structure" : "No fee structure assigned yet"} icon={<FiLayers />} tone="primary" />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard label="Verified payments" value={inr(summary.total_paid)} hint={`${summary.payments_count} offline fee-office record(s)`} icon={<FiCheckCircle />} tone="success" />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard label="Outstanding balance" value={inr(summary.outstanding)} hint={summary.is_overdue ? "Includes overdue categories" : "As of today"} icon={<FiCreditCard />} tone={summary.outstanding > 0 ? "warning" : "success"} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard
            label="Next due date"
            value={nextDue ? fmtDate(nextDue.due_date) : "No pending due"}
            hint={nextDue ? `${nextDue.category} · ${inr(nextDue.outstanding)} pending` : "Nothing outstanding with a due date"}
            icon={<FiCalendar />}
            tone={nextDue?.overdue ? "danger" : "primary"}
          />
        </div>
      </div>
      <div className="fqa-panel mb-3 py-3">
        <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
          <div className="d-flex align-items-center gap-2">
            <span className="fw-semibold">Payment progress</span>
            <StatusBadge status={summary.status} />
          </div>
          <span className="small text-muted">{pctPaid.toFixed(1)}% of total fee paid</span>
        </div>
        <Progress value={pctPaid} tone={summary.status === "paid" ? "success" : summary.is_overdue ? "danger" : "warning"} />
        {summary.is_overdue && (
          <div className="small text-danger mt-2 d-flex align-items-center gap-1">
            <FiAlertCircle /> One or more fee categories are past their due date.
          </div>
        )}
      </div>
    </>
  );
}

export function CategoriesTable({ categories }) {
  if (!categories?.length) {
    return <EmptyState title="No fee categories" message="No fee structure has been assigned to this student yet." />;
  }
  return (
    <div className="table-responsive">
      <table className="table align-middle mb-0">
        <thead>
          <tr>
            <th>Fee category</th>
            <th className="text-end">Amount</th>
            <th className="text-end">Paid</th>
            <th className="text-end">Pending</th>
            <th>Due date</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {categories.map((cat) => (
            <tr key={cat.category_id} className={cat.overdue ? "table-danger-subtle" : ""}>
              <td>
                <div className="fw-semibold">{cat.category_name}</div>
                <small className="text-muted text-uppercase">{cat.category_code}</small>
              </td>
              <td className="text-end">{inr(cat.amount)}</td>
              <td className="text-end text-success">{inr(cat.paid)}</td>
              <td className="text-end fw-semibold">{inr(cat.outstanding)}</td>
              <td>{fmtDate(cat.due_date)}</td>
              <td>
                <StatusBadge status={cat.status} />
                {cat.overdue && <div className="small text-danger mt-1">Overdue</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function FeeSummaryView({ summary, feeStructures, note, categories }) {
  if (!summary) return null;
  const structures = feeStructures || summary.structures || [];
  const cats = categories || summary.categories || [];
  return (
    <div>
      <SummaryStats summary={summary} />
      {note && <p className="small text-muted">{note}</p>}

      <div className="fqa-panel mb-4">
        <h2 className="h6 fw-bold mb-3">Category-wise fee breakdown</h2>
        <CategoriesTable categories={cats} />
      </div>

      <div className="fqa-panel">
        <h2 className="h6 fw-bold mb-3">Fee structures</h2>
        {!structures.length ? (
          <EmptyState title="No fee structure assigned" message="The fee office has not published a fee structure for this student yet." />
        ) : (
          <div className="d-flex flex-column gap-3">
            {structures.map((s) => (
              <div className="fqa-structure-card" key={s.id}>
                <div className="d-flex flex-wrap justify-content-between gap-2 mb-2">
                  <div>
                    <div className="fw-semibold">{s.title}</div>
                    <small className="text-muted">
                      Academic year {s.academic_year} · Year {s.year_of_study} · Semester {s.semester}
                    </small>
                  </div>
                  <div className="text-end">
                    <div className="fw-bold">{inr(s.total_amount)}</div>
                    <small className="text-muted">Paid {inr(s.paid_amount)} · Pending {inr(s.outstanding_amount)}</small>
                  </div>
                </div>
                <div className="table-responsive">
                  <table className="table table-sm align-middle mb-0">
                    <thead>
                      <tr><th>Category</th><th>Description</th><th className="text-end">Amount</th><th className="text-end">Pending</th><th>Due date</th></tr>
                    </thead>
                    <tbody>
                      {s.details.map((d) => (
                        <tr key={d.id}>
                          <td className="fw-semibold">{d.category_name}</td>
                          <td className="text-muted small">{d.description || "—"}</td>
                          <td className="text-end">{inr(d.amount)}</td>
                          <td className="text-end">{inr(d.outstanding)}</td>
                          <td>{fmtDate(d.due_date)} {d.is_overdue && <span className="badge text-bg-danger ms-1">Overdue</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {s.notes && <p className="small text-muted mt-2 mb-0">{s.notes}</p>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
