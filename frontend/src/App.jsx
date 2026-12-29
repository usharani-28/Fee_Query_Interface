import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import ProtectedRoute from "./components/ProtectedRoute";
import Layout from "./components/Layout";
import { Landing, About, Features, NotFound } from "./pages/PublicPages";
import { AdminLogin, ParentLogin, ParentRegister, StudentLogin, StudentRegister } from "./pages/AuthPages";
import {
  StudentChat, StudentDashboard, StudentFeeDetails, StudentPayments,
} from "./pages/StudentPages";
import {
  ParentChat, ParentDashboard, ParentFeeDetails, ParentNotifications, ParentPayments, ParentProfile,
} from "./pages/ParentPages";
import { AdminAnalytics, AdminDashboard, AdminProfile } from "./pages/AdminDashboard";
import {
  AdminInvitations, AdminMappings, AdminNotifications, AdminParents, AdminRoster, AdminStudents, AdminUsers,
} from "./pages/AdminPeople";
import { AdminDocuments, AdminFees, AdminPending } from "./pages/AdminFeeOffice";

// Student notifications/profile use the shared role-aware panels.
import SharedNotificationsPanel from "./components/NotificationsPanel";
import SharedProfilePanel from "./components/ProfilePanel";

function StudentNotificationsPage() { return <SharedNotificationsPanel role="student" />; }
function StudentProfilePage() { return <SharedProfilePanel role="student" />; }

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/about" element={<About />} />
          <Route path="/features" element={<Features />} />
          <Route path="/student/login" element={<StudentLogin />} />
          <Route path="/student/register" element={<StudentRegister />} />
          <Route path="/parent/login" element={<ParentLogin />} />
          <Route path="/parent/register" element={<ParentRegister />} />
          <Route path="/admin/login" element={<AdminLogin />} />

          <Route path="/student" element={<ProtectedRoute role="student" />}>
            <Route element={<Layout />}>
              <Route index element={<StudentDashboard />} />
              <Route path="dashboard" element={<StudentDashboard />} />
              <Route path="fees" element={<StudentFeeDetails />} />
              <Route path="payments" element={<StudentPayments />} />
              <Route path="chat" element={<StudentChat />} />
              <Route path="notifications" element={<StudentNotificationsPage />} />
              <Route path="profile" element={<StudentProfilePage />} />
            </Route>
          </Route>

          <Route path="/parent" element={<ProtectedRoute role="parent" />}>
            <Route element={<Layout />}>
              <Route index element={<ParentDashboard />} />
              <Route path="dashboard" element={<ParentDashboard />} />
              <Route path="fees" element={<ParentFeeDetails />} />
              <Route path="payments" element={<ParentPayments />} />
              <Route path="chat" element={<ParentChat />} />
              <Route path="notifications" element={<ParentNotifications />} />
              <Route path="profile" element={<ParentProfile />} />
            </Route>
          </Route>

          <Route path="/admin" element={<ProtectedRoute role="admin" />}>
            <Route element={<Layout />}>
              <Route index element={<AdminDashboard />} />
              <Route path="dashboard" element={<AdminDashboard />} />
              <Route path="analytics" element={<AdminAnalytics />} />
              <Route path="students" element={<AdminStudents />} />
              <Route path="roster" element={<AdminRoster />} />
              <Route path="parents" element={<AdminParents />} />
              <Route path="mappings" element={<AdminMappings />} />
              <Route path="invitations" element={<AdminInvitations />} />
              <Route path="users" element={<AdminUsers />} />
              <Route path="fees" element={<AdminFees />} />
              <Route path="pending" element={<AdminPending />} />
              <Route path="documents" element={<AdminDocuments />} />
              <Route path="notifications" element={<AdminNotifications />} />
              <Route path="profile" element={<AdminProfile />} />
            </Route>
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
