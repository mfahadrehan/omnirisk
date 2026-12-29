import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type AdminUser } from "../api";
import { ROLE_LABEL } from "../auth/roles";
import { ErrorBox } from "../components/StateBox";
import { Badge } from "../components/ui";
import { EmptyState, SkeletonRows } from "../components/viz";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// ADMIN only. Read-only list of accounts, plus a form that creates underwriter accounts
// (underwriters cannot sign themselves up; each gets a unique code from the backend).
export default function UsersPage() {
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [formError, setFormError] = useState("");
  const [created, setCreated] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setError(null);
    api.users().then((r) => setUsers(r.users)).catch(setError);
  }, []);
  useEffect(load, [load]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setCreated("");
    if (!name.trim()) return setFormError("Enter a name.");
    if (!EMAIL_RE.test(email.trim())) return setFormError("Enter a valid email address.");
    if (password.length < 10) return setFormError("The password must have at least 10 characters.");
    setBusy(true);
    setFormError("");
    try {
      const r = await api.createUnderwriter(name.trim(), email.trim(), password);
      setCreated(`${r.user.name} was created as underwriter ${r.user.underwriterCode}.`);
      setName("");
      setEmail("");
      setPassword("");
      load();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Could not create the account.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h1>Users</h1>
      <p className="muted">All accounts. Applicants sign up themselves; underwriters are created here.</p>

      {error != null ? <ErrorBox error={error} onRetry={load} /> : !users ? <SkeletonRows rows={4} /> : users.length === 0 ? (
        <EmptyState title="No users" />
      ) : (
        <div className="table-wrap panel"><table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Code</th><th className="r">Applications</th><th className="r">Reviews</th><th>Created</th></tr></thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.name}</td>
                <td>{u.email}</td>
                <td><Badge kind={u.role === "ADMIN" ? "info" : u.role === "UNDERWRITER" ? "warn" : "neutral"}>{ROLE_LABEL[u.role]}</Badge></td>
                <td>{u.underwriterCode ?? <span className="muted">-</span>}</td>
                <td className="r">{u.applicationCount}</td>
                <td className="r">{u.reviewCount}</td>
                <td>{new Date(u.createdAt).toLocaleDateString()}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}

      <section className="card">
        <h2>Add an underwriter</h2>
        <form onSubmit={submit} noValidate className="grid">
          <label>Full name<input value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label>Password (10+ characters)<input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          <div style={{ alignSelf: "end" }}><button type="submit" disabled={busy}>{busy ? "Creating..." : "Create underwriter"}</button></div>
        </form>
        {formError && <div className="field-error" role="alert">{formError}</div>}
        {created && <div className="notice" role="status">{created}</div>}
      </section>
    </div>
  );
}
