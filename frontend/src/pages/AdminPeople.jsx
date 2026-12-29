import { useCallback, useEffect, useState } from "react";
import {
  FiBell, FiCheck, FiCopy, FiPlus, FiRefreshCw, FiTrash2, FiUserPlus, FiUsers, FiX,
} from "react-icons/fi";
import { EmptyState, InlineAlert, LoadingState, PageHeader, StatusBadge, fmtDate, fmtDateTime, inr, titleCase } from "../components/ui";
import api, { errorMessage, unwrap } from "../services/api";

function CredentialNotice({ notice, onClose }) {
  if (!notice) return null;
  return (
    <div className={`alert alert-${notice.tone || "success"} alert-dismissible`} role="alert">
      <div className="fw-semibold mb-1">{notice.title}</div>
      {notice.body && <div className="small mb-2">{notice.body}</div>}
      {notice.credentials && (
        <div className="fqa-credential-box">
          {notice.credentials.map((c) => (
            <div key={c.label}><span className="text-muted">{c.label}:</span> <code>{c.value}</code></div>
          ))}
          <div className="small mt-1">This secret is shown only once. Share it securely; it cannot be retrieved again.</div>
        </div>
      )}
      <button type="button" className="btn-close" aria-label="Close" onClick={onClose} />
    </div>
  );
}

async function copyToClipboard(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
}

// ---------------------------------------------------------------------------
// Students
// ---------------------------------------------------------------------------
const EMPTY_STUDENT = {
  full_name: "", email: "", roll_number: "", department: "CSE", academic_year: "2026-2027",
  year_of_study: "1", semester: "1", phone: "", password: "",
};

