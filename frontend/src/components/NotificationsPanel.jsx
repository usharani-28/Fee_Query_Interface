import { useCallback, useEffect, useState } from "react";
import { FiBell, FiCheck, FiCheckCircle } from "react-icons/fi";
import api, { errorMessage, unwrap } from "../services/api";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, fmtDateTime, titleCase } from "./ui";

export default function NotificationsPanel({ role }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [feedback, setFeedback] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get(`/api/${role}/notifications`);
      setData(unwrap(res));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [role]);

  useEffect(() => { load(); }, [load]);

  const markRead = async (id) => {
    setBusyId(id);
    setFeedback("");
    try {
      await api.post(`/api/${role}/notifications/${id}/read`);
      await load();
    } catch (err) {
      setFeedback(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const markAll = async () => {
    setBusyId("all");
    setFeedback("");
    try {
      await api.post(`/api/${role}/notifications/read-all`);
      await load();
    } catch (err) {
      setFeedback(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const items = data?.notifications || [];
  return (
    <div>
      <PageHeader
        title="Notifications"
        subtitle={data?.note || "In-app notifications from the fee office."}
        actions={
          <button type="button" className="btn btn-outline-primary btn-sm" onClick={markAll} disabled={busyId === "all" || !data?.unread_count}>
            <FiCheck className="me-1" /> Mark all as read {data?.unread_count ? `(${data.unread_count})` : ""}
          </button>
        }
      />
      {feedback && <InlineAlert tone="danger">{feedback}</InlineAlert>}
      {loading ? <LoadingState label="Loading notifications..." /> : error ? <ErrorState message={error} onRetry={load} /> : (
        <div className="fqa-panel">
          {!items.length ? (
            <EmptyState title="No notifications yet" message="Fee office announcements and payment reminders will appear here." icon={<FiBell size={24} />} />
          ) : (
            <div className="d-flex flex-column gap-2">
              {items.map((n) => (
                <div key={n.id} className={`fqa-notification ${n.is_read ? "is-read" : "is-unread"}`}>
                  <div className="d-flex justify-content-between gap-2 align-items-start">
                    <div>
                      <div className="fw-semibold">
                        {!n.is_read && <span className="fqa-unread-dot" />}
                        {n.title}
                        <span className={`badge ms-2 text-bg-${n.severity === "danger" ? "danger" : n.severity === "warning" ? "warning" : n.severity === "success" ? "success" : "info"}`}>
                          {titleCase(n.severity || "info")}
                        </span>
                      </div>
                      <p className="text-muted mb-1 mt-1">{n.message}</p>
                      <small className="text-muted">{fmtDateTime(n.created_at)} · {titleCase(n.category || "general")}</small>
                    </div>
                    {!n.is_read ? (
                      <button type="button" className="btn btn-sm btn-outline-secondary text-nowrap" onClick={() => markRead(n.id)} disabled={busyId === n.id}>
                        {busyId === n.id ? <span className="spinner-border spinner-border-sm me-1" /> : <FiCheckCircle className="me-1" />} Mark read
                      </button>
                    ) : (
                      <span className="small text-muted text-nowrap"><FiCheck className="me-1" /> Read</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
