import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { homeFor } from "../auth/roles";
import AuthLayout from "../components/AuthLayout";
import { IconEye, IconEyeOff } from "../components/Icons";

export default function LoginPage() {
  const { user, login, sessionExpired } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPw, setShowPw] = useState(false);

  if (user) return <Navigate to={from ?? homeFor(user.role)} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError("Enter your email and password.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const u = await login(email.trim(), password);
      navigate(from ?? homeFor(u.role), { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout>
      <h1>Welcome back</h1>
      <div className="muted">Log in to the OmniRisk underwriting workspace.</div>
      {sessionExpired && <div className="notice" role="status">Your session ended. Log in again to continue.</div>}
      <form onSubmit={submit} noValidate>
        <label>Email<input type="email" autoComplete="username" placeholder="name@company.com" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Password
          <span className="pw-field">
            <input type={showPw ? "text" : "password"} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            <button type="button" className="pw-toggle" aria-label={showPw ? "Hide password" : "Show password"} aria-pressed={showPw} onClick={() => setShowPw((v) => !v)}>{showPw ? <IconEyeOff /> : <IconEye />}</button>
          </span>
        </label>
        {error && <div className="field-error" role="alert">{error}</div>}
        <button type="submit" disabled={busy}>{busy ? "Logging in..." : "Log in"}</button>
      </form>
      <p className="small muted">No account? <Link to="/signup">Sign up as an applicant</Link></p>
    </AuthLayout>
  );
}
