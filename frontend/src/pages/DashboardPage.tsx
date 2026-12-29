import { useAuth } from "../auth/AuthContext";
import { isStaff } from "../auth/roles";
import StaffDashboard from "./StaffDashboard";
import UserDashboard from "./UserDashboard";

export default function DashboardPage() {
  const { user } = useAuth();
  return isStaff(user?.role) ? <StaffDashboard /> : <UserDashboard />;
}
