import { useEffect, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth/AuthContext";
import { isStaff, ROLE_LABEL } from "../auth/roles";
import { IconBell, IconClose, IconDashboard, IconFile, IconLogout, IconMenu, IconPlus, IconQueue, IconSearch, IconUsers } from "./Icons";
import ThemeToggle from "./ThemeToggle";

const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("") || "?";

// Layout for every logged-in page: dark sidebar, a top bar (theme button and user), then the page.
// Menu items depend on the role. Under 900px the sidebar becomes a slide-in drawer opened from the top bar.
export default function AppShell() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [pending, setPending] = useState<{ waiting: number; urgent: number } | null>(null);
  const staff = isStaff(user?.role);

  // The bell counts cases waiting for human review (staff only). Real numbers from the stats endpoint; no badge if it fails.
  useEffect(() => {
    if (!staff) return;
    let live = true;
    api.stats().then((s) => live && setPending({ waiting: s.counts.pendingReview, urgent: s.counts.urgentPending })).catch(() => live && setPending(null));
    return () => { live = false; };
  }, [staff, location.pathname]);

  // Search filters the list page (queue for staff, own dashboard for applicants) by applicant, car or id.
  function submitSearch(e: FormEvent) {
    e.preventDefault();
    const q = query.trim();
    navigate(`${staff ? "/queue" : "/dashboard"}${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  }

  // Close the drawer after every navigation, and on Escape.
  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  if (!user) return null;
  // Same key for every tab of one application, so switching tabs does not reload it.
  const pageKey = location.pathname.split("/").slice(0, 3).join("/");
  return (
    <div className="shell">
      <div className={`scrim ${open ? "open" : ""}`} onClick={() => setOpen(false)} aria-hidden="true" />
      <aside className={`sidebar ${open ? "open" : ""}`} id="app-sidebar">
        <div className="brand"><span className="brand-mark" aria-hidden="true" />OmniRisk</div>
        <nav className="side-nav" aria-label="Main">
          <NavLink to="/dashboard"><IconDashboard />Dashboard</NavLink>
          {user.role === "APPLICANT" && <NavLink to="/applications/new"><IconPlus />New application</NavLink>}
          {isStaff(user.role) && <NavLink to="/applications"><IconFile />Applications</NavLink>}
          {isStaff(user.role) && <NavLink to="/queue"><IconQueue />Review queue</NavLink>}
          {user.role === "ADMIN" && <NavLink to="/users"><IconUsers />Users</NavLink>}
        </nav>
        <div className="side-user">
          <button type="button" className="secondary side-logout" onClick={logout}><IconLogout />Log out</button>
        </div>
      </aside>
      <div className="shell-main">
        <header className="topbar">
          <button type="button" className="menu-btn topbar-menu" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls="app-sidebar" onClick={() => setOpen((o) => !o)}>
            {open ? <IconClose /> : <IconMenu />}
          </button>
          <span className="brand topbar-brand"><span className="brand-mark" aria-hidden="true" />OmniRisk</span>
          <form className="top-search" role="search" onSubmit={submitSearch}>
            <IconSearch />
            <input type="search" aria-label={staff ? "Search applications by applicant, car or id" : "Search my applications"} placeholder={staff ? "Search applicant, car or id" : "Search my applications"} value={query} onChange={(e) => setQuery(e.target.value)} />
          </form>
          <div className="topbar-right">
            {staff && (
              <Link to="/queue" className="bell" aria-label={pending ? `${pending.waiting} case(s) waiting for review${pending.urgent ? `, ${pending.urgent} urgent` : ""}` : "Review queue"} title="Cases waiting for review">
                <IconBell />
                {pending && pending.waiting > 0 && <span className={`bell-badge ${pending.urgent > 0 ? "urgent" : ""}`}>{pending.waiting}</span>}
              </Link>
            )}
            <ThemeToggle />
            <div className="user-chip" title={user.email}>
              <span className="avatar" aria-hidden="true">{initials(user.name)}</span>
              <span className="user-chip-text">
                <span className="name">{user.name}</span>
                <span className="muted small">{ROLE_LABEL[user.role]}{user.underwriterCode ? ` ${user.underwriterCode}` : ""}</span>
              </span>
            </div>
          </div>
        </header>
        <main>
          <div className="page fade-in" key={pageKey}>
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
