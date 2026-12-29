import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FiArrowRight, FiBell, FiCreditCard, FiMessageSquare } from "react-icons/fi";
import { SummaryStats } from "../components/FeeSummaryView";
import PaymentsTable from "../components/PaymentsTable";
import NotificationsPanel from "../components/NotificationsPanel";
import ProfilePanel from "../components/ProfilePanel";
import ChatPanel from "../components/ChatPanel";
import FeeSummaryView from "../components/FeeSummaryView";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, fmtDateTime, inr, titleCase } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import api, { errorMessage, unwrap } from "../services/api";

export function StudentDashboard() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(unwrap(await api.get("/api/student/dashboard")));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading) return <LoadingState label="Loading your fee dashboard..." />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  const summary = data.summary;
  const student = data.student;
  return (
    <div>
      <PageHeader
        title={`Hello, ${user?.full_name?.split(" ")[0] || "Student"}`}
        subtitle={`${student.roll_number} · ${student.department} · Academic year ${student.academic_year} · Year ${student.year_of_study}, Semester ${student.semester}`}
        actions={<Link to="/student/chat" className="btn btn-primary"><FiMessageSquare className="me-2" /> Ask the Fee Assistant</Link>}
      />
      <SummaryStats summary={summary} />

      <div className="row g-4">
        <div className="col-xl-7">
          <div className="fqa-panel h-100">
            <div className="d-flex justify-content-between align-items-center mb-3">
              <h2 className="h6 fw-bold mb-0">Recent verified payments</h2>
              <Link to="/student/payments" className="small">View all <FiArrowRight className="ms-1" /></Link>
            </div>
            {data.recent_payments?.length ? (
              <PaymentsTable payments={data.recent_payments} downloadUrl={(p) => `/api/student/payments/${p.id}/receipt`} emptyMessage="Payments verified by the fee office will appear here." />
            ) : (
              <EmptyState title="No verified payments yet" message="Offline payments recorded by the fee office will appear here." icon={<FiCreditCard size={24} />} />
            )}
            <p className="small text-muted mt-3 mb-0">{data.note}</p>
          </div>
        </div>
        <div className="col-xl-5">
          <div className="fqa-panel mb-4">
            <div className="d-flex justify-content-between align-items-center mb-3">
              <h2 className="h6 fw-bold mb-0">Latest notifications</h2>
              <span className="badge text-bg-primary">{data.unread_count} unread</span>
            </div>
            {data.notifications?.length ? (
              <div className="d-flex flex-column gap-2">
                {data.notifications.map((n) => (
                  <div key={n.id} className={`fqa-notification ${n.is_read ? "is-read" : "is-unread"}`}>
                    <div className="fw-semibold small">{n.title}</div>
                    <div className="small text-muted">{n.message}</div>
                    <div className="small text-muted mt-1">{fmtDateTime(n.created_at)}</div>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState title="No notifications" icon={<FiBell size={24} />} />
            )}
            <Link to="/student/notifications" className="btn btn-sm btn-outline-primary mt-3">Open notifications</Link>
          </div>
          <div className="fqa-panel">
            <h2 className="h6 fw-bold mb-2">Suggested questions</h2>
            <div className="d-flex flex-wrap gap-2">
              {(data.suggested_questions || []).map((q) => (
                <Link key={q} to="/student/chat" className="fqa-suggestion-chip text-decoration-none">{q}</Link>
              ))}
            </div>
            <p className="small text-muted mt-3 mb-0">Also try Telugu, Hindi, Tamil or code-mixed questions inside the chat.</p>
          </div>
        </div>
      </div>
    </div>
  );
}

export function StudentFeeDetails() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { setData(unwrap(await api.get("/api/student/fees"))); }
    catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  if (loading) return <LoadingState label="Loading fee details..." />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  return (
    <div>
      <PageHeader title="Fee details" subtitle="Your category-wise fee structure, verified payments and outstanding dues from the fee office." />
      <FeeSummaryView summary={data.summary} feeStructures={data.fee_structures} categories={data.categories} note={data.note} />
    </div>
  );
}

export function StudentPayments() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { setData(unwrap(await api.get("/api/student/payments"))); }
    catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  if (loading) return <LoadingState label="Loading payment history..." />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  return (
    <div>
      <PageHeader title="Payment history" subtitle={`${data.payments_count} verified offline payment record(s) · Total paid ${inr(data.total_paid)} of ${inr(data.total_fee)}`} />
      <InlineAlert tone="info">
        <strong>Offline payments only.</strong> No live online payment gateway is integrated. Every payment listed here was verified and recorded by the fee office, and receipts are downloadable as PDF.
      </InlineAlert>
      <div className="fqa-panel">
        <PaymentsTable payments={data.payments} downloadUrl={(p) => `/api/student/payments/${p.id}/receipt`} />
      </div>
    </div>
  );
}

export function StudentChat() {
  const { user } = useAuth();
  return (
    <div>
      <PageHeader title="Fee Assistant Chat" subtitle="Ask about your dues, payments, deadlines or fee policies in English, Telugu, Hindi, Tamil or code-mixed language." />
      <ChatPanel role="student" studentName={user?.full_name} />
    </div>
  );
}

export { NotificationsPanel, ProfilePanel, titleCase };