export function AdminStudents() {
  const [rows, setRows] = useState([]);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_STUDENT);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const res = await api.get(`/api/admin/students${search ? `?search=${encodeURIComponent(search)}` : ""}`);
      setRows(unwrap(res)?.students || []);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [search]);
  useEffect(() => { load(); }, [load]);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const create = async (e) => {
    e.preventDefault(); setSaving(true); setNotice(null); setError("");
    try {
      const payload = { ...form, year_of_study: Number(form.year_of_study), semester: Number(form.semester) };
      if (!payload.phone) delete payload.phone;
      if (!payload.password) delete payload.password;
      const res = await api.post("/api/admin/students", payload);
      const data = unwrap(res);
      setNotice({
        tone: "success", title: "Student account created.",
        body: data.credentials_note || "The student can log in with the email and password.",
        credentials: data.generated_password ? [{ label: "Email", value: form.email }, { label: "Temporary password", value: data.generated_password }] : null,
      });
      setForm(EMPTY_STUDENT); setShowForm(false); await load();
    } catch (err) { setError(errorMessage(err)); }
    finally { setSaving(false); }
  };

  const toggleActive = async (s) => {
    setBusyId(s.id); setError(""); setNotice(null);
    try { await api.put(`/api/admin/students/${s.id}`, { is_active: !s.is_active }); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };

  const resetPassword = async (s) => {
    if (!window.confirm(`Reset password for ${s.full_name} (${s.roll_number})? Existing sessions will be revoked.`)) return;
    setBusyId(s.id); setError(""); setNotice(null);
    try {
      const data = unwrap(await api.post(`/api/admin/students/${s.id}/reset-password`));
      setNotice({ tone: "success", title: "Password reset successfully.", body: data.credentials_note, credentials: [{ label: "Email", value: data.email }, { label: "New password", value: data.generated_password }] });
    } catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };

  const remove = async (s) => {
    if (!window.confirm(`Delete ${s.full_name} (${s.roll_number})? Students with payment records cannot be deleted — deactivate them instead.`)) return;
    setBusyId(s.id); setError(""); setNotice(null);
    try { await api.delete(`/api/admin/students/${s.id}`); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };

  return (
    <div>
      <PageHeader
        title="Students"
        subtitle="Create accounts, deactivate access, reset passwords or remove students without payment history."
        actions={<button type="button" className="btn btn-primary" onClick={() => setShowForm((v) => !v)}>{showForm ? <FiX className="me-2" /> : <FiPlus className="me-2" />}{showForm ? "Close form" : "Add student"}</button>}
      />
      <CredentialNotice notice={notice} onClose={() => setNotice(null)} />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}

      {showForm && (
        <div className="fqa-panel mb-4">
          <h2 className="h6 fw-bold mb-3">Create student account directly</h2>
          <p className="small text-muted">If no password is entered, a strong temporary password is generated and shown once after creation. A roster entry is created automatically when missing.</p>
          <form className="row g-3" onSubmit={create}>
            <div className="col-md-4"><label className="form-label">Full name</label><input className="form-control" required value={form.full_name} onChange={set("full_name")} /></div>
            <div className="col-md-4"><label className="form-label">Email</label><input type="email" className="form-control" required value={form.email} onChange={set("email")} /></div>
            <div className="col-md-4"><label className="form-label">Roll number</label><input className="form-control" required value={form.roll_number} onChange={set("roll_number")} /></div>
            <div className="col-md-3"><label className="form-label">Department</label><input className="form-control" required value={form.department} onChange={set("department")} /></div>
            <div className="col-md-3"><label className="form-label">Academic year</label><input className="form-control" required value={form.academic_year} onChange={set("academic_year")} /></div>
            <div className="col-md-2"><label className="form-label">Year of study</label><input type="number" min="1" max="5" className="form-control" required value={form.year_of_study} onChange={set("year_of_study")} /></div>
            <div className="col-md-2"><label className="form-label">Semester</label><input type="number" min="1" max="10" className="form-control" required value={form.semester} onChange={set("semester")} /></div>
            <div className="col-md-2"><label className="form-label">Phone</label><input className="form-control" value={form.phone} onChange={set("phone")} /></div>
            <div className="col-md-4"><label className="form-label">Password <span className="text-muted small">(optional)</span></label><input type="password" className="form-control" autoComplete="new-password" value={form.password} onChange={set("password")} placeholder="Leave blank to auto-generate" /></div>
            <div className="col-12"><button type="submit" className="btn btn-primary" disabled={saving}>{saving && <span className="spinner-border spinner-border-sm me-2" />}Create student</button></div>
          </form>
        </div>
      )}

      <div className="fqa-panel">
        <form className="d-flex gap-2 mb-3" onSubmit={(e) => { e.preventDefault(); setSearch(searchInput); }}>
          <input className="form-control" placeholder="Search by name, roll number, email or department" value={searchInput} onChange={(e) => setSearchInput(e.target.value)} />
          <button type="submit" className="btn btn-outline-primary">Search</button>
          {search && <button type="button" className="btn btn-outline-secondary" onClick={() => { setSearchInput(""); setSearch(""); }}>Clear</button>}
          <button type="button" className="btn btn-outline-secondary" onClick={load} title="Refresh" aria-label="Refresh"><FiRefreshCw /></button>
        </form>
        {loading ? <LoadingState /> : !rows.length ? <EmptyState title="No students found" message={search ? "No students match this search." : "Create a student or seed demo data to get started."} /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Student</th><th>Roll no.</th><th>Academic details</th><th className="text-end">Outstanding</th><th>Status</th><th className="text-end">Actions</th></tr></thead>
              <tbody>
                {rows.map((s) => (
                  <tr key={s.id}>
                    <td><div className="fw-semibold">{s.full_name}</div><small className="text-muted">{s.email}</small>{s.phone && <div className="small text-muted">{s.phone}</div>}</td>
                    <td><span className="fw-semibold">{s.roll_number}</span><div className="small text-muted">{s.department}</div></td>
                    <td className="small">AY {s.academic_year}<br />Year {s.year_of_study} · Sem {s.semester}</td>
                    <td className="text-end">{s.fee_summary ? <><div className="fw-semibold">{inr(s.fee_summary.outstanding)}</div><StatusBadge status={s.fee_summary.status} /></> : "—"}</td>
                    <td><StatusBadge status={s.is_active ? "active" : "inactive"} label={s.is_active ? "Active" : "Deactivated"} /></td>
                    <td className="text-end">
                      <div className="d-flex flex-wrap gap-1 justify-content-end">
                        <button type="button" className="btn btn-sm btn-outline-secondary" disabled={busyId === s.id} onClick={() => toggleActive(s)}>{s.is_active ? "Deactivate" : "Activate"}</button>
                        <button type="button" className="btn btn-sm btn-outline-primary" disabled={busyId === s.id} onClick={() => resetPassword(s)}>Reset password</button>
                        <button type="button" className="btn btn-sm btn-outline-danger" disabled={busyId === s.id} onClick={() => remove(s)} title="Delete"><FiTrash2 /></button>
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
  );
}

// ---------------------------------------------------------------------------
// Student roster
// ---------------------------------------------------------------------------
const EMPTY_ROSTER = { roll_number: "", full_name: "", email: "", department: "CSE", academic_year: "2026-2027", year_of_study: "1", semester: "1" };

export function AdminRoster() {
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState(EMPTY_ROSTER);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const res = await api.get(`/api/admin/roster${search ? `?search=${encodeURIComponent(search)}` : ""}`);
      setRows(unwrap(res)?.roster || []);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [search]);
  useEffect(() => { load(); }, [load]);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const create = async (e) => {
    e.preventDefault(); setSaving(true); setError("");
    try {
      await api.post("/api/admin/roster", { ...form, year_of_study: Number(form.year_of_study), semester: Number(form.semester) });
      setForm(EMPTY_ROSTER); await load();
    } catch (err) { setError(errorMessage(err)); }
    finally { setSaving(false); }
  };
  const remove = async (r) => {
    if (!window.confirm(`Delete roster entry for ${r.roll_number}?`)) return;
    setBusyId(r.id); setError("");
    try { await api.delete(`/api/admin/roster/${r.id}`); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };

  return (
    <div>
      <PageHeader title="Student roster" subtitle="Pre-authorized academic details. Students can self-register only when every detail matches a roster entry." />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}
      <div className="fqa-panel mb-4">
        <h2 className="h6 fw-bold mb-3"><FiUserPlus className="me-2" />Add roster entry</h2>
        <form className="row g-3" onSubmit={create}>
          <div className="col-md-3"><label className="form-label">Roll number</label><input className="form-control" required value={form.roll_number} onChange={set("roll_number")} /></div>
          <div className="col-md-3"><label className="form-label">Full name</label><input className="form-control" required value={form.full_name} onChange={set("full_name")} /></div>
          <div className="col-md-3"><label className="form-label">Email</label><input type="email" className="form-control" required value={form.email} onChange={set("email")} /></div>
          <div className="col-md-3"><label className="form-label">Department</label><input className="form-control" required value={form.department} onChange={set("department")} /></div>
          <div className="col-md-3"><label className="form-label">Academic year</label><input className="form-control" required value={form.academic_year} onChange={set("academic_year")} /></div>
          <div className="col-md-2"><label className="form-label">Year of study</label><input type="number" min="1" max="5" className="form-control" required value={form.year_of_study} onChange={set("year_of_study")} /></div>
          <div className="col-md-2"><label className="form-label">Semester</label><input type="number" min="1" max="10" className="form-control" required value={form.semester} onChange={set("semester")} /></div>
          <div className="col-md-2 d-flex align-items-end"><button type="submit" className="btn btn-primary w-100" disabled={saving}>{saving && <span className="spinner-border spinner-border-sm me-2" />}Add</button></div>
        </form>
      </div>
      <div className="fqa-panel">
        <form className="d-flex gap-2 mb-3" onSubmit={(e) => { e.preventDefault(); load(); }}>
          <input className="form-control" placeholder="Search roster by roll number, name, email or department" value={search} onChange={(e) => setSearch(e.target.value)} />
          <button type="button" className="btn btn-outline-secondary" onClick={load}><FiRefreshCw /></button>
        </form>
        {loading ? <LoadingState /> : !rows.length ? <EmptyState title="Roster is empty" /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Roll no.</th><th>Name</th><th>Email</th><th>Department</th><th>Academic details</th><th>Registration</th><th /></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="fw-semibold">{r.roll_number}</td><td>{r.full_name}</td><td className="small">{r.email}</td><td>{r.department}</td>
                    <td className="small">AY {r.academic_year}<br />Year {r.year_of_study} · Sem {r.semester}</td>
                    <td><StatusBadge status={r.is_registered ? "processed" : "pending"} label={r.is_registered ? "Registered" : "Awaiting registration"} /></td>
                    <td className="text-end"><button type="button" className="btn btn-sm btn-outline-danger" disabled={busyId === r.id} onClick={() => remove(r)} title="Delete roster entry"><FiTrash2 /></button></td>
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

// ---------------------------------------------------------------------------
// Parents
// ---------------------------------------------------------------------------
const EMPTY_PARENT = { full_name: "", phone: "", relationship: "Parent", login_id: "", password: "", student_ids: [] };

export function AdminParents() {
  const [rows, setRows] = useState([]);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_PARENT);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const [pRes, sRes] = await Promise.all([api.get("/api/admin/parents"), api.get("/api/admin/students")]);
      setRows(unwrap(pRes)?.parents || []);
      setStudents(unwrap(sRes)?.students || []);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const toggleChild = (id) => setForm((prev) => ({ ...prev, student_ids: prev.student_ids.includes(id) ? prev.student_ids.filter((x) => x !== id) : [...prev.student_ids, id] }));

  const create = async (e) => {
    e.preventDefault(); setNotice(null); setError("");
    if (!form.student_ids.length) { setError("Select at least one child to link to this parent account."); return; }
    setSaving(true);
    try {
      const payload = { ...form };
      if (!payload.phone) delete payload.phone;
      if (!payload.login_id) delete payload.login_id;
      if (!payload.password) delete payload.password;
      const data = unwrap(await api.post("/api/admin/parents", payload));
      setNotice({
        tone: "success", title: "Parent account created.",
        body: data.credentials_note || "Share the login ID and password securely.",
        credentials: [
          { label: "Login ID", value: data.login_id || data.parent?.login_id },
          ...(data.generated_password ? [{ label: "Temporary password", value: data.generated_password }] : []),
        ],
      });
      setForm(EMPTY_PARENT); setShowForm(false); await load();
    } catch (err) { setError(errorMessage(err)); }
    finally { setSaving(false); }
  };

  const resetPassword = async (p) => {
    if (!window.confirm(`Reset password for ${p.full_name} (${p.login_id || p.email})?`)) return;
    setBusyId(p.id); setError(""); setNotice(null);
    try {
      const data = unwrap(await api.post(`/api/admin/parents/${p.id}/reset-password`));
      setNotice({ tone: "success", title: "Parent password reset.", body: data.credentials_note, credentials: [{ label: "Login ID", value: data.login_id || data.email }, { label: "New password", value: data.generated_password }] });
    } catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };
  const toggleActive = async (p) => {
    setBusyId(p.id); setError("");
    try { await api.put(`/api/admin/parents/${p.id}`, { is_active: !p.is_active }); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };
  const remove = async (p) => {
    if (!window.confirm(`Delete parent account ${p.full_name}? Linked mappings will also be removed.`)) return;
    setBusyId(p.id); setError(""); setNotice(null);
    try { await api.delete(`/api/admin/parents/${p.id}`); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };

  return (
    <div>
      <PageHeader title="Parents" subtitle="Create parent accounts directly (parent@<ROLL> login ID) or invite a parent from the Parent Invitations page." actions={<button type="button" className="btn btn-primary" onClick={() => setShowForm((v) => !v)}>{showForm ? <FiX className="me-2" /> : <FiPlus className="me-2" />}{showForm ? "Close form" : "Add parent"}</button>} />
      <CredentialNotice notice={notice} onClose={() => setNotice(null)} />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}
      {showForm && (
        <div className="fqa-panel mb-4">
          <h2 className="h6 fw-bold mb-3">Create parent account directly</h2>
          <p className="small text-muted">The login ID is parent@&lt;ROLL&gt; derived from the first linked child (sorted by roll number) unless you choose one of the linked children's roll numbers. Leave the password blank to auto-generate one shown once.</p>
          <form className="row g-3" onSubmit={create}>
            <div className="col-md-4"><label className="form-label">Full name</label><input className="form-control" required value={form.full_name} onChange={set("full_name")} /></div>
            <div className="col-md-4"><label className="form-label">Phone <span className="text-muted small">(optional)</span></label><input className="form-control" value={form.phone} onChange={set("phone")} /></div>
            <div className="col-md-4"><label className="form-label">Relationship</label><input className="form-control" value={form.relationship} onChange={set("relationship")} placeholder="Mother / Father / Guardian" /></div>
            <div className="col-md-4"><label className="form-label">Login ID <span className="text-muted small">(optional)</span></label><input className="form-control" value={form.login_id} onChange={set("login_id")} placeholder="parent@2300030001" /></div>
            <div className="col-md-4"><label className="form-label">Password <span className="text-muted small">(optional)</span></label><input type="password" className="form-control" autoComplete="new-password" value={form.password} onChange={set("password")} placeholder="Leave blank to auto-generate" /></div>
            <div className="col-12">
              <label className="form-label d-block">Linked children <span className="text-muted small">(select one or more — shared parent login supports multiple children)</span></label>
              <div className="fqa-check-grid">
                {students.map((s) => (
                  <label key={s.id} className={`fqa-check-item ${form.student_ids.includes(s.id) ? "checked" : ""}`}>
                    <input type="checkbox" className="form-check-input me-2" checked={form.student_ids.includes(s.id)} onChange={() => toggleChild(s.id)} />
                    <span><strong>{s.full_name}</strong> · {s.roll_number} · {s.department}</span>
                  </label>
                ))}
                {!students.length && <span className="text-muted small">No students exist yet. Create a student first.</span>}
              </div>
            </div>
            <div className="col-12"><button type="submit" className="btn btn-primary" disabled={saving || !students.length}>{saving && <span className="spinner-border spinner-border-sm me-2" />}Create parent</button></div>
          </form>
        </div>
      )}
      <div className="fqa-panel">
        {loading ? <LoadingState /> : !rows.length ? <EmptyState title="No parent accounts" icon={<FiUsers size={24} />} /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Parent</th><th>Login / email</th><th>Linked children</th><th>Status</th><th className="text-end">Actions</th></tr></thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id}>
                    <td><div className="fw-semibold">{p.full_name}</div><small className="text-muted">{p.phone || "No phone"}</small></td>
                    <td className="small"><div className="fw-semibold">{p.email}</div></td>
                    <td>
                      <div className="d-flex flex-wrap gap-1">
                        {(p.linked_students || []).map((s) => <span className="badge text-bg-light border" key={s.mapping_id || s.student_id}>{s.full_name} · {s.roll_number}</span>)}
                        {!(p.linked_students || []).length && <span className="text-muted small">None</span>}
                      </div>
                    </td>
                    <td><StatusBadge status={p.is_active ? "active" : "inactive"} label={p.is_active ? "Active" : "Deactivated"} /></td>
                    <td className="text-end">
                      <div className="d-flex flex-wrap gap-1 justify-content-end">
                        <button type="button" className="btn btn-sm btn-outline-secondary" disabled={busyId === p.id} onClick={() => toggleActive(p)}>{p.is_active ? "Deactivate" : "Activate"}</button>
                        <button type="button" className="btn btn-sm btn-outline-primary" disabled={busyId === p.id} onClick={() => resetPassword(p)}>Reset password</button>
                        <button type="button" className="btn btn-sm btn-outline-danger" disabled={busyId === p.id} onClick={() => remove(p)} title="Delete"><FiTrash2 /></button>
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
  );
}

// ---------------------------------------------------------------------------
// Parent-student mappings
// ---------------------------------------------------------------------------
export function AdminMappings() {
  const [rows, setRows] = useState([]);
  const [parents, setParents] = useState([]);
  const [students, setStudents] = useState([]);
  const [form, setForm] = useState({ parent_id: "", student_id: "", relationship: "Parent" });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const [mRes, pRes, sRes] = await Promise.all([
        api.get("/api/admin/parent-student-mapping"), api.get("/api/admin/parents"), api.get("/api/admin/students"),
      ]);
      setRows(unwrap(mRes)?.mappings || []); setParents(unwrap(pRes)?.parents || []); setStudents(unwrap(sRes)?.students || []);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const create = async (e) => {
    e.preventDefault(); setSaving(true); setError(""); setMessage("");
    try {
      await api.post("/api/admin/parent-student-mapping", { ...form, parent_id: Number(form.parent_id), student_id: Number(form.student_id) });
      setMessage("Parent-child mapping created."); setForm({ parent_id: "", student_id: "", relationship: "Parent" }); await load();
    } catch (err) { setError(errorMessage(err)); }
    finally { setSaving(false); }
  };
  const toggleVerified = async (m) => {
    setBusyId(m.id); setError("");
    try { await api.put(`/api/admin/parent-student-mapping/${m.id}`, { is_verified: !m.is_verified }); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };
  const remove = async (m) => {
    if (!window.confirm(`Remove mapping between ${m.parent_name} and ${m.student_name} (${m.student_roll_number})? The parent will immediately lose access to this student.`)) return;
    setBusyId(m.id); setError("");
    try { await api.delete(`/api/admin/parent-student-mapping/${m.id}`); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };

  return (
    <div>
      <PageHeader title="Parent-child mapping" subtitle="Link parent accounts to students. Only verified mappings grant a parent access to a student's fee records." />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}
      {message && <InlineAlert tone="success" dismissible onClose={() => setMessage("")}>{message}</InlineAlert>}
      <div className="fqa-panel mb-4">
        <h2 className="h6 fw-bold mb-3">Add mapping</h2>
        <form className="row g-3 align-items-end" onSubmit={create}>
          <div className="col-md-4">
            <label className="form-label">Parent</label>
            <select className="form-select" required value={form.parent_id} onChange={(e) => setForm({ ...form, parent_id: e.target.value })}>
              <option value="">Select parent…</option>
              {parents.map((p) => <option key={p.id} value={p.id}>{p.full_name} ({p.email})</option>)}
            </select>
          </div>
          <div className="col-md-4">
            <label className="form-label">Student</label>
            <select className="form-select" required value={form.student_id} onChange={(e) => setForm({ ...form, student_id: e.target.value })}>
              <option value="">Select student…</option>
              {students.map((s) => <option key={s.id} value={s.id}>{s.full_name} · {s.roll_number} · {s.department}</option>)}
            </select>
          </div>
          <div className="col-md-2">
            <label className="form-label">Relationship</label>
            <input className="form-control" value={form.relationship} onChange={(e) => setForm({ ...form, relationship: e.target.value })} />
          </div>
          <div className="col-md-2"><button type="submit" className="btn btn-primary w-100" disabled={saving || !parents.length || !students.length}>{saving && <span className="spinner-border spinner-border-sm me-2" />}Add mapping</button></div>
        </form>
      </div>
      <div className="fqa-panel">
        {loading ? <LoadingState /> : !rows.length ? <EmptyState title="No mappings" message="Link a parent to a student to grant access." /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Parent</th><th>Student</th><th>Relationship</th><th>Verified</th><th>Created</th><th className="text-end">Actions</th></tr></thead>
              <tbody>
                {rows.map((m) => (
                  <tr key={m.id}>
                    <td><div className="fw-semibold">{m.parent_name}</div><small className="text-muted">{m.parent_email}</small></td>
                    <td><div className="fw-semibold">{m.student_name}</div><small className="text-muted">{m.student_roll_number} · {m.student_department}</small></td>
                    <td>{m.relationship}</td>
                    <td><StatusBadge status={m.is_verified ? "processed" : "pending"} label={m.is_verified ? "Verified" : "Unverified"} /></td>
                    <td className="small">{fmtDate(m.created_at)}</td>
                    <td className="text-end">
                      <div className="d-flex gap-1 justify-content-end">
                        <button type="button" className="btn btn-sm btn-outline-primary" disabled={busyId === m.id} onClick={() => toggleVerified(m)}>{m.is_verified ? "Unverify" : "Verify"}</button>
                        <button type="button" className="btn btn-sm btn-outline-danger" disabled={busyId === m.id} onClick={() => remove(m)} title="Remove mapping"><FiTrash2 /></button>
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
  );
}

// ---------------------------------------------------------------------------
// Parent invitations
// ---------------------------------------------------------------------------
export function AdminInvitations() {
  const [rows, setRows] = useState([]);
  const [students, setStudents] = useState([]);
  const [form, setForm] = useState({ student_id: "", email: "", expires_hours: "72" });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");
  const [created, setCreated] = useState(null);
  const [copied, setCopied] = useState("");

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const [iRes, sRes] = await Promise.all([api.get("/api/admin/parent-invitations"), api.get("/api/admin/students")]);
      setRows(unwrap(iRes)?.invitations || []); setStudents(unwrap(sRes)?.students || []);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const create = async (e) => {
    e.preventDefault(); setSaving(true); setError(""); setCreated(null);
    try {
      const data = unwrap(await api.post("/api/admin/parent-invitations", { student_id: Number(form.student_id), email: form.email, expires_hours: Number(form.expires_hours) }));
      setCreated(data); setForm({ student_id: "", email: "", expires_hours: "72" }); await load();
    } catch (err) { setError(errorMessage(err)); }
    finally { setSaving(false); }
  };
  const remove = async (inv) => {
    if (!window.confirm(`Delete invitation for ${inv.email}? The code will stop working immediately.`)) return;
    setBusyId(inv.id); setError("");
    try { await api.delete(`/api/admin/parent-invitations/${inv.id}`); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusyId(null); }
  };
  const copy = async (text, key) => {
    const ok = await copyToClipboard(text);
    setCopied(ok ? key : "");
    if (ok) window.setTimeout(() => setCopied(""), 1600);
  };

  return (
    <div>
      <PageHeader title="Parent invitations" subtitle="Invite a parent to create their own password. Invitation codes are stored as hashes, expire automatically and work once." />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}
      {created && (
        <div className="alert alert-success alert-dismissible" role="alert">
          <div className="fw-semibold mb-1">Invitation created — share these details securely before the code expires.</div>
          <div className="small mb-2">Parent registration page: <code>{created.register_path || "/parent/register"}</code></div>
          <div className="fqa-credential-box">
            <div><span className="text-muted">Student:</span> <strong>{created.student_name} ({created.student_roll_number})</strong></div>
            <div><span className="text-muted">Parent login ID:</span> <code>{created.login_id}</code> <button type="button" className="btn btn-sm btn-link p-0 ms-1" onClick={() => copy(created.login_id, "login")}>{copied === "login" ? <FiCheck /> : <FiCopy />}</button></div>
            <div><span className="text-muted">Invited email:</span> <code>{created.email}</code></div>
            <div><span className="text-muted">One-time invitation code:</span> <code className="fw-bold">{created.invitation_code}</code> <button type="button" className="btn btn-sm btn-link p-0 ms-1" onClick={() => copy(created.invitation_code, "code")}>{copied === "code" ? <FiCheck /> : <FiCopy />}</button></div>
            <div><span className="text-muted">Expires:</span> {fmtDateTime(created.expires_at)}</div>
            <div className="small mt-1">{created.code_note}</div>
          </div>
          <button type="button" className="btn-close" aria-label="Close" onClick={() => setCreated(null)} />
        </div>
      )}
      <div className="fqa-panel mb-4">
        <h2 className="h6 fw-bold mb-3">Create invitation</h2>
        <form className="row g-3 align-items-end" onSubmit={create}>
          <div className="col-md-5">
            <label className="form-label">Student</label>
            <select className="form-select" required value={form.student_id} onChange={(e) => setForm({ ...form, student_id: e.target.value })}>
              <option value="">Select student…</option>
              {students.map((s) => <option key={s.id} value={s.id}>{s.full_name} · {s.roll_number} · {s.department}</option>)}
            </select>
            <div className="form-text">Parent login ID will be parent@&lt;student roll number&gt;. Creation fails if a parent already uses that login ID.</div>
          </div>
          <div className="col-md-4"><label className="form-label">Parent email</label><input type="email" className="form-control" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
          <div className="col-md-2"><label className="form-label">Expires (hours)</label><input type="number" min="1" max="720" className="form-control" required value={form.expires_hours} onChange={(e) => setForm({ ...form, expires_hours: e.target.value })} /></div>
          <div className="col-md-1"><button type="submit" className="btn btn-primary w-100" disabled={saving || !students.length} title="Create invitation"><FiPlus /></button></div>
        </form>
      </div>
      <div className="fqa-panel">
        {loading ? <LoadingState /> : !rows.length ? <EmptyState title="No invitations yet" icon={<FiUserPlus size={24} />} /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Student</th><th>Invited email</th><th>Status</th><th>Expires</th><th>Created</th><th className="text-end">Action</th></tr></thead>
              <tbody>
                {rows.map((inv) => {
                  const status = inv.used_at ? "used" : inv.is_expired ? "expired" : "active";
                  return (
                    <tr key={inv.id}>
                      <td><div className="fw-semibold">{inv.student_name}</div><small className="text-muted">{inv.student_roll_number}</small></td>
                      <td className="small">{inv.email}</td>
                      <td><StatusBadge status={status === "active" ? "active" : status === "used" ? "processed" : "failed"} label={titleCase(status)} /></td>
                      <td className="small">{fmtDateTime(inv.expires_at)}</td>
                      <td className="small">{fmtDateTime(inv.created_at)}</td>
                      <td className="text-end"><button type="button" className="btn btn-sm btn-outline-danger" disabled={busyId === inv.id} onClick={() => remove(inv)} title="Delete invitation"><FiTrash2 /></button></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// All users
// ---------------------------------------------------------------------------
export function AdminUsers() {
  const [rows, setRows] = useState([]);
  const [role, setRole] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const params = new URLSearchParams();
      if (role) params.set("role", role);
      if (search) params.set("search", search);
      const res = await api.get(`/api/admin/users${params.toString() ? `?${params.toString()}` : ""}`);
      setRows(unwrap(res)?.users || []);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [role, search]);
  useEffect(() => { load(); }, [load]);

  return (
    <div>
      <PageHeader title="All users" subtitle="Read-only directory of student, parent and administrator accounts." />
      {error && <InlineAlert tone="danger">{error}</InlineAlert>}
      <div className="fqa-panel">
        <div className="row g-2 mb-3">
          <div className="col-md-4"><input className="form-control" placeholder="Search name or email" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
          <div className="col-md-3">
            <select className="form-select" value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="">All roles</option><option value="student">Students</option><option value="parent">Parents</option><option value="admin">Administrators</option>
            </select>
          </div>
          <div className="col-md-2"><button type="button" className="btn btn-outline-secondary" onClick={load}><FiRefreshCw className="me-1" /> Refresh</button></div>
        </div>
        {loading ? <LoadingState /> : !rows.length ? <EmptyState title="No users match" /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr><th>Full name</th><th>Email / login ID</th><th>Role</th><th>Status</th><th>Created</th><th>Last login</th></tr></thead>
              <tbody>
                {rows.map((u) => (
                  <tr key={u.id}>
                    <td className="fw-semibold">{u.full_name}</td><td className="small">{u.email}</td>
                    <td><span className="badge text-bg-light border text-capitalize">{u.role}</span></td>
                    <td><StatusBadge status={u.is_active ? "active" : "inactive"} label={u.is_active ? "Active" : "Deactivated"} /></td>
                    <td className="small">{fmtDateTime(u.created_at)}</td><td className="small">{u.last_login_at ? fmtDateTime(u.last_login_at) : "Never"}</td>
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

// ---------------------------------------------------------------------------
// Broadcast notifications
// ---------------------------------------------------------------------------
export function AdminNotifications() {
  const [form, setForm] = useState({ title: "", message: "", category: "general", severity: "info", target_role: "student" });
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const submit = async (e) => {
    e.preventDefault(); setSending(true); setError(""); setResult(null);
    try {
      setResult(unwrap(await api.post("/api/admin/notifications", form)));
      setForm({ title: "", message: "", category: "general", severity: "info", target_role: form.target_role });
    } catch (err) { setError(errorMessage(err)); }
    finally { setSending(false); }
  };

  return (
    <div>
      <PageHeader title="Send in-app notification" subtitle="Broadcast an announcement to active student and/or parent accounts. Notifications appear in each recipient's Notifications page." />
      {error && <InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert>}
      {result && <InlineAlert tone="success" dismissible onClose={() => setResult(null)}>Notification “{result.title}” sent to <strong>{result.notified_count}</strong> account(s).</InlineAlert>}
      <div className="fqa-panel">
        <form className="row g-3" onSubmit={submit}>
          <div className="col-md-8"><label className="form-label">Title</label><input className="form-control" required minLength={2} maxLength={200} value={form.title} onChange={set("title")} /></div>
          <div className="col-md-4">
            <label className="form-label">Recipients</label>
            <select className="form-select" value={form.target_role} onChange={set("target_role")}>
              <option value="student">All active students</option><option value="parent">All active parents</option><option value="all">All active students and parents</option>
            </select>
          </div>
          <div className="col-12"><label className="form-label">Message</label><textarea className="form-control" rows={4} required minLength={2} maxLength={2000} value={form.message} onChange={set("message")} placeholder="e.g. The last date to pay the even semester examination fee is 20 February 2027." /></div>
          <div className="col-md-4">
            <label className="form-label">Category</label>
            <select className="form-select" value={form.category} onChange={set("category")}>
              {["general", "fee", "deadline", "scholarship", "exam", "payment"].map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}
            </select>
          </div>
          <div className="col-md-4">
            <label className="form-label">Severity</label>
            <select className="form-select" value={form.severity} onChange={set("severity")}>
              {["info", "success", "warning", "danger"].map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}
            </select>
          </div>
          <div className="col-12"><button type="submit" className="btn btn-primary" disabled={sending}>{sending ? <span className="spinner-border spinner-border-sm me-2" /> : <FiBell className="me-2" />}Send notification</button></div>
        </form>
      </div>
    </div>
  );
}
