import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { FiCheckCircle, FiLogIn, FiUserPlus } from "react-icons/fi";
import AuthShell from "../components/AuthShell";
import { InlineAlert } from "../components/ui";
import { ROLE_HOME, useAuth } from "../context/AuthContext";
import api, { errorMessage, fieldErrors, unwrap } from "../services/api";

function AlreadySignedIn({ role }) {
  const { token, user, initializing } = useAuth();
  if (initializing) return null;
  if (token && user && user.role === role) return <Navigate to={ROLE_HOME[role]} replace />;
  return null;
}

function useSubmit(handler) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (event) => {
    event?.preventDefault?.();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await handler();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, setError, run };
}

export function StudentLogin() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const { busy, error, run } = useSubmit(async () => {
    await login("/api/auth/login", form);
    navigate(location.state?.from || "/student/dashboard", { replace: true });
  });
  return (
    <AuthShell title="Student login" subtitle="Use your registered email and password to view your own fee records." accent="student">
      <AlreadySignedIn role="student" />
      {error && <InlineAlert tone="danger">{error}</InlineAlert>}
      <form onSubmit={run}>
        <div className="mb-3">
          <label className="form-label" htmlFor="student-email">Email</label>
          <input id="student-email" type="email" className="form-control" required autoComplete="username"
            value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@example.com" />
        </div>
        <div className="mb-3">
          <label className="form-label" htmlFor="student-password">Password</label>
          <input id="student-password" type="password" className="form-control" required autoComplete="current-password"
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </div>
        <button className="btn btn-primary w-100" disabled={busy} type="submit">
          {busy ? <span className="spinner-border spinner-border-sm me-2" /> : <FiLogIn className="me-2" />} Log in
        </button>
      </form>
      <p className="small text-muted mt-3 mb-1">
        New student? <Link to="/student/register">Create your account</Link> using your roll number and roster details.
      </p>
      <div className="d-flex justify-content-between small mt-2">
        <Link to="/parent/login">Parent login</Link>
        <Link to="/admin/login">Administrator login</Link>
      </div>
    </AuthShell>
  );
}

export function StudentRegister() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: "", roll_number: "", email: "", department: "CSE", academic_year: "2026-2027",
    year_of_study: "1", semester: "1", phone: "", password: "", confirm: "",
  });
  const [localError, setLocalError] = useState("");
  const { busy, error, setError, run } = useSubmit(async () => {
    if (form.password !== form.confirm) {
      setLocalError("Passwords do not match.");
      return;
    }
    setLocalError("");
    const payload = { ...form };
    delete payload.confirm;
    payload.year_of_study = Number(form.year_of_study);
    payload.semester = Number(form.semester);
    if (!payload.phone) delete payload.phone;
    await api.post("/api/auth/register", payload);
    await login("/api/auth/login", { email: form.email, password: form.password });
    navigate("/student/dashboard", { replace: true });
  });
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  return (
    <AuthShell title="Student registration" subtitle="Your roll number, department, academic year, year of study and semester must match the administrator-managed roster." accent="student">
      <AlreadySignedIn role="student" />
      {(error || localError) && <InlineAlert tone="danger">{error || localError}</InlineAlert>}
      <form onSubmit={(e) => { setError(""); run(e); }} className="row g-3">
        <div className="col-12">
          <label className="form-label">Full name</label>
          <input className="form-control" required minLength={2} value={form.full_name} onChange={set("full_name")} />
        </div>
        <div className="col-md-6">
          <label className="form-label">Roll number</label>
          <input className="form-control" required value={form.roll_number} onChange={set("roll_number")} placeholder="e.g. 2400030004" />
        </div>
        <div className="col-md-6">
          <label className="form-label">Email</label>
          <input type="email" className="form-control" required value={form.email} onChange={set("email")} />
        </div>
        <div className="col-md-6">
          <label className="form-label">Department</label>
          <input className="form-control" required value={form.department} onChange={set("department")} placeholder="e.g. CSE" />
        </div>
        <div className="col-md-6">
          <label className="form-label">Academic year</label>
          <input className="form-control" required value={form.academic_year} onChange={set("academic_year")} placeholder="2026-2027" />
        </div>
        <div className="col-md-3">
          <label className="form-label">Year of study</label>
          <input type="number" min="1" max="5" className="form-control" required value={form.year_of_study} onChange={set("year_of_study")} />
        </div>
        <div className="col-md-3">
          <label className="form-label">Semester</label>
          <input type="number" min="1" max="10" className="form-control" required value={form.semester} onChange={set("semester")} />
        </div>
        <div className="col-md-6">
          <label className="form-label">Phone <span className="text-muted small">(optional)</span></label>
          <input className="form-control" value={form.phone} onChange={set("phone")} placeholder="10-digit number" />
        </div>
        <div className="col-md-6">
          <label className="form-label">Password</label>
          <input type="password" className="form-control" required minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} />
          <div className="form-text">At least 8 characters with a letter and a digit.</div>
        </div>
        <div className="col-md-6">
          <label className="form-label">Confirm password</label>
          <input type="password" className="form-control" required autoComplete="new-password" value={form.confirm} onChange={set("confirm")} />
        </div>
        <div className="col-12">
          <button className="btn btn-primary w-100" disabled={busy} type="submit">
            {busy ? <span className="spinner-border spinner-border-sm me-2" /> : <FiUserPlus className="me-2" />} Register and sign in
          </button>
        </div>
      </form>
      <p className="small text-muted mt-3 mb-0">
        Already registered? <Link to="/student/login">Log in</Link>. Not on the roster? Contact the college administration.
      </p>
    </AuthShell>
  );
}

