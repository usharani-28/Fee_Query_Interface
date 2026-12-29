import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  FiBarChart2, FiBell, FiBookOpen, FiBriefcase, FiCalendar, FiCreditCard, FiFileText, FiFolder,
  FiGrid, FiLayers, FiLogOut, FiMail, FiMenu, FiMessageSquare, FiPieChart, FiShield, FiUser,
  FiUserCheck, FiUserPlus, FiUsers, FiX,
} from "react-icons/fi";
import { useAuth } from "../context/AuthContext";

const ICONS = {
  grid: FiGrid,
  rupee: FiCreditCard,
  chat: FiMessageSquare,
  bell: FiBell,
  user: FiUser,
  users: FiUsers,
  roster: FiUserCheck,
  parents: FiUsers,
  mapping: FiBriefcase,
  invitation: FiUserPlus,
  fees: FiLayers,
  dues: FiCreditCard,
  docs: FiFolder,
  analytics: FiBarChart2,
  pie: FiPieChart,
  mail: FiMail,
  shield: FiShield,
  book: FiBookOpen,
  calendar: FiCalendar,
  file: FiFileText,
};

const NAV = {
  student: [
    { to: "/student/dashboard", label: "Dashboard", icon: "grid" },
    { to: "/student/fees", label: "Fee Details", icon: "rupee" },
    { to: "/student/payments", label: "Payment History", icon: "file" },
    { to: "/student/chat", label: "Fee Assistant Chat", icon: "chat" },
    { to: "/student/notifications", label: "Notifications", icon: "bell" },
    { to: "/student/profile", label: "Profile", icon: "user" },
  ],
  parent: [
    { to: "/parent/dashboard", label: "Family Dashboard", icon: "grid" },
    { to: "/parent/fees", label: "Fee Details", icon: "rupee" },
    { to: "/parent/payments", label: "Payment History", icon: "file" },
    { to: "/parent/chat", label: "Fee Assistant Chat", icon: "chat" },
    { to: "/parent/notifications", label: "Notifications", icon: "bell" },
    { to: "/parent/profile", label: "Profile", icon: "user" },
  ],
  admin: [
    { section: "Overview" },
    { to: "/admin/dashboard", label: "Dashboard", icon: "grid" },
    { to: "/admin/analytics", label: "Analytics & RAG", icon: "analytics" },
    { section: "People" },
    { to: "/admin/students", label: "Students", icon: "users" },
    { to: "/admin/roster", label: "Student Roster", icon: "roster" },
    { to: "/admin/parents", label: "Parents", icon: "parents" },
    { to: "/admin/mappings", label: "Parent-Child Mapping", icon: "mapping" },
    { to: "/admin/invitations", label: "Parent Invitations", icon: "invitation" },
    { to: "/admin/users", label: "All Users", icon: "shield" },
    { section: "Fee Office" },
    { to: "/admin/fees", label: "Fee Management", icon: "fees" },
    { to: "/admin/pending", label: "Pending Dues", icon: "dues" },
    { to: "/admin/documents", label: "Fee Documents", icon: "docs" },
    { to: "/admin/notifications", label: "Send Notification", icon: "bell" },
    { section: "Account" },
    { to: "/admin/profile", label: "Profile & Security", icon: "user" },
  ],
};

const ROLE_LABEL = { student: "Student", parent: "Parent", admin: "Administrator" };

export default function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const role = user?.role || "student";
  const items = NAV[role] || [];
  const current = [...items].reverse().find((item) => item.to && (location.pathname === item.to || location.pathname.startsWith(`${item.to}/`)));
  const initials = (user?.full_name || "U").split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();

  const handleLogout = async () => {
    await logout();
    navigate(`/${role}/login`, { replace: true });
  };

  const close = () => setOpen(false);

  return (
    <div className="fqa-shell">
      {open && <div className="fqa-sidebar-backdrop d-lg-none" onClick={close} />}
      <aside className={`fqa-sidebar ${open ? "is-open" : ""}`} aria-label="Main navigation">
        <div className="fqa-brand">
          <div className="fqa-brand-mark"><FiBookOpen /></div>
          <div className="flex-grow-1">
            <div className="fw-bold lh-sm">Fee Query Assistant</div>
            <small className="text-white-50">Education fee help desk</small>
          </div>
          <button type="button" className="btn btn-sm btn-link text-white d-lg-none p-0" onClick={close} aria-label="Close navigation">
            <FiX size={22} />
          </button>
        </div>
        <div className="fqa-role-chip">
          <FiShield size={14} /> {ROLE_LABEL[role]} workspace
        </div>
        <nav className="fqa-nav">
          {items.map((item, index) => {
            if (item.section) {
              return <div className="fqa-nav-section" key={`sec-${index}`}>{item.section}</div>;
            }
            const Icon = ICONS[item.icon] || FiGrid;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `fqa-nav-link ${isActive ? "active" : ""}`}
                onClick={close}
              >
                <Icon size={17} />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
        <div className="fqa-sidebar-footer">
          <div className="small text-white-50 mb-2">Signed in as</div>
          <div className="fw-semibold text-truncate">{user?.full_name}</div>
          <div className="small text-white-50 text-truncate mb-3">{user?.email}</div>
          <button type="button" className="btn btn-sm btn-outline-light w-100" onClick={handleLogout}>
            <FiLogOut className="me-2" /> Log out
          </button>
        </div>
      </aside>

      <div className="fqa-main">
        <header className="fqa-topbar">
          <button type="button" className="btn btn-light d-lg-none" onClick={() => setOpen(true)} aria-label="Open navigation">
            <FiMenu size={20} />
          </button>
          <div className="flex-grow-1 min-w-0">
            <div className="text-muted small d-none d-sm-block">{ROLE_LABEL[role]} workspace</div>
            <h2 className="h5 mb-0 text-truncate">{current?.label || "Fee Query Assistant"}</h2>
          </div>
          <NavLink to={`/${role}/profile`} className="fqa-user-pill text-decoration-none" title="Open profile">
            <span className="fqa-avatar">{initials}</span>
            <span className="d-none d-md-inline text-truncate">{user?.full_name}</span>
          </NavLink>
        </header>
        <main className="fqa-content">
          <Outlet />
        </main>
        <footer className="fqa-footer">
          Education Fee Query Assistant · Fictional demo data · Payments are admin-verified offline fee-office records (no payment gateway).
        </footer>
      </div>
    </div>
  );
}
