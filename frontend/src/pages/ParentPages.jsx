import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FiBell, FiMessageSquare, FiUsers } from "react-icons/fi";
import { ChildSelector, useParentStudent } from "../components/parentStudent";
import { SummaryStats } from "../components/FeeSummaryView";
import FeeSummaryView from "../components/FeeSummaryView";
import PaymentsTable from "../components/PaymentsTable";
import ChatPanel from "../components/ChatPanel";
import NotificationsPanel from "../components/NotificationsPanel";
import ProfilePanel from "../components/ProfilePanel";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, fmtDateTime, inr } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import api, { errorMessage, unwrap } from "../services/api";

function useLinked() {
  const linked = useParentStudent();
  const { students, selectedId, setSelectedId, reload } = linked;
  const selector = (
    <ChildSelector students={students} selectedId={selectedId} onChange={setSelectedId} />
  );
  return { ...linked, selector, reload };
}

export function ParentDashboard() {
  const { user } = useAuth();
  const { students, selectedId, setSelectedId, selectedStudent, loading: linkedLoading, error: linkedError, selector, reload } = useLinked();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!selectedId) return;
    setLoading(true);
    setError("");
    try {
      setData(unwrap(await api.get(`/api/parent/dashboard?student_id=${selectedId}`)));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => { load(); }, [load]);

  if (linkedLoading) return <LoadingState label="Loading linked students..." />;
  if (linkedError) return <ErrorState message={linkedError} onRetry={reload} />;
  if (!students.length) {
    return (
      <div className="fqa-panel">
        <EmptyState icon={<FiUsers size={24} />} title="No linked students" message="Your parent account is not linked to a student yet. Please contact the fee-office administrator." />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title={`Welcome, ${user?.full_name?.split(" ")[0] || "Parent"}`}
        subtitle="View fee summaries for your linked children. Select one child at a time — records are never mixed."
        actions={<Link to="/parent/chat" className="btn btn-primary"><FiMessageSquare className="me-2" /> Ask about {selectedStudent?.full_name?.split(" ")[0] || "your child"}</Link>}
      />
      <div className="fqa-panel py-3 mb-4">
        {selector}
        {students.length > 1 && (
          <div className="d-flex flex-wrap gap-2 mt-3">
            {students.map((s) => (
              <button type="button" key={s.id} className={`fqa-child-chip ${selectedId === s.id ? "active" : ""}`} onClick={() => setSelectedId(s.id)}>
                {selectedId === s.id ? "Viewing: " : "Switch: "}{s.full_name} ({s.roll_number})
              </button>
            ))}
          </div>
        )}
      </div>
      {loading ? <LoadingState label="Loading your child's fee summary..." /> : error ? <ErrorState message={error} onRetry={load} /> : data && (
        <>
          <div className="d-flex flex-wrap align-items-center gap-2 mb-3">
            <span className="badge text-bg-primary">{selectedStudent?.full_name}</span>
            <span className="text-muted small">{selectedStudent?.roll_number} · {selectedStudent?.department} · Year {selectedStudent?.year_of_study}, Semester {selectedStudent?.semester}</span>
          </div>
          {data.needs_student_selection ? (
            <InlineAlert tone="info">{data.note}</InlineAlert>
          ) : (
            <>
              <SummaryStats summary={data.summary} />
              <div className="row g-4">
                <div className="col-xl-7">
                  <div className="fqa-panel h-100">
                    <div className="d-flex justify-content-between align-items-center mb-3">
                      <h2 className="h6 fw-bold mb-0">Recent verified payments</h2>
                      <Link to="/parent/payments" className="small">View all</Link>
                    </div>
                    <PaymentsTable payments={data.recent_payments} downloadUrl={(p) => p.receipt?.download_url} />
                    <p className="small text-muted mt-3 mb-0">{data.note}</p>
                  </div>
                </div>
                <div className="col-xl-5">
                  <div className="fqa-panel mb-4">
                    <div className="d-flex justify-content-between align-items-center mb-3">
                      <h2 className="h6 fw-bold mb-0">Latest notifications</h2>
                      <span className="badge text-bg-primary">{data.unread_count} unread</span>
                    </div>
                    {data.notifications?.length ? data.notifications.map((n) => (
                      <div key={n.id} className={`fqa-notification ${n.is_read ? "is-read" : "is-unread"}`}>
                        <div className="fw-semibold small">{n.title}</div>
                        <div className="small text-muted">{n.message}</div>
                        <div className="small text-muted mt-1">{fmtDateTime(n.created_at)}</div>
                      </div>
                    )) : <EmptyState title="No notifications" icon={<FiBell size={24} />} />}
                    <Link to="/parent/notifications" className="btn btn-sm btn-outline-primary mt-3">Open notifications</Link>
                  </div>
                  <div className="fqa-panel">
                    <h2 className="h6 fw-bold mb-2">Quick links</h2>
                    <div className="d-grid gap-2">
                      <Link to="/parent/fees" className="btn btn-outline-primary btn-sm">Fee details for {selectedStudent?.full_name?.split(" ")[0]}</Link>
                      <Link to="/parent/chat" className="btn btn-outline-primary btn-sm">Fee assistant chat</Link>
                    </div>
                  </div>
                </div>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}

export function ParentFeeDetails() {
  const { students, selectedId, loading: linkedLoading, error: linkedError, selector, reload } = useLinked();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    if (!selectedId) return;
    setLoading(true); setError("");
    try { setData(unwrap(await api.get(`/api/parent/fees?student_id=${selectedId}`))); }
    catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [selectedId]);
  useEffect(() => { load(); }, [load]);
  if (linkedLoading) return <LoadingState />;
  if (linkedError) return <ErrorState message={linkedError} onRetry={reload} />;
  if (!students.length) return <div className="fqa-panel"><EmptyState title="No linked students" message="Ask the administrator to link a student to your parent account." /></div>;
  return (
    <div>
      <PageHeader title="Fee details" subtitle="Category-wise fees for the selected child only." />
      <div className="fqa-panel py-3 mb-4">{selector}</div>
      {loading ? <LoadingState label="Loading fee details..." /> : error ? <ErrorState message={error} onRetry={load} /> : data && (
        <FeeSummaryView summary={data.summary} feeStructures={data.fee_structures} note={data.note} />
      )}
    </div>
  );
}

export function ParentPayments() {
  const { students, selectedId, loading: linkedLoading, error: linkedError, selector, reload } = useLinked();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    if (!selectedId) return;
    setLoading(true); setError("");
    try { setData(unwrap(await api.get(`/api/parent/payments?student_id=${selectedId}`))); }
    catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [selectedId]);
  useEffect(() => { load(); }, [load]);
  if (linkedLoading) return <LoadingState />;
  if (linkedError) return <ErrorState message={linkedError} onRetry={reload} />;
  if (!students.length) return <div className="fqa-panel"><EmptyState title="No linked students" message="Ask the administrator to link a student to your parent account." /></div>;
  return (
    <div>
      <PageHeader title="Payment history" subtitle={data ? `${data.student.full_name} (${data.student.roll_number}) · ${data.payments_count} verified payment(s) · Paid ${inr(data.total_paid)} of ${inr(data.total_fee)}` : "Verified offline fee-office payments for the selected child."} />
      <div className="fqa-panel py-3 mb-4">{selector}</div>
      <InlineAlert tone="info"><strong>Offline payments only.</strong> No live online payment gateway is integrated. Receipts are generated from admin-verified fee-office records.</InlineAlert>
      {loading ? <LoadingState label="Loading payment history..." /> : error ? <ErrorState message={error} onRetry={load} /> : data && (
        <div className="fqa-panel">
          <PaymentsTable payments={data.payments} downloadUrl={(p) => p.receipt?.download_url || `/api/parent/receipts/${p.receipt?.id}`} />
          <p className="small text-muted mt-3 mb-0">{data.note}</p>
        </div>
      )}
    </div>
  );
}

export function ParentChat() {
  const { students, selectedId, setSelectedId, selectedStudent, loading, error, reload } = useLinked();
  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!students.length) return <div className="fqa-panel"><EmptyState title="No linked students" message="Ask the administrator to link a student to your parent account." /></div>;
  return (
    <div>
      <PageHeader title="Fee Assistant Chat" subtitle="Ask about the selected child's dues or fee policies in English, Telugu, Hindi, Tamil or code-mixed language." />
      <div className="fqa-panel py-3 mb-4">
        <ChildSelector students={students} selectedId={selectedId} onChange={setSelectedId} label="Chatting about" />
      </div>
      <ChatPanel key={selectedId} role="parent" studentId={selectedId} studentName={selectedStudent ? `${selectedStudent.full_name} (${selectedStudent.roll_number})` : ""} />
    </div>
  );
}

export function ParentNotifications() { return <NotificationsPanel role="parent" />; }
export function ParentProfile() { return <ProfilePanel role="parent" />; }
