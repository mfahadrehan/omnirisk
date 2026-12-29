import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setSessionExpiredHandler, tokenStore, type AuthUser } from "../api";

type Status = "loading" | "anon" | "authed";

interface AuthValue {
  user: AuthUser | null;
  status: Status;
  sessionExpired: boolean; // true after the backend rejected a stored token
  login: (email: string, password: string) => Promise<AuthUser>;
  signup: (name: string, email: string, password: string) => Promise<AuthUser>;
  logout: () => void;
}

const AuthCtx = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<Status>(() => (tokenStore.get() ? "loading" : "anon"));
  const [sessionExpired, setSessionExpired] = useState(false);

  // Any request answered with 401 while a token was sent ends the session everywhere at once.
  useEffect(() => {
    setSessionExpiredHandler(() => {
      setUser(null);
      setStatus("anon");
      setSessionExpired(true);
    });
    return () => setSessionExpiredHandler(null);
  }, []);

  // On page load: ask the backend who the stored token belongs to.
  useEffect(() => {
    if (!tokenStore.get()) return;
    let alive = true;
    api
      .me()
      .then(({ user }) => {
        if (!alive) return;
        setUser(user);
        setStatus("authed");
      })
      .catch(() => {
        // 401: the handler above already ended the session. Backend unreachable: stay logged out
        // but keep the token, so a reload works once the backend is back.
        if (alive) setStatus((s) => (s === "loading" ? "anon" : s));
      });
    return () => {
      alive = false;
    };
  }, []);

  const finish = useCallback((r: { token: string; user: AuthUser }) => {
    tokenStore.set(r.token);
    setUser(r.user);
    setStatus("authed");
    setSessionExpired(false);
    return r.user;
  }, []);

  const login = useCallback(async (email: string, password: string) => finish(await api.login(email, password)), [finish]);
  const signup = useCallback(
    async (name: string, email: string, password: string) => finish(await api.signup(name, email, password)),
    [finish],
  );
  const logout = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    setStatus("anon");
    setSessionExpired(false);
  }, []);

  const value = useMemo(
    () => ({ user, status, sessionExpired, login, signup, logout }),
    [user, status, sessionExpired, login, signup, logout],
  );
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(AuthCtx);
  if (!v) throw new Error("useAuth must be used inside <AuthProvider>");
  return v;
}
