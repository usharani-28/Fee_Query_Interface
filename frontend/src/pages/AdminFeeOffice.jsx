import { Fragment, useCallback, useEffect, useState } from "react";
import {
  FiAlertTriangle, FiCheckCircle, FiCpu, FiDatabase, FiFileText, FiLayers, FiPlus, FiRefreshCw,
  FiTrash2, FiUploadCloud, FiX,
} from "react-icons/fi";
import PaymentsTable from "../components/PaymentsTable";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, StatusBadge, fmtDate, fmtDateTime, inr, titleCase } from "../components/ui";
import api, { errorMessage, unwrap } from "../services/api";

const PAYMENT_METHODS = [
  ["offline_record", "Fee office record (offline)"], ["cash", "Cash (recorded at fee office)"],
  ["upi", "UPI (recorded at fee office)"], ["card", "Card (recorded at fee office)"],
  ["net_banking", "Net banking (recorded at fee office)"], ["demand_draft", "Demand draft"], ["cheque", "Cheque"],
];

const DOCUMENT_CATEGORIES = [
  ["fee_structure", "Fee Structure"], ["fee_circular", "Fee Circular / Notice"], ["scholarship_policy", "Scholarship Policy"],
  ["refund_policy", "Refund Policy"], ["payment_guideline", "Payment Guidelines"], ["fee_brochure", "Fee Brochure"],
  ["academic_calendar", "Academic Calendar"], ["other", "Other"],
];

function todayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function AdminFees() {
  const [tab, setTab] = useState("categories");
  const [categories, setCategories] = useState([]);
  const [structures, setStructures] = useState([]);
  const [payments, setPayments] = useState([]);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);

  const [catForm, setCatForm] = useState({ id: null, name: "", code: "", description: "" });
  const [structForm, setStructForm] = useState({
    student_id: "", title: "", academic_year: "2026-2027", year_of_study: "1", semester: "1", notes: "",
    details: [{ fee_category_id: "", amount: "", due_date: "", description: "" }],
  });
  const [payForm, setPayForm] = useState({
    student_id: "", fee_category_id: "", fee_structure_id: "", amount: "", payment_date: todayISO(),
    payment_method: "offline_record", reference_number: "", remarks: "",
  });

  const load = useCallback(async () => {
    setError("");
    try {
      const [cRes, sRes, pRes, stRes] = await Promise.all([
        api.get("/api/admin/fees/categories"), api.get("/api/admin/fees/structures"),
        api.get("/api/admin/fees/payments"), api.get("/api/admin/students"),
      ]);
      setCategories(unwrap(cRes)?.categories || []);
      setStructures(unwrap(sRes)?.structures || []);
      setPayments(unwrap(pRes)?.payments || []);
      setStudents(unwrap(stRes)?.students || []);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const reload = async () => { await load(); };

  // ----- categories
  const saveCategory = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setNotice(null);
    try {
      const payload = { name: catForm.name, code: catForm.code, description: catForm.description || null };
      if (catForm.id) await api.put(`/api/admin/fees/categories/${catForm.id}`, payload);
      else await api.post("/api/admin/fees/categories", payload);
      setNotice({ tone: "success", text: catForm.id ? "Fee category updated." : "Fee category created." });
      setCatForm({ id: null, name: "", code: "", description: "" }); await reload();
    } catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  };
  const deleteCategory = async (c) => {
    if (!window.confirm(`Delete fee category "${c.name}"? Categories used by fee structures cannot be deleted.`)) return;
    setError(""); setNotice(null);
    try { await api.delete(`/api/admin/fees/categories/${c.id}`); await reload(); }
    catch (err) { setError(errorMessage(err)); }
  };

  // ----- structures
  const onStructStudent = (id) => {
    const student = students.find((s) => String(s.id) === String(id));
    setStructForm({
      ...structForm, student_id: id,
      academic_year: student?.academic_year || structForm.academic_year,
      year_of_study: String(student?.year_of_study || structForm.year_of_study),
      semester: String(student?.semester || structForm.semester),
      title: structForm.title || (student ? `Fee structure ${student.academic_year} - Semester ${student.semester}` : ""),
    });
  };
  const setDetail = (index, key, value) => {
    const details = structForm.details.map((d, i) => (i === index ? { ...d, [key]: value } : d));
    setStructForm({ ...structForm, details });
  };
  const createStructure = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setNotice(null);
    try {
      const payload = {
        student_id: Number(structForm.student_id), title: structForm.title, academic_year: structForm.academic_year,
        year_of_study: Number(structForm.year_of_study), semester: Number(structForm.semester), notes: structForm.notes || null,
        details: structForm.details.map((d) => ({
          fee_category_id: Number(d.fee_category_id), amount: Number(d.amount), due_date: d.due_date || null, description: d.description || null,
        })),
      };
      const data = unwrap(await api.post("/api/admin/fees/structures", payload));
      setNotice({ tone: "success", text: `Fee structure created with total ${inr(data.total_amount)}.` });
      setStructForm({ student_id: "", title: "", academic_year: "2026-2027", year_of_study: "1", semester: "1", notes: "", details: [{ fee_category_id: "", amount: "", due_date: "", description: "" }] });
      await reload();
    } catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  };
  const deleteStructure = async (s) => {
    if (!window.confirm(`Delete fee structure "${s.title}"? Structures referenced by payments cannot be deleted.`)) return;
    setError(""); setNotice(null);
    try { await api.delete(`/api/admin/fees/structures/${s.id}`); await reload(); }
    catch (err) { setError(errorMessage(err)); }
  };

  // ----- payments
  const recordPayment = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setNotice(null);
    try {
      const payload = {
        student_id: Number(payForm.student_id), amount: Number(payForm.amount), payment_date: payForm.payment_date,
        payment_method: payForm.payment_method, remarks: payForm.remarks || null,
      };
      if (payForm.fee_category_id) payload.fee_category_id = Number(payForm.fee_category_id);
      if (payForm.fee_structure_id) payload.fee_structure_id = Number(payForm.fee_structure_id);
      if (payForm.reference_number) payload.reference_number = payForm.reference_number;
      const data = unwrap(await api.post("/api/admin/fees/payments", payload));
      setNotice({ tone: "success", text: `Payment recorded as verified offline fee-office record · Receipt ${data.receipt?.receipt_number || "issued"}.` });
      setPayForm({ student_id: "", fee_category_id: "", fee_structure_id: "", amount: "", payment_date: todayISO(), payment_method: "offline_record", reference_number: "", remarks: "" });
      await reload();
    } catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  };
  const deletePayment = async (p) => {
    if (!window.confirm(`Delete payment ${p.receipt?.receipt_number || p.id} of ${inr(p.amount)}? Its receipt will also be removed.`)) return;
    setError(""); setNotice(null);
    try { await api.delete(`/api/admin/fees/payments/${p.id}`); await reload(); }
    catch (err) { setError(errorMessage(err)); }
  };

  if (loading) return <LoadingState label="Loading fee office data..." />;

  const studentById = Object.fromEntries(students.map((s) => [s.id, s]));
  const selectedPayStudent = payForm.student_id ? studentById[Number(payForm.student_id)] : null;
  const payStructures = payForm.student_id ? structures.filter((s) => String(s.student_id) === String(payForm.student_id)) : [];

  return (
    <div>
      <PageHeader
        title="Fee management"
        subtitle="Categories, student fee structures and verified offline payments with automatic receipts."
        actions={<button type="button" className="btn btn-outline-primary btn-sm" onClick={reload}><FiRefreshCw className="me-1" /> Refresh</button>}
      />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}
      {notice && <InlineAlert tone={notice.tone || "success"} dismissible onClose={() => setNotice(null)}>{notice.text}</InlineAlert>}

      <ul className="nav nav-pills fqa-pills mb-4">
        {[["categories", "Fee categories", FiLayers], ["structures", "Fee structures", FiFileText], ["payments", "Payments & receipts", FiCheckCircle]].map(([key, label, Icon]) => (
          <li className="nav-item" key={key}><button type="button" className={`nav-link ${tab === key ? "active" : ""}`} onClick={() => setTab(key)}><Icon className="me-2" />{label}</button></li>
        ))}
      </ul>

      {tab === "categories" && (
        <div className="row g-4">
          <div className="col-xl-4">
            <div className="fqa-panel">
              <h2 className="h6 fw-bold mb-3">{catForm.id ? "Edit category" : "Add fee category"}</h2>
              <form className="d-flex flex-column gap-3" onSubmit={saveCategory}>
                <div><label className="form-label">Name</label><input className="form-control" required value={catForm.name} onChange={(e) => setCatForm({ ...catForm, name: e.target.value })} placeholder="e.g. Tuition Fee" /></div>
                <div><label className="form-label">Code</label><input className="form-control" required value={catForm.code} onChange={(e) => setCatForm({ ...catForm, code: e.target.value })} placeholder="e.g. tuition" /></div>
                <div><label className="form-label">Description</label><textarea className="form-control" rows={2} value={catForm.description} onChange={(e) => setCatForm({ ...catForm, description: e.target.value })} /></div>
                <div className="d-flex gap-2">
                  <button type="submit" className="btn btn-primary" disabled={busy}>{catForm.id ? "Save changes" : "Add category"}</button>
                  {catForm.id && <button type="button" className="btn btn-outline-secondary" onClick={() => setCatForm({ id: null, name: "", code: "", description: "" })}>Cancel</button>}
                </div>
              </form>
            </div>
          </div>
          <div className="col-xl-8">
            <div className="fqa-panel">
              <h2 className="h6 fw-bold mb-3">Categories ({categories.length})</h2>
              {!categories.length ? <EmptyState title="No fee categories" /> : (
                <div className="table-responsive">
                  <table className="table align-middle mb-0">
                    <thead><tr><th>Name</th><th>Code</th><th>Description</th><th className="text-end">Actions</th></tr></thead>
                    <tbody>
                      {categories.map((c) => (
                        <tr key={c.id}>
                          <td className="fw-semibold">{c.name}</td><td><code>{c.code}</code></td><td className="small text-muted">{c.description || "—"}</td>
                          <td className="text-end">
                            <div className="d-flex gap-1 justify-content-end">
                              <button type="button" className="btn btn-sm btn-outline-primary" onClick={() => setCatForm({ id: c.id, name: c.name, code: c.code, description: c.description || "" })}>Edit</button>
                              <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => deleteCategory(c)} title="Delete category"><FiTrash2 /></button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === "structures" && (
        <div className="row g-4">
          <div className="col-xl-5">
            <div className="fqa-panel">
              <h2 className="h6 fw-bold mb-3">Add fee structure</h2>
              <form className="row g-3" onSubmit={createStructure}>
                <div className="col-12">
                  <label className="form-label">Student</label>
                  <select className="form-select" required value={structForm.student_id} onChange={(e) => onStructStudent(e.target.value)}>
                    <option value="">Select student…</option>
                    {students.map((s) => <option key={s.id} value={s.id}>{s.full_name} · {s.roll_number} · {s.department}</option>)}
                  </select>
                  {structForm.student_id && studentById[Number(structForm.student_id)] && (
                    <div className="form-text">Existing structures: {structures.filter((s) => s.student_id === Number(structForm.student_id)).map((s) => `AY ${s.academic_year} Y${s.year_of_study} S${s.semester}`).join("; ") || "none"}. A student/AY/term combination can only have one structure.</div>
                  )}
                </div>
                <div className="col-12"><label className="form-label">Title</label><input className="form-control" value={structForm.title} onChange={(e) => setStructForm({ ...structForm, title: e.target.value })} placeholder="Fee structure 2026-2027 - Semester 1" /></div>
                <div className="col-md-4"><label className="form-label">Academic year</label><input className="form-control" required value={structForm.academic_year} onChange={(e) => setStructForm({ ...structForm, academic_year: e.target.value })} /></div>
                <div className="col-md-4"><label className="form-label">Year of study</label><input type="number" min="1" max="5" className="form-control" required value={structForm.year_of_study} onChange={(e) => setStructForm({ ...structForm, year_of_study: e.target.value })} /></div>
                <div className="col-md-4"><label className="form-label">Semester</label><input type="number" min="1" max="10" className="form-control" required value={structForm.semester} onChange={(e) => setStructForm({ ...structForm, semester: e.target.value })} /></div>
                <div className="col-12">
                  <div className="d-flex justify-content-between align-items-center mb-1">
                    <label className="form-label mb-0">Fee details <span className="text-muted small">(one row per category, no duplicates)</span></label>
                    <button type="button" className="btn btn-sm btn-outline-primary" onClick={() => setStructForm({ ...structForm, details: [...structForm.details, { fee_category_id: "", amount: "", due_date: "", description: "" }] })}><FiPlus className="me-1" /> Add row</button>
                  </div>
                  {structForm.details.map((d, index) => (
                    <div className="fqa-detail-row" key={index}>
                      <select className="form-select form-select-sm" required value={d.fee_category_id} onChange={(e) => setDetail(index, "fee_category_id", e.target.value)}>
                        <option value="">Category…</option>
                        {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                      </select>
                      <input type="number" step="0.01" min="1" className="form-control form-control-sm" required placeholder="Amount" value={d.amount} onChange={(e) => setDetail(index, "amount", e.target.value)} />
                      <input type="date" className="form-control form-control-sm" value={d.due_date} onChange={(e) => setDetail(index, "due_date", e.target.value)} title="Due date (optional)" />
                      <input className="form-control form-control-sm" placeholder="Description" value={d.description} onChange={(e) => setDetail(index, "description", e.target.value)} />
                      <button type="button" className="btn btn-sm btn-outline-danger" disabled={structForm.details.length === 1} onClick={() => setStructForm({ ...structForm, details: structForm.details.filter((_, i) => i !== index) })} title="Remove row"><FiX /></button>
                    </div>
                  ))}
                </div>
                <div className="col-12"><label className="form-label">Notes <span className="text-muted small">(optional)</span></label><input className="form-control" value={structForm.notes} onChange={(e) => setStructForm({ ...structForm, notes: e.target.value })} /></div>
                <div className="col-12"><button type="submit" className="btn btn-primary" disabled={busy || !categories.length || !structForm.student_id}>{busy && <span className="spinner-border spinner-border-sm me-2" />}Create fee structure</button></div>
              </form>
            </div>
          </div>
          <div className="col-xl-7">
            <div className="fqa-panel">
              <h2 className="h6 fw-bold mb-3">Fee structures ({structures.length})</h2>
              {!structures.length ? <EmptyState title="No fee structures yet" icon={<FiFileText size={24} />} /> : (
                <div className="d-flex flex-column gap-3">
                  {structures.map((s) => {
                    const st = studentById[s.student_id];
                    return (
                      <div className="fqa-structure-card" key={s.id}>
                        <div className="d-flex justify-content-between gap-2">
                          <div>
                            <div className="fw-semibold">{s.title}</div>
                            <div className="small text-muted">{st ? `${st.full_name} (${st.roll_number})` : `Student #${s.student_id}`} · AY {s.academic_year} · Year {s.year_of_study} · Sem {s.semester}</div>
                          </div>
                          <div className="text-end">
                            <div className="fw-bold">{inr(s.total_amount)}</div>
                            <div className="small text-muted">Paid {inr(s.paid_amount)} · Pending {inr(s.outstanding_amount)}</div>
                            <button type="button" className="btn btn-sm btn-outline-danger mt-1" onClick={() => deleteStructure(s)} title="Delete structure"><FiTrash2 /></button>
                          </div>
                        </div>
                        <div className="table-responsive mt-2">
                          <table className="table table-sm mb-0">
                            <thead><tr><th>Category</th><th>Description</th><th className="text-end">Amount</th><th>Due date</th></tr></thead>
                            <tbody>
                              {s.details.map((d) => <tr key={d.id}><td>{d.category_name}</td><td className="small text-muted">{d.description || "—"}</td><td className="text-end">{inr(d.amount)}</td><td>{fmtDate(d.due_date)}</td></tr>)}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === "payments" && (
        <>
          <div className="fqa-panel mb-4">
            <h2 className="h6 fw-bold mb-1">Record offline payment</h2>
            <p className="small text-muted">Payments are admin-verified fee-office records. No online payment gateway exists; a receipt number is generated automatically.</p>
            <form className="row g-3" onSubmit={recordPayment}>
              <div className="col-md-4">
                <label className="form-label">Student</label>
                <select className="form-select" required value={payForm.student_id} onChange={(e) => setPayForm({ ...payForm, student_id: e.target.value, fee_structure_id: "", fee_category_id: "" })}>
                  <option value="">Select student…</option>
                  {students.map((s) => <option key={s.id} value={s.id}>{s.full_name} · {s.roll_number} · {s.department}</option>)}
                </select>
                {selectedPayStudent?.fee_summary && <div className="form-text">Outstanding: {inr(selectedPayStudent.fee_summary.outstanding)} of {inr(selectedPayStudent.fee_summary.total_fee)}.</div>}
              </div>
              <div className="col-md-3">
                <label className="form-label">Fee category <span className="text-muted small">(optional)</span></label>
                <select className="form-select" value={payForm.fee_category_id} onChange={(e) => setPayForm({ ...payForm, fee_category_id: e.target.value })}>
                  <option value="">Unallocated / general</option>
                  {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
              <div className="col-md-3">
                <label className="form-label">Fee structure <span className="text-muted small">(optional)</span></label>
                <select className="form-select" value={payForm.fee_structure_id} onChange={(e) => setPayForm({ ...payForm, fee_structure_id: e.target.value })}>
                  <option value="">Not linked to a structure</option>
                  {payStructures.map((s) => <option key={s.id} value={s.id}>{s.title} (AY {s.academic_year})</option>)}
                </select>
              </div>
              <div className="col-md-2"><label className="form-label">Amount (₹)</label><input type="number" step="0.01" min="1" className="form-control" required value={payForm.amount} onChange={(e) => setPayForm({ ...payForm, amount: e.target.value })} /></div>
              <div className="col-md-3"><label className="form-label">Payment date</label><input type="date" max={todayISO()} className="form-control" required value={payForm.payment_date} onChange={(e) => setPayForm({ ...payForm, payment_date: e.target.value })} /></div>
              <div className="col-md-3"><label className="form-label">Payment method</label><select className="form-select" value={payForm.payment_method} onChange={(e) => setPayForm({ ...payForm, payment_method: e.target.value })}>{PAYMENT_METHODS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
              <div className="col-md-3"><label className="form-label">Reference number <span className="text-muted small">(optional)</span></label><input className="form-control" value={payForm.reference_number} onChange={(e) => setPayForm({ ...payForm, reference_number: e.target.value })} placeholder="Auto-generated if blank" /></div>
              <div className="col-md-3"><label className="form-label">Remarks <span className="text-muted small">(optional)</span></label><input className="form-control" value={payForm.remarks} onChange={(e) => setPayForm({ ...payForm, remarks: e.target.value })} /></div>
              <div className="col-12"><button type="submit" className="btn btn-primary" disabled={busy || !payForm.student_id}>{busy && <span className="spinner-border spinner-border-sm me-2" />}Record verified payment</button></div>
            </form>
          </div>
          <div className="fqa-panel">
            <h2 className="h6 fw-bold mb-3">All verified payments ({payments.length})</h2>
            <PaymentsTable
              payments={payments} showStudent downloadUrl={(p) => `/api/admin/receipts/${p.id}`}
              onDelete={deletePayment} emptyMessage="No payments recorded yet."
            />
          </div>
        </>
      )}
    </div>
  );
}

export function AdminPending() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { setData(unwrap(await api.get("/api/admin/fees/pending"))); }
    catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  if (loading) return <LoadingState label="Loading pending dues..." />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  const rows = data.pending_dues || [];
  const total = rows.reduce((sum, r) => sum + Number(r.outstanding || 0), 0);
  return (
    <div>
      <PageHeader title="Pending dues" subtitle={`${rows.length} student(s) with outstanding fees · combined outstanding ${inr(total)}`} actions={<button type="button" className="btn btn-outline-primary btn-sm" onClick={load}><FiRefreshCw className="me-1" /> Refresh</button>} />
      <div className="fqa-panel">
        {!rows.length ? <EmptyState title="No pending dues" icon={<FiCheckCircle size={24} />} /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Student</th><th>Roll no.</th><th>Department</th><th className="text-end">Total fee</th><th className="text-end">Paid</th><th className="text-end">Outstanding</th><th>Next due date</th><th>Status</th></tr></thead>
              <tbody>
                {rows.map((d) => (
                  <tr key={d.student_id}>
                    <td className="fw-semibold">{d.full_name}</td><td>{d.roll_number}</td><td>{d.department}</td>
                    <td className="text-end">{inr(d.total_fee)}</td><td className="text-end text-success">{inr(d.total_paid)}</td>
                    <td className="text-end fw-bold">{inr(d.outstanding)}</td>
                    <td>{d.next_due_date ? <>{fmtDate(d.next_due_date.due_date)}<div className="small text-muted">{d.next_due_date.category}{d.next_due_date.overdue ? " · overdue" : ""}</div></> : "—"}</td>
                    <td><StatusBadge status={d.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function AdminDocuments() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState("");
  const [form, setForm] = useState({ file: null, title: "", category: "fee_circular", academic_year: "2026-2027", department: "", auto_process: true });
  const [expanded, setExpanded] = useState(null);
  const [detail, setDetail] = useState(null);

  const load = useCallback(async () => {
    setError("");
    try { setData(unwrap(await api.get("/api/documents"))); }
    catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const upload = async (e) => {
    e.preventDefault(); setError(""); setNotice(null);
    if (!form.file) { setError("Choose a PDF file first."); return; }
    setBusy("upload");
    try {
      const fd = new FormData();
      fd.append("file", form.file);
      fd.append("category", form.category);
      fd.append("auto_process", form.auto_process ? "true" : "false");
      if (form.title) fd.append("title", form.title);
      if (form.academic_year) fd.append("academic_year", form.academic_year);
      if (form.department) fd.append("department", form.department);
      const res = await api.post("/api/documents/upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      const result = unwrap(res);
      if (result?.processed) setNotice({ tone: "success", text: `Uploaded and indexed "${result.document.title}" (${result.document.chunk_count} chunks, ${result.document.page_count} page(s)).` });
      else setNotice({ tone: "warning", text: `Uploaded "${result.document.title}", but processing did not complete: ${result?.processing_error || result?.document?.error_message || "unknown error"}. Use Process to retry.` });
      setForm({ file: null, title: "", category: "fee_circular", academic_year: "2026-2027", department: "", auto_process: true });
      e.target.reset();
      await load();
    } catch (err) { setError(errorMessage(err)); }
    finally { setBusy(""); }
  };
  const processDoc = async (doc) => {
    setBusy(`process-${doc.id}`); setError(""); setNotice(null);
    try {
      const result = unwrap(await api.post(`/api/documents/${doc.id}/process`));
      setNotice({ tone: "success", text: `Processed "${doc.title}" into ${result.document.chunk_count} indexed chunk(s).` });
      await load();
    } catch (err) { setError(errorMessage(err)); await load(); }
    finally { setBusy(""); }
  };
  const deleteDoc = async (doc) => {
    if (!window.confirm(`Delete "${doc.title}"? Its chunks and FAISS vectors are removed, so it can no longer be cited.`)) return;
    setBusy(`delete-${doc.id}`); setError(""); setNotice(null);
    try { await api.delete(`/api/documents/${doc.id}`); setNotice({ tone: "success", text: "Document, chunks and vectors deleted." }); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(""); }
  };
  const rebuild = async () => {
    if (!window.confirm("Rebuild the FAISS vector index from all processed chunks in PostgreSQL?")) return;
    setBusy("rebuild"); setError(""); setNotice(null);
    try { const result = unwrap(await api.post("/api/documents/rebuild-index")); setNotice({ tone: "success", text: `Vector index rebuilt from ${result.indexed_chunks} indexed chunk(s).` }); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(""); }
  };
  const toggleDetail = async (doc) => {
    if (expanded === doc.id) { setExpanded(null); setDetail(null); return; }
    setExpanded(doc.id); setDetail(null);
    try { setDetail(unwrap(await api.get(`/api/documents/${doc.id}`))?.document); }
    catch (err) { setError(errorMessage(err)); }
  };

  if (loading) return <LoadingState label="Loading documents and pipeline status..." />;
  const docs = data?.documents || [];
  const pipeline = data?.pipeline || {};
  const emb = pipeline.embedding || {};
  const vs = pipeline.vector_store || {};
  const llm = pipeline.llm || {};

  return (
    <div>
      <PageHeader
        title="Fee documents & RAG pipeline"
        subtitle="Upload PDFs, extract text with PyMuPDF, chunk, embed with the configured model and index in FAISS."
        actions={<><button type="button" className="btn btn-outline-primary btn-sm" onClick={load}><FiRefreshCw className="me-1" /> Refresh</button><button type="button" className="btn btn-outline-secondary btn-sm" onClick={rebuild} disabled={busy === "rebuild"}>{busy === "rebuild" ? <span className="spinner-border spinner-border-sm me-1" /> : <FiDatabase className="me-1" />} Rebuild index</button></>}
      />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}
      {notice && <InlineAlert tone={notice.tone || "success"} dismissible onClose={() => setNotice(null)}>{notice.text}</InlineAlert>}

      <div className="row g-3 mb-4">
        <div className="col-md-6 col-xl-3">
          <div className="fqa-panel h-100">
            <div className="small text-muted text-uppercase fw-semibold mb-2"><FiCpu className="me-1" /> Embedding model</div>
            <div className="fw-semibold">{emb.model_name || "Not loaded yet"}</div>
            <div className="small text-muted mt-1">Dimension: {emb.dimension ?? "—"} · Device: {emb.device || "—"}</div>
            <div className="small text-muted">Loaded: {emb.loaded ? "Yes" : "Lazy (loads on first embedding)"} · Load time: {emb.model_load_seconds ?? "—"} s</div>
            {emb.using_fallback && <div className="small text-warning mt-1">Using fallback model</div>}
          </div>
        </div>
        <div className="col-md-6 col-xl-3">
          <div className="fqa-panel h-100">
            <div className="small text-muted text-uppercase fw-semibold mb-2"><FiDatabase className="me-1" /> FAISS vector store</div>
            <div className="fw-semibold">{vs.active_count ?? 0} active vector(s)</div>
            <div className="small text-muted mt-1">Index exists: {vs.index_exists ? "Yes" : "No"} · Size: {vs.index_size_bytes ? `${(vs.index_size_bytes / 1024).toFixed(1)} KB` : "—"}</div>
            <div className="small text-muted">Metadata: {vs.meta?.embedding_model || (vs.meta ? "present" : "none")}</div>
          </div>
        </div>
        <div className="col-md-6 col-xl-3">
          <div className="fqa-panel h-100">
            <div className="small text-muted text-uppercase fw-semibold mb-2"><FiLayers className="me-1" /> Documents</div>
            <div className="fw-semibold">{docs.length} document(s)</div>
            <div className="small text-muted mt-1">Processed: {pipeline.documents?.by_status?.processed ?? 0} · Pending: {pipeline.documents?.by_status?.pending ?? 0} · Failed: {pipeline.documents?.by_status?.failed ?? 0}</div>
            <div className="small text-muted">Chunks in DB: {pipeline.documents?.total_chunks ?? 0}</div>
          </div>
        </div>
        <div className="col-md-6 col-xl-3">
          <div className="fqa-panel h-100">
            <div className="small text-muted text-uppercase fw-semibold mb-2"><FiAlertTriangle className="me-1" /> Generator</div>
            <div className="fw-semibold">{llm.configured ? `Gemini (${llm.model})` : "Extractive fallback"}</div>
            <p className="small text-muted mt-1 mb-0">{llm.note}</p>
          </div>
        </div>
      </div>

      <div className="fqa-panel mb-4">
        <h2 className="h6 fw-bold mb-1">Upload fee PDF</h2>
        <p className="small text-muted">Only text-based PDFs with a valid %PDF- header are accepted (size limit from MAX_UPLOAD_MB). Duplicate files are rejected by SHA-256 hash. Filenames are stored under random UUIDs.</p>
        <form className="row g-3" onSubmit={upload}>
          <div className="col-md-4"><label className="form-label">PDF file</label><input type="file" accept="application/pdf,.pdf" className="form-control" onChange={(e) => setForm({ ...form, file: e.target.files?.[0] || null })} /></div>
          <div className="col-md-4"><label className="form-label">Title <span className="text-muted small">(optional for samples; recommended)</span></label><input className="form-control" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. Hostel Fee Circular 2026-2027" /></div>
          <div className="col-md-4"><label className="form-label">Category</label><select className="form-select" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{DOCUMENT_CATEGORIES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
          <div className="col-md-3"><label className="form-label">Academic year <span className="text-muted small">(optional)</span></label><input className="form-control" value={form.academic_year} onChange={(e) => setForm({ ...form, academic_year: e.target.value })} /></div>
          <div className="col-md-3"><label className="form-label">Department <span className="text-muted small">(optional)</span></label><input className="form-control" value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} placeholder="Blank = all departments" /></div>
          <div className="col-md-3 d-flex align-items-end"><div className="form-check mb-2"><input id="auto-process" type="checkbox" className="form-check-input" checked={form.auto_process} onChange={(e) => setForm({ ...form, auto_process: e.target.checked })} /><label htmlFor="auto-process" className="form-check-label">Process and index immediately</label></div></div>
          <div className="col-md-3 d-flex align-items-end"><button type="submit" className="btn btn-primary w-100" disabled={busy === "upload" || !form.file}>{busy === "upload" ? <><span className="spinner-border spinner-border-sm me-2" />Processing... (first run loads embedding model)</> : <><FiUploadCloud className="me-2" />Upload PDF</>}</button></div>
        </form>
      </div>

      <div className="fqa-panel">
        <h2 className="h6 fw-bold mb-3">Ingested documents ({docs.length})</h2>
        {!docs.length ? <EmptyState title="No fee documents uploaded" message="Upload a PDF or run `python run.py ingest-samples` to index the fictional sample documents." icon={<FiUploadCloud size={24} />} /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Title</th><th>Category</th><th>Academic year</th><th>Status</th><th className="text-end">Pages / chunks</th><th>Uploaded</th><th className="text-end">Actions</th></tr></thead>
              <tbody>
                {docs.map((doc) => (
                  <Fragment key={doc.id}>
                    <tr>
                      <td><div className="fw-semibold">{doc.title}</div><small className="text-muted">{doc.filename} · SHA-256 {doc.file_hash_short}… · {doc.file_size_mb} MB</small>{doc.error_message && <div className="small text-danger">{doc.error_message}</div>}</td>
                      <td>{doc.category_label || titleCase(doc.category)}</td>
                      <td>{doc.academic_year || "—"}</td>
                      <td><StatusBadge status={doc.status} /></td>
                      <td className="text-end">{doc.page_count ?? "—"} / {doc.chunk_count ?? 0}</td>
                      <td className="small">{fmtDateTime(doc.uploaded_at)}</td>
                      <td className="text-end">
                        <div className="d-flex flex-wrap gap-1 justify-content-end">
                          <button type="button" className="btn btn-sm btn-outline-secondary" onClick={() => toggleDetail(doc)}>{expanded === doc.id ? "Hide" : "Chunks"}</button>
                          {doc.status !== "processed" && <button type="button" className="btn btn-sm btn-outline-primary" disabled={busy === `process-${doc.id}`} onClick={() => processDoc(doc)}>{busy === `process-${doc.id}` ? <span className="spinner-border spinner-border-sm" /> : "Process"}</button>}
                          <button type="button" className="btn btn-sm btn-outline-danger" disabled={busy === `delete-${doc.id}`} onClick={() => deleteDoc(doc)} title="Delete document"><FiTrash2 /></button>
                        </div>
                      </td>
                    </tr>
                    {expanded === doc.id && (
                      <tr>
                        <td colSpan={7} className="bg-light">
                          {!detail ? <LoadingState label="Loading chunks..." /> : (
                            <div className="d-flex flex-column gap-2 py-2">
                              {detail.chunks?.map((c) => (
                                <div key={c.id} className="fqa-chunk">
                                  <div className="small text-muted mb-1">Chunk #{c.chunk_index + 1} · page {c.page_number} · {c.char_count} chars · ~{c.token_count} tokens</div>
                                  <div className="small" style={{ whiteSpace: "pre-wrap" }}>{c.content}</div>
                                </div>
                              ))}
                            </div>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
