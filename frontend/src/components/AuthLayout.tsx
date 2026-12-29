import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { IconChart, IconEye, IconInfo, IconLock } from "./Icons";
import ThemeToggle from "./ThemeToggle";

// Split screen for login and signup: a dark brand panel on the left, the form card on the right.
export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-split">
      <aside className="auth-hero">
        <Link to="/" className="brand"><span className="brand-mark" aria-hidden="true" />OmniRisk</Link>
        <div className="auth-hero-body">
          <h2>Smarter auto finance decisions</h2>
          <p className="lead">AI-assisted underwriting and asset risk assessment, checked by a human.</p>
          <ul className="auth-points">
            <li><IconEye />Multi-modal analysis</li>
            <li><IconChart />Automated risk scoring</li>
            <li><IconInfo />Explainable decisions</li>
          </ul>
        </div>
        <p className="auth-hero-foot"><IconLock />University prototype. A human checks every decision.</p>
      </aside>
      <section className="auth-panel">
        <div className="auth-top"><ThemeToggle /></div>
        <div className="auth-card">{children}</div>
      </section>
    </div>
  );
}
