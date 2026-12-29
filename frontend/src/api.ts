// Thin client for the OmniRisk backend. The backend is the only thing the browser talks to.
export const API_BASE = (import.meta.env.VITE_API_URL ?? "http://localhost:4000").replace(/\/$/, "");

export type EmploymentType = "SALARIED" | "SELF_EMPLOYED" | "OTHER";
export type DocumentType = "BANK_STATEMENT" | "SALARY_SLIP" | "INCOME_LETTER" | "LOAN_APPLICATION" | "UNKNOWN";

export interface CreateApplicationBody {
  loanAmount: number;
  vehicle: { make: string; model: string; year: number; mileageKm: number | null };
  applicantProfile: {
    age: number;
    employmentType: EmploymentType;
    creditScore: number | null;
    activeLoanCount: number | null;
    delinquentAccountCount: number | null;
    creditHistoryMonths: number | null;
  };
}

export type Role = "APPLICANT" | "UNDERWRITER" | "ADMIN";
export interface AuthUser {
  id: string;
  email: string;
  name: string;
  role: Role;
  underwriterCode: string | null;
}

export interface AdminStats {
  generatedAt: string;
  counts: { total: number; draft: number; processing: number; pendingReview: number; approved: number; rejected: number; urgentPending: number };
  byRecommendation: { APPROVE: number; REVIEW: number; REJECT: number; none: number };
  reviews: { confirmed: number; overridden: number; decided: number };
  perDay: { date: string; count: number }[];
}
export interface AdminUser {
  id: string;
  email: string;
  name: string;
  role: Role;
  underwriterCode: string | null;
  createdAt: string;
  applicationCount: number;
  reviewCount: number;
}

// The login token lives in localStorage (prototype level: readable by any script on the page).
const TOKEN_KEY = "omnirisk_token";
export const tokenStore = {
  get: (): string | null => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set: (t: string) => {
    try {
      localStorage.setItem(TOKEN_KEY, t);
    } catch {
      /* storage unavailable: the session then lasts until the page is reloaded */
    }
  },
  clear: () => {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* ignore */
    }
  },
};

// Called when the backend answers 401 to a request that carried a token (expired or invalid session).
let sessionExpiredHandler: (() => void) | null = null;
export function setSessionExpiredHandler(fn: (() => void) | null) {
  sessionExpiredHandler = fn;
}

// "network": the backend could not be reached at all (service down). "http": it answered with an error.
export class ApiError extends Error {
  constructor(
    public kind: "network" | "http",
    message: string,
    public status?: number,
    public code?: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = tokenStore.get();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let res: Response;
  try {
    res = await fetch(API_BASE + path, { ...init, headers });
  } catch {
    throw new ApiError("network", `Cannot reach the backend at ${API_BASE}.`);
  }
  const text = await res.text();
  let json: any = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }
  if (!res.ok) {
    const isLoginCall = path.startsWith("/api/auth/login") || path.startsWith("/api/auth/signup");
    if (res.status === 401 && token && !isLoginCall) {
      tokenStore.clear();
      sessionExpiredHandler?.();
    }
    throw new ApiError("http", json?.error?.message ?? `HTTP ${res.status}`, res.status, json?.error?.code);
  }
  return json as T;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ token: string; user: AuthUser }>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    }),
  signup: (name: string, email: string, password: string) =>
    request<{ token: string; user: AuthUser }>("/api/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password }),
    }),
  me: () => request<{ user: AuthUser }>("/api/auth/me"),
  stats: () => request<AdminStats>("/api/admin/stats"),
  users: () => request<{ users: AdminUser[] }>("/api/admin/users"),
  createUnderwriter: (name: string, email: string, password: string) =>
    request<{ user: AuthUser & { createdAt: string } }>("/api/admin/underwriters", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password }),
    }),
  createApplication: (body: CreateApplicationBody) =>
    request<{ id: string; status: string }>("/api/applications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  uploadFiles: (id: string, form: FormData) =>
    request<{ applicationId: string }>(`/api/applications/${id}/files`, { method: "POST", body: form }),
  assess: (id: string) => request<{ applicationId: string; status: string }>(`/api/applications/${id}/assess`, { method: "POST" }),
  getApplication: (id: string) => request<any>(`/api/applications/${id}`),
  listApplications: (status?: string) =>
    request<{ applications: any[] }>(`/api/applications${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  review: (id: string, body: { decision: "APPROVE" | "REJECT"; note?: string }) =>
    request<any>(`/api/applications/${id}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};