export function ParentLogin() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ login_id: "", password: "" });
  const { busy, error, run } = useSubmit(async () => {
    await login("/api/parent/login", form);
    navigate("/parent/dashboard", { replace: true });
  });
  return (
    <AuthShell title="Parent login" subtitle="Sign in with your parent login ID (parent@<ROLL>) or the email provided by the administrator." accent="parent">
      <AlreadySignedIn role="parent" />
      {error && <InlineAlert tone="danger">{error}</InlineAlert>}
      <form onSubmit={run}>
        <div className="mb-3">
          <label className="form-label" htmlFor="parent-login-id">Parent login ID</label>
          <input id="parent-login-id" className="form-control" required autoComplete="username"
            value={form.login_id} onChange={(e) => setForm({ ...form, login_id: e.target.value })} placeholder="parent@2300030001" />
        </div>
        <div className="mb-3">
          <label className="form-label" htmlFor="parent-password">Password</label>
          <input id="parent-password" type="password" className="form-control" required autoComplete="current-password"
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </div>
        <button className="btn btn-primary w-100" disabled={busy} type="submit">
          {busy ? <span className="spinner-border spinner-border-sm me-2" /> : <FiLogIn className="me-2" />} Log in
        </button>
      </form>
      <p className="small text-muted mt-3 mb-1">
        Received an invitation code? <Link to="/parent/register">Complete parent registration</Link>.
      </p>
      <p className="small text-muted mb-0">Parent accounts are created or invited by the fee-office administrator.</p>
      <div className="d-flex justify-content-between small mt-2">
        <Link to="/student/login">Student login</Link>
        <Link to="/admin/login">Administrator login</Link>
      </div>
    </AuthShell>
  );
}

