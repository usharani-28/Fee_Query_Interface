import { useCallback, useEffect, useState } from "react";
import {
  FiActivity, FiCheckCircle, FiClock, FiCpu, FiDatabase, FiDollarSign, FiGlobe,
  FiPieChart, FiRefreshCw, FiTrendingUp, FiUsers,
} from "react-icons/fi";
import PaymentsTable from "../components/PaymentsTable";
import ProfilePanel from "../components/ProfilePanel";
import { BarList, ColumnChart, EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, StatCard, fmtDate, fmtDateTime, inr, inrShort, titleCase } from "../components/ui";
import api, { errorMessage, unwrap } from "../services/api";

function useFetch(url) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { setData(unwrap(await api.get(url))); }
    catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [url]);
  useEffect(() => { load(); }, [load]);
  return { data, loading, error, reload: load };
}

export function AdminDashboard() {
  const { data, loading, error, reload } = useFetch("/api/admin/dashboard");
  if (loading) return <LoadingState label="Loading administrator dashboard..." />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const ov = data.overview;
  const fees = data.fee_analytics;
  const qa = data.query_analytics;
  const counts = ov.counts;
  return (
    <div>
      <PageHeader
        title="Fee office overview"
        subtitle={`Live figures from PostgreSQL · generated ${fmtDateTime(data.generated_at || new Date().toISOString())}`}
        actions={<button type="button" className="btn btn-outline-primary btn-sm" onClick={reload}><FiRefreshCw className="me-1" /> Refresh</button>}
      />
      <div className="row g-3 mb-4">
        <div className="col-sm-6 col-xxl-3"><StatCard label="Total fee billed" value={inr(ov.fees.total_fee_billed)} hint={`${counts.fee_structures} fee structure(s)`} icon={<FiDollarSign />} tone="primary" /></div>
        <div className="col-sm-6 col-xxl-3"><StatCard label="Total collected" value={inr(ov.fees.total_collected)} hint={`${counts.payments} verified payment(s)`} icon={<FiCheckCircle />} tone="success" /></div>
        <div className="col-sm-6 col-xxl-3"><StatCard label="Outstanding dues" value={inr(ov.fees.total_outstanding)} hint={`${counts.students_with_dues} student(s) with dues`} icon={<FiClock />} tone="warning" /></div>
        <div className="col-sm-6 col-xxl-3"><StatCard label="Collection rate" value={`${ov.fees.collection_rate_percent}%`} hint={`${counts.students_fully_paid} fully paid · ${counts.students_without_fee_structure} without structure`} icon={<FiTrendingUp />} tone="primary" /></div>
      </div>
      <div className="row g-3 mb-4">
        <div className="col-sm-6 col-xxl-3"><StatCard label="Students" value={counts.students} hint={`${counts.parents} parents · ${counts.admins} admin(s)`} icon={<FiUsers />} tone="primary" /></div>
        <div className="col-sm-6 col-xxl-3"><StatCard label="Processed documents" value={`${counts.documents_processed}/${counts.documents}`} hint={`${counts.document_chunks} indexed chunk(s)`} icon={<FiDatabase />} tone="success" /></div>
        <div className="col-sm-6 col-xxl-3"><StatCard label="Assistant queries logged" value={qa.queries_total} hint={`${qa.grounded_rate_percent}% grounded answers`} icon={<FiActivity />} tone="primary" /></div>
        <div className="col-sm-6 col-xxl-3"><StatCard label="Avg response time" value={`${ov.chat.avg_response_time_ms} ms`} hint={`${counts.chat_sessions} chat session(s) · ${counts.chat_messages} messages`} icon={<FiCpu />} tone="primary" /></div>
      </div>

      <div className="row g-4 mb-4">
        <div className="col-xl-7">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Verified collections · last 6 months</h2>
            {fees.monthly_collections?.length ? (
              <ColumnChart items={fees.monthly_collections} valueKey="amount" labelKey="label" formatter={inrShort} />
            ) : <EmptyState title="No collection data" />}
          </div>
        </div>
        <div className="col-xl-5">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Outstanding by department</h2>
            {fees.by_department?.length ? (
              <BarList items={fees.by_department.map((d) => ({ label: `${d.department} (${d.students})`, value: d.outstanding }))} />
            ) : <EmptyState title="No department data" />}
          </div>
        </div>
      </div>

      <div className="row g-4 mb-4">
        <div className="col-lg-4">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Assistant queries by language</h2>
            {qa.languages?.length ? (
              <BarList items={qa.languages.map((l) => ({ label: l.label, value: l.count, pct: l.percent }))} formatter={(v, item) => `${v} (${item.pct}%)`} />
            ) : <EmptyState title="No queries logged yet" message="Chat questions from students and parents appear here." />}
          </div>
        </div>
        <div className="col-lg-8">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Students with outstanding dues</h2>
            {data.pending_students?.length ? (
              <div className="table-responsive">
                <table className="table table-sm align-middle mb-0">
                  <thead><tr><th>Student</th><th>Roll number</th><th>Department</th><th className="text-end">Outstanding</th><th>Next due</th></tr></thead>
                  <tbody>
                    {data.pending_students.map((s) => (
                      <tr key={s.student_id}>
                        <td className="fw-semibold">{s.full_name}</td>
                        <td>{s.roll_number}</td>
                        <td>{s.department}</td>
                        <td className="text-end">{inr(s.outstanding)}</td>
                        <td>{s.next_due_date ? `${fmtDate(s.next_due_date.due_date)} (${s.next_due_date.overdue ? "overdue" : "upcoming"})` : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState title="No pending dues" />}
          </div>
        </div>
      </div>

      <div className="fqa-panel">
        <div className="d-flex justify-content-between align-items-center mb-3">
          <h2 className="h6 fw-bold mb-0">Recent verified payments</h2>
        </div>
        <PaymentsTable payments={data.recent_payments?.map((p) => ({ ...p, receipt: p.receipt }))} showStudent downloadUrl={(p) => `/api/admin/receipts/${p.id}`} emptyMessage="Record a payment from Fee Management to see it here." />
      </div>
    </div>
  );
}

export function AdminAnalytics() {
  const { data, loading, error, reload } = useFetch("/api/admin/analytics");
  if (loading) return <LoadingState label="Computing analytics..." />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const fees = data.fee_analytics;
  const qa = data.query_analytics;
  const ov = data.overview;
  return (
    <div>
      <PageHeader
        title="Analytics & RAG usage"
        subtitle={`Measured from real database rows and query logs · generated ${fmtDateTime(data.generated_at)}`}
        actions={<button type="button" className="btn btn-outline-primary btn-sm" onClick={reload}><FiRefreshCw className="me-1" /> Refresh</button>}
      />
      <div className="row g-3 mb-4">
        <div className="col-sm-6 col-xl-3"><StatCard label="Queries logged" value={qa.queries_total} hint={`${qa.grounded_count} grounded`} icon={<FiActivity />} tone="primary" /></div>
        <div className="col-sm-6 col-xl-3"><StatCard label="Grounded rate" value={`${qa.grounded_rate_percent}%`} hint="Answered from authorized records or documents" icon={<FiCheckCircle />} tone="success" /></div>
        <div className="col-sm-6 col-xl-3"><StatCard label="Avg response time" value={`${qa.avg_response_time_ms} ms`} hint="Includes deterministic answers and retrieval" icon={<FiClock />} tone="primary" /></div>
        <div className="col-sm-6 col-xl-3"><StatCard label="Vector chunks" value={ov.counts.document_chunks} hint={`${ov.counts.documents_processed} processed document(s)`} icon={<FiDatabase />} tone="success" /></div>
      </div>

      <div className="row g-4 mb-4">
        <div className="col-xl-7">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Monthly verified collections</h2>
            {fees.monthly_collections?.length ? <ColumnChart items={fees.monthly_collections} valueKey="amount" labelKey="label" formatter={inrShort} /> : <EmptyState title="No collections" />}
          </div>
        </div>
        <div className="col-xl-5">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Payment methods (verified records)</h2>
            {fees.payment_methods?.length ? (
              <BarList items={fees.payment_methods.map((m) => ({ label: `${m.label} (${m.count})`, value: m.amount }))} />
            ) : <EmptyState title="No payment methods recorded" />}
            <p className="small text-muted mt-3 mb-0">{fees.payment_note}</p>
          </div>
        </div>
      </div>

      <div className="row g-4 mb-4">
        <div className="col-xl-6">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Fee collection by department</h2>
            <div className="table-responsive">
              <table className="table table-sm align-middle mb-0">
                <thead><tr><th>Department</th><th className="text-end">Students</th><th className="text-end">Billed</th><th className="text-end">Paid</th><th className="text-end">Outstanding</th><th className="text-end">Rate</th></tr></thead>
                <tbody>
                  {fees.by_department.map((d) => (
                    <tr key={d.department}>
                      <td className="fw-semibold">{d.department}</td><td className="text-end">{d.students}</td>
                      <td className="text-end">{inr(d.total_fee)}</td><td className="text-end text-success">{inr(d.paid)}</td>
                      <td className="text-end">{inr(d.outstanding)}</td><td className="text-end">{d.collection_rate_percent}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        <div className="col-xl-6">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Fee categories · billed vs collected</h2>
            <div className="table-responsive">
              <table className="table table-sm align-middle mb-0">
                <thead><tr><th>Category</th><th className="text-end">Billed</th><th className="text-end">Paid</th><th className="text-end">Outstanding</th><th className="text-end">Rate</th></tr></thead>
                <tbody>
                  {fees.by_category.map((c) => (
                    <tr key={c.category_id}>
                      <td className="fw-semibold">{c.category_name}</td><td className="text-end">{inr(c.amount)}</td>
                      <td className="text-end text-success">{inr(c.paid)}</td><td className="text-end">{inr(c.outstanding)}</td><td className="text-end">{c.collection_rate_percent}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div className="row g-4 mb-4">
        <div className="col-xl-4">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3"><FiGlobe className="me-2" />Queries by language</h2>
            {qa.languages?.length ? <BarList items={qa.languages.map((l) => ({ label: l.label, value: l.count }))} formatter={(v, item) => `${v} (${item.percent}%)`} /> : <EmptyState title="No queries logged yet" />}
          </div>
        </div>
        <div className="col-xl-4">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3"><FiCpu className="me-2" />Answer providers</h2>
            {qa.providers?.length ? <BarList items={qa.providers.map((p) => ({ label: titleCase(p.provider), value: p.count }))} formatter={(v, item) => `${v} (${item.percent}%)`} color="var(--fqa-accent)" /> : <EmptyState title="No provider data" />}
            <p className="small text-muted mt-3 mb-0">When no Gemini key is configured, the extractive fallback answers policy questions with quoted document passages and records questions with deterministic templates.</p>
          </div>
        </div>
        <div className="col-xl-4">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3"><FiTrendingUp className="me-2" />Queries · last 14 days</h2>
            {qa.queries_per_day?.length ? <ColumnChart items={qa.queries_per_day} valueKey="count" labelKey="label" formatter={(v) => v} /> : <EmptyState title="No daily data" />}
          </div>
        </div>
      </div>

      <div className="row g-4">
        <div className="col-xl-5">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3"><FiPieChart className="me-2" />Most frequent questions</h2>
            {qa.top_questions?.length ? (
              <ol className="mb-0 ps-3">
                {qa.top_questions.map((q) => (
                  <li key={q.question} className="mb-2"><span className="me-2">{q.question}</span><span className="badge text-bg-light border">{q.count}×</span></li>
                ))}
              </ol>
            ) : <EmptyState title="No questions logged yet" message="Open the Fee Assistant chat as a student or parent to create real query logs." />}
          </div>
        </div>
        <div className="col-xl-7">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold mb-3">Recent queries</h2>
            {qa.recent_queries?.length ? (
              <div className="table-responsive">
                <table className="table table-sm align-middle mb-0">
                  <thead><tr><th>Question</th><th>Language</th><th>Role</th><th>Provider</th><th>Grounded</th><th className="text-end">Time</th></tr></thead>
                  <tbody>
                    {qa.recent_queries.map((q) => (
                      <tr key={q.id}>
                        <td className="small">{q.query_text}</td>
                        <td className="small text-uppercase">{q.detected_language}</td>
                        <td className="small text-capitalize">{q.role}</td>
                        <td className="small">{titleCase(q.provider)}</td>
                        <td><span className={`badge text-bg-${q.grounded ? "success" : "secondary"}`}>{q.grounded ? "Yes" : "No"}</span></td>
                        <td className="text-end small text-nowrap">{q.response_time_ms} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState title="No queries logged yet" />}
          </div>
        </div>
      </div>
      <div className="mt-3"><InlineAlert tone="info"><strong>Data honesty:</strong> charts are computed on each request from the current PostgreSQL records. Query logs only include real chat/ask requests; the evaluation harness runs with logging disabled so benchmark questions do not inflate these charts.</InlineAlert></div>
    </div>
  );
}

export function AdminProfile() {
  return <ProfilePanel role="admin" />;
}
