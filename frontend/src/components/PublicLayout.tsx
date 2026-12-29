import { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { IconClose, IconMenu } from "./Icons";
import ThemeToggle from "./ThemeToggle";

const LINKS: [string, string][] = [
  ["/#how", "How it works"],
  ["/#features", "Features"],
  ["/#limits", "Limits"],
  ["/#stack", "Tech stack"],
  ["/#data", "Data and licences"],
];
const AUTH_PATHS = ["/login", "/signup"];

// Header and footer for the pages shown before login. Login and signup are full split-screen pages
// (AuthLayout) and bring their own brand link and theme button, so they get no header or footer here.
// Under 760px the section links and buttons move into a menu opened with the hamburger button.
export default function PublicLayout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname, location.hash]);

  if (AUTH_PATHS.includes(location.pathname)) return <Outlet />;

  return (
    <>
      <header className="pub-nav">
        <div className="pub-nav-inner">
          <Link to="/" className="brand"><span className="brand-mark" aria-hidden="true" />OmniRisk</Link>
          <nav className="pub-links" aria-label="Sections">
            {LINKS.map(([to, label]) => <Link key={to} to={to}>{label}</Link>)}
          </nav>
          <div className="pub-cta">
            <ThemeToggle />
            <Link className="btn secondary" to="/login">Log in</Link>
            <Link className="btn" to="/signup">Sign up</Link>
          </div>
          <span className="pub-toggle-mobile"><ThemeToggle /></span>
          <button type="button" className="menu-btn" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls="pub-menu" onClick={() => setOpen((o) => !o)}>
            {open ? <IconClose /> : <IconMenu />}
          </button>
        </div>
        <nav id="pub-menu" className={`pub-menu ${open ? "open" : ""}`} aria-label="Menu">
          {LINKS.map(([to, label]) => <Link key={to} to={to}>{label}</Link>)}
          <div className="menu-cta">
            <Link className="btn secondary" to="/login">Log in</Link>
            <Link className="btn" to="/signup">Sign up</Link>
          </div>
        </nav>
      </header>
      <Outlet />
      <footer className="pub-footer">
        <div className="pub-footer-inner">
          OmniRisk is a university prototype. It is not a lending product and makes no real credit decisions.
        </div>
      </footer>
    </>
  );
}
