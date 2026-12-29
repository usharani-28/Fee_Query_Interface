import { useCallback, useEffect, useState } from "react";
import { FiLock, FiSave, FiShield } from "react-icons/fi";
import { useAuth } from "../context/AuthContext";
import api, { errorMessage, unwrap } from "../services/api";
import { ErrorState, InlineAlert, LoadingState, PageHeader } from "./ui";

export default function ProfilePanel({ role }) {
  const { user, updateUser, setSessionToken } = useAuth();
  const [details, setDetails] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [profile, setProfile] = useState({ full_name: "", phone: "", designation: "" });
  const [profileMsg, setProfileMsg] = useState({ tone: "", text: "" });
  const [savingProfile, setSavingProfile] = useState(false);
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [pwMsg, setPwMsg] = useState({ tone: "", text: "" });
  const [savingPw, setSavingPw] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get(`/api/${role}/profile`);
      const data = unwrap(res);
      setDetails(data);
      let fullName = data?.account?.full_name || data?.user?.full_name || user?.full_name || "";
      let phone = "";
      let designation = "";
      if (role === "student") phone = data?.profile?.phone || "";
      if (role === "parent") phone = data?.parent_profile?.phone || "";
      if (role === "admin") {
        phone = data?.profile?.phone || "";
        designation = data?.profile?.designation || "";
      }
      setProfile({ full_name: fullName, phone: phone || "", designation: designation || "" });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [role, user?.full_name]);

  useEffect(() => { load(); }, [load]);

  const saveProfile = async (e) => {
    e.preventDefault();
    setSavingProfile(true);
    setProfileMsg({ tone: "", text: "" });
    try {
      const payload = { full_name: profile.full_name, phone: profile.phone };
      if (role === "admin") payload.designation = profile.designation;
      await api.put(`/api/${role}/profile`, payload);
      const me = unwrap(await api.get("/api/auth/me"));
      if (me?.user) updateUser(me.user);
      setProfileMsg({ tone: "success", text: "Profile updated successfully." });
      await load();
    } catch (err) {
      setProfileMsg({ tone: "danger", text: errorMessage(err) });
    } finally {
      setSavingProfile(false);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    setPwMsg({ tone: "", text: "" });
    if (pw.new_password !== pw.confirm) {
      setPwMsg({ tone: "danger", text: "New passwords do not match." });
      return;
    }
    setSavingPw(true);
    try {
      const res = await api.post("/api/auth/me/password", { current_password: pw.current_password, new_password: pw.new_password });
      const data = unwrap(res);
      if (data?.token) setSessionToken(data.token);
      if (data?.user) updateUser(data.user);
      setPw({ current_password: "", new_password: "", confirm: "" });
      setPwMsg({ tone: "success", text: data?.message || "Password changed. Other sessions have been signed out." });
    } catch (err) {
      setPwMsg({ tone: "danger", text: errorMessage(err) });
    } finally {
      setSavingPw(false);
    }
  };

  if (loading) return <LoadingState label="Loading profile..." />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const student = details?.profile;
  const parent = details?.parent_profile;
  return (
    <div>
      <PageHeader title="Profile & security" subtitle="Update your contact details or change your password. Password changes sign out other sessions." />
      <div className="row g-4">
        <div className="col-lg-7">
          <div className="fqa-panel">
            <h2 className="h6 fw-bold mb-3">Account details</h2>
            <dl className="row small mb-4">
              <dt className="col-sm-4 text-muted">Role</dt><dd className="col-sm-8 text-capitalize fw-semibold">{role}</dd>
              <dt className="col-sm-4 text-muted">Login identifier</dt><dd className="col-sm-8">{user?.email}</dd>
              {role === "student" && student && (
                <>
                  <dt className="col-sm-4 text-muted">Roll number</dt><dd className="col-sm-8">{student.roll_number}</dd>
                  <dt className="col-sm-4 text-muted">Department</dt><dd className="col-sm-8">{student.department}</dd>
                  <dt className="col-sm-4 text-muted">Academic year</dt><dd className="col-sm-8">{student.academic_year}</dd>
                  <dt className="col-sm-4 text-muted">Year / Semester</dt><dd className="col-sm-8">Year {student.year_of_study} · Semester {student.semester}</dd>
                </>
              )}
              {role === "admin" && details?.profile && (
                <>
                  <dt className="col-sm-4 text-muted">Designation</dt><dd className="col-sm-8">{details.profile.designation || "—"}</dd>
                </>
              )}
              {role === "parent" && parent && (
                <>
                  <dt className="col-sm-4 text-muted">Parent login ID</dt><dd className="col-sm-8">{parent.login_id}</dd>
                  <dt className="col-sm-4 text-muted">Linked children</dt>
                  <dd className="col-sm-8">{(details.students || []).map((s) => `${s.full_name} (${s.roll_number})`).join(", ") || "—"}</dd>
                </>
              )}
            </dl>
            {role === "student" && (
              <p className="small text-muted">Roll number, department and academic details are administrator-managed. Contact the fee office for corrections.</p>
            )}
            {role === "admin" && <p className="small text-muted">Administrator accounts are provisioned only through the secure local CLI or demo seeding.</p>}
            {profileMsg.text && <InlineAlert tone={profileMsg.tone || "info"}>{profileMsg.text}</InlineAlert>}
            <form onSubmit={saveProfile} className="row g-3">
              <div className="col-md-6">
                <label className="form-label">Full name</label>
                <input className="form-control" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} required minLength={2} />
              </div>
              <div className="col-md-6">
                <label className="form-label">Phone</label>
                <input className="form-control" value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} placeholder="10-digit number" />
              </div>
              {role === "admin" && (
                <div className="col-md-6">
                  <label className="form-label">Designation</label>
                  <input className="form-control" value={profile.designation} onChange={(e) => setProfile({ ...profile, designation: e.target.value })} />
                </div>
              )}
              <div className="col-12">
                <button type="submit" className="btn btn-primary" disabled={savingProfile}>
                  {savingProfile ? <span className="spinner-border spinner-border-sm me-2" /> : <FiSave className="me-2" />} Save profile
                </button>
              </div>
            </form>
          </div>
        </div>
        <div className="col-lg-5">
          <div className="fqa-panel">
            <h2 className="h6 fw-bold mb-1"><FiLock className="me-2" /> Change password</h2>
            <p className="small text-muted">Use at least 8 characters including a letter and a digit. Changing your password revokes all older tokens for this account; this browser receives a fresh session.</p>
            {pwMsg.text && <InlineAlert tone={pwMsg.tone || "info"}>{pwMsg.text}</InlineAlert>}
            <form onSubmit={changePassword} className="d-flex flex-column gap-3">
              <div>
                <label className="form-label">Current password</label>
                <input type="password" className="form-control" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
              </div>
              <div>
                <label className="form-label">New password</label>
                <input type="password" className="form-control" autoComplete="new-password" required minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
              </div>
              <div>
                <label className="form-label">Confirm new password</label>
                <input type="password" className="form-control" autoComplete="new-password" required value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} />
              </div>
              <button type="submit" className="btn btn-outline-primary" disabled={savingPw}>
                {savingPw ? <span className="spinner-border spinner-border-sm me-2" /> : <FiShield className="me-2" />} Change password
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
