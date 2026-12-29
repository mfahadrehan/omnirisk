import { Navigate, Route, Routes } from "react-router-dom";
import RequireAuth from "./auth/RequireAuth";
import AppShell from "./components/AppShell";
import PublicLayout from "./components/PublicLayout";
import ApplicationLayout from "./pages/application/ApplicationLayout";
import { DamageTab, DecisionTab, DocumentsTab, OverviewTab, ValuationTab } from "./pages/application/ApplicationTabs";
import ApplicationsPage from "./pages/ApplicationsPage";
import DashboardPage from "./pages/DashboardPage";
import LandingPage from "./pages/LandingPage";
import LoginPage from "./pages/LoginPage";
import NewApplicationPage from "./pages/NewApplicationPage";
import QueuePage from "./pages/QueuePage";
import SignupPage from "./pages/SignupPage";
import UsersPage from "./pages/UsersPage";

export default function App() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
      </Route>
      <Route element={<RequireAuth><AppShell /></RequireAuth>}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/applications/new" element={<RequireAuth roles={["APPLICANT"]}><NewApplicationPage /></RequireAuth>} />
        <Route path="/apply" element={<Navigate to="/applications/new" replace />} />
        <Route path="/applications" element={<RequireAuth roles={["UNDERWRITER", "ADMIN"]}><ApplicationsPage /></RequireAuth>} />
        <Route path="/queue" element={<RequireAuth roles={["UNDERWRITER", "ADMIN"]}><QueuePage /></RequireAuth>} />
        <Route path="/users" element={<RequireAuth roles={["ADMIN"]}><UsersPage /></RequireAuth>} />
        <Route path="/applications/:id" element={<ApplicationLayout />}>
          <Route index element={<OverviewTab />} />
          <Route path="documents" element={<DocumentsTab />} />
          <Route path="damage" element={<DamageTab />} />
          <Route path="valuation" element={<ValuationTab />} />
          <Route path="decision" element={<DecisionTab />} />
        </Route>
        <Route path="*" element={<p>Page not found.</p>} />
      </Route>
    </Routes>
  );
}
