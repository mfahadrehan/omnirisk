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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API_BASE + path, init);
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
    throw new ApiError("http", json?.error?.message ?? `HTTP ${res.status}`, res.status, json?.error?.code);
  }
  return json as T;
}

export const api = {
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
