import { useState } from "react";
import { FiDownload, FiFileText } from "react-icons/fi";
import { downloadFile, errorMessage } from "../services/api";
import { EmptyState, fmtDate, inr, titleCase } from "./ui";

export default function PaymentsTable({ payments, downloadUrl, emptyMessage, showStudent = false, onDelete }) {
  const [downloading, setDownloading] = useState(null);
  const [error, setError] = useState("");

  if (!payments?.length) {
    return <EmptyState title="No verified payments yet" message={emptyMessage || "Payments recorded by the fee office will appear here."} icon={<FiFileText size={24} />} />;
  }

  const handleDownload = async (payment) => {
    if (!downloadUrl || !payment?.receipt) return;
    setDownloading(payment.id);
    setError("");
    try {
      await downloadFile(downloadUrl(payment), `receipt-${payment.receipt.receipt_number || payment.id}.pdf`);
    } catch (err) {
      setError(errorMessage(err, "Could not download the receipt."));
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div>
      {error && <div className="alert alert-danger py-2 small">{error}</div>}
      <div className="table-responsive">
        <table className="table align-middle mb-0">
          <thead>
            <tr>
              <th>Receipt no.</th>
              {showStudent && <th>Student</th>}
              <th>Category</th>
              <th className="text-end">Amount</th>
              <th>Payment date</th>
              <th>Method</th>
              <th>Reference</th>
              <th>Status</th>
              <th className="text-end">{onDelete ? "Receipt / actions" : "Receipt"}</th>
            </tr>
          </thead>
          <tbody>
            {payments.map((p) => (
              <tr key={p.id}>
                <td className="fw-semibold small">{p.receipt?.receipt_number || `#${p.id}`}</td>
                {showStudent && (
                  <td>
                    <div className="fw-semibold small">{p.student_name || "—"}</div>
                    <small className="text-muted">{p.student_roll_number}</small>
                  </td>
                )}
                <td>{p.category_name}</td>
                <td className="text-end fw-semibold">{inr(p.amount)}</td>
                <td>{fmtDate(p.payment_date)}</td>
                <td>{p.payment_method_label || titleCase(p.payment_method)}</td>
                <td className="small text-muted">{p.reference_number || "—"}</td>
                <td><span className="badge text-bg-success">{p.status_label || titleCase(p.status)}</span></td>
                <td className="text-end">
                  {p.receipt ? (
                    downloadUrl ? (
                      <button type="button" className="btn btn-sm btn-outline-primary" disabled={downloading === p.id} onClick={() => handleDownload(p)}>
                        {downloading === p.id ? <span className="spinner-border spinner-border-sm me-1" /> : <FiDownload className="me-1" />}
                        PDF
                      </button>
                    ) : (
                      <span className="small text-muted">{p.receipt.receipt_number}</span>
                    )
                  ) : (
                    <span className="small text-muted">Not issued</span>
                  )}
                  {onDelete && (
                    <button type="button" className="btn btn-sm btn-outline-danger ms-1" onClick={() => onDelete(p)} title="Delete payment record" aria-label="Delete payment record">×</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