export function ParentRegister() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    login_id: "", email: "", invitation_code: "", full_name: "", phone: "", password: "", confirm: "",
  });
  const [info, setInfo] = useState(null);
  const [checking, setChecking] = useState(false);
  const [localError, setLocalError] = useState("");
  const { busy, error, setError, run } = useSubmit(async () => {
    if (form.password !== form.confirm) {
      setLocalError("Passwords do not match.");
      return;
    }
    setLocalError("");
    const payload = { ...form };
    delete payload.confirm;
    if (!payload.phone) delete payload.phone;
    await api.post("/api/parent/register", payload);
    await login("/api/parent/login", { login_id: form.login_id, password: form.password });
    navigate("/parent/dashboard", { replace: true });
  });
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const checkInvitation = async () => {
    setChecking(true);
    setInfo(null);
    setError("");
    try {
      const res = await api.post("/api/parent/invitation-info", {
        login_id: form.login_id, email: form.email, invitation_code: form.invitation_code,
      });
      setInfo(unwrap(res));
    } catch (err) {
      const fe = fieldErrors(err);
      setError(errorMessage(err) + (Object.keys(fe).length ? "" : ""));
    } finally {
      setChecking(false);
    }
  };

  return (
    <AuthShell title="Parent registration" subtitle="Registration is invitation-only. Enter the one-time code, parent login ID and email supplied by the administrator." accent="parent">
      <AlreadySignedIn role="parent" />
      {(error || localError) && <InlineAlert tone="danger">{error || localError}</InlineAlert>}
      {info?.valid && (
        <InlineAlert tone="success">
          <FiCheckCircle className="me-2" /> Invitation valid for <strong>{info.roll_number}</strong>. {info.note}
        </InlineAlert>
      )}
      <form onSubmit={(e) => { setError(""); run(e); }} className="row g-3">
        <div className="col-md-6">
          <label className="form-label">Parent login ID</label>
          <input className="form-control" required value={form.login_id} onChange={set("login_id")} placeholder="parent@2400030004" />
        </div>
        <div className="col-md-6">
          <label className="form-label">Invited email</label>
          <input type="email" className="form-control" required value={form.email} onChange={set("email")} />
        </div>
        <div className="col-md-6">
          <label className="form-label">Invitation code</label>
          <input className="form-control" required value={form.invitation_code} onChange={set("invitation_code")} />
        </div>
        <div className="col-md-6 d-flex align-items-end">
          <button type="button" className="btn btn-outline-primary w-100" onClick={checkInvitation} disabled={checking || !form.login_id || !form.email || !form.invitation_code}>
            {checking ? <span className="spinner-border spinner-border-sm me-2" /> : null} Check invitation
          </button>
        </div>
        <div className="col-12">
          <label className="form-label">Full name</label>
          <input className="form-control" required minLength={2} value={form.full_name} onChange={set("full_name")} />
        </div>
        <div className="col-md-6">
          <label className="form-label">Phone <span className="text-muted small">(optional)</span></label>
          <input className="form-control" value={form.phone} onChange={set("phone")} />
        </div>
        <div className="col-md-6">
          <label className="form-label">Password</label>
          <input type="password" className="form-control" required minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} />
        </div>
        <div className="col-md-6">
          <label className="form-label">Confirm password</label>
          <input type="password" className="form-control" required autoComplete="new-password" value={form.confirm} onChange={set("confirm")} />
        </div>
        <div className="col-12">
          <button className="btn btn-primary w-100" disabled={busy} type="submit">
            {busy ? <span className="spinner-border spinner-border-sm me-2" /> : <FiUserPlus className="me-2" />} Create parent account
          </button>
        </div>
      </form>
      <p className="small text-muted mt-3 mb-0">Already registered? <Link to="/parent/login">Parent login</Link></p>
    </AuthShell>
  );
}

export function AdminLogin() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const { busy, error, run } = useSubmit(async () => {
    await login("/api/admin/login", form);
    navigate("/admin/dashboard", { replace: true });
  });
  return (
    <AuthShell title="Administrator login" subtitle="Administrator accounts are provisioned only through the secure local CLI or demo seeding. Public admin registration is not available." accent="admin">
      <AlreadySignedIn role="admin" />
      {error && <InlineAlert tone="danger">{error}</InlineAlert>}
      <form onSubmit={run}>
        <div className="mb-3">
          <label className="form-label" htmlFor="admin-email">Administrator email</label>
          <input id="admin-email" type="email" className="form-control" required autoComplete="username"
            value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </div>
        <div className="mb-3">
          <label className="form-label" htmlFor="admin-password">Password</label>
          <input id="admin-password" type="password" className="form-control" required autoComplete="current-password"
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </div>
        <button className="btn btn-dark w-100" disabled={busy} type="submit">
          {busy ? <span className="spinner-border spinner-border-sm me-2" /> : <FiLogIn className="me-2" />} Log in as administrator
        </button>
      </form>
      <div className="d-flex justify-content-between small mt-3">
        <Link to="/student/login">Student login</Link>
        <Link to="/parent/login">Parent login</Link>
      </div>
    </AuthShell>
  );
}
