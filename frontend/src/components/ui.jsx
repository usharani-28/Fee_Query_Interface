import { FiAlertTriangle, FiInbox, FiRefreshCw } from "react-icons/fi";

export function inr(value) {
  const n = Number(value || 0);
  return `₹${n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function inrShort(value) {
  const n = Number(value || 0);
  if (n >= 10000000) return `₹${(n / 10000000).toFixed(2)} Cr`;
  if (n >= 100000) return `₹${(n / 100000).toFixed(2)} L`;
  if (n >= 1000) return `₹${(n / 1000).toFixed(1)} K`;
  return `₹${n.toFixed(0)}`;
}

export function fmtDate(value) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function fmtDateTime(value) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function titleCase(value) {
  if (!value) return "—";
  return String(value).replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function humanLabel(value) {
  return titleCase(value);
}

export function LoadingState({ label = "Loading..." }) {
  return (
    <div className="fqa-state" role="status">
      <div className="spinner-border text-primary" aria-hidden="true" />
      <p className="mb-0 mt-3 text-muted">{label}</p>
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="fqa-state fqa-error-state" role="alert">
      <FiAlertTriangle size={28} className="text-danger mb-2" />
      <p className="fw-semibold mb-1">We could not load this information</p>
      <p className="text-muted mb-3">{message || "Please try again."}</p>
      {onRetry && (
        <button type="button" className="btn btn-outline-primary btn-sm" onClick={onRetry}>
          <FiRefreshCw className="me-1" /> Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title = "Nothing here yet", message, icon }) {
  return (
    <div className="fqa-state">
      <div className="fqa-empty-icon">{icon || <FiInbox size={24} />}</div>
      <p className="fw-semibold mb-1">{title}</p>
      {message && <p className="text-muted mb-0 small">{message}</p>}
    </div>
  );
}

const STATUS_STYLES = {
  paid: "success",
  verified: "success",
  processed: "success",
  active: "success",
  partial: "warning",
  pending: "warning",
  unpaid: "secondary",
  overdue: "danger",
  failed: "danger",
  inactive: "secondary",
  no_fee_structure: "secondary",
};

export function StatusBadge({ status, label }) {
  const tone = STATUS_STYLES[status] || "info";
  return <span className={`badge rounded-pill text-bg-${tone} fqa-badge`}>{label || titleCase(status)}</span>;
}

export function StatCard({ label, value, hint, icon, tone = "primary" }) {
  return (
    <div className={`fqa-stat-card tone-${tone}`}>
      <div className="d-flex justify-content-between align-items-start gap-2">
        <div>
          <p className="fqa-stat-label mb-1">{label}</p>
          <p className="fqa-stat-value mb-1">{value}</p>
          {hint && <p className="fqa-stat-hint mb-0">{hint}</p>}
        </div>
        {icon && <div className="fqa-stat-icon">{icon}</div>}
      </div>
    </div>
  );
}

export function BarList({ items, valueKey = "value", labelKey = "label", formatter = inrShort, color = "var(--fqa-primary)" }) {
  const max = Math.max(1, ...items.map((item) => Number(item[valueKey] || 0)));
  return (
    <div className="fqa-barlist">
      {items.map((item, index) => {
        const val = Number(item[valueKey] || 0);
        const pct = Math.max(val > 0 ? 3 : 0, Math.round((val / max) * 100));
        return (
          <div className="fqa-barlist-row" key={`${item[labelKey]}-${index}`}>
            <div className="d-flex justify-content-between small mb-1">
              <span className="text-truncate me-2">{item[labelKey]}</span>
              <span className="fw-semibold text-nowrap">{formatter(val, item)}</span>
            </div>
            <div className="fqa-bar-track">
              <div className="fqa-bar-fill" style={{ width: `${pct}%`, background: item.color || color }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function ColumnChart({ items, valueKey = "value", labelKey = "label", formatter = (v) => v }) {
  const max = Math.max(1, ...items.map((item) => Number(item[valueKey] || 0)));
  return (
    <div className="fqa-column-chart" role="img" aria-label="Bar chart">
      {items.map((item, index) => {
        const val = Number(item[valueKey] || 0);
        const pct = Math.max(val > 0 ? 4 : 0, Math.round((val / max) * 88));
        return (
          <div className="fqa-column" key={`${item[labelKey]}-${index}`} title={`${item[labelKey]}: ${formatter(val)}`}>
            <div className="fqa-column-value small">{formatter(val)}</div>
            <div className="fqa-column-track">
              <div className="fqa-column-fill" style={{ height: `${pct}%` }} />
            </div>
            <div className="fqa-column-label">{item[labelKey]}</div>
          </div>
        );
      })}
    </div>
  );
}

export function Progress({ value, tone = "success" }) {
  const pct = Math.max(0, Math.min(100, Number(value || 0)));
  return (
    <div className="progress fqa-progress" role="progressbar" aria-valuenow={pct} aria-valuemin="0" aria-valuemax="100">
      <div className={`progress-bar bg-${tone}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-4">
      <div>
        <h1 className="fqa-page-title mb-1">{title}</h1>
        {subtitle && <p className="text-muted mb-0">{subtitle}</p>}
      </div>
      {actions && <div className="d-flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function InlineAlert({ tone = "info", children, dismissible, onClose }) {
  return (
    <div className={`alert alert-${tone} d-flex justify-content-between align-items-start gap-3`} role="alert">
      <div className="small">{children}</div>
      {dismissible && (
        <button type="button" className="btn-close" aria-label="Close" onClick={onClose} />
      )}
    </div>
  );
}
