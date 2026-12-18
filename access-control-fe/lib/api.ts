export type User = { user_id: string; display_name: string; tenant_id: string; department: string; roles: string[] };
export type Candidate = {
  document_id: string;
  title: string;
  score: number | null;
  decision: "allowed" | "denied";
  reason: string;
  classification: string;
  department: string;
  excerpt?: string | null;
  page?: number | null;
};
export type AuditEvent = { timestamp: string; allowed_document_ids: string[]; denied_document_ids: string[] };
export type AskResult = { answer: string; sources: string[]; candidates: Candidate[]; denied_count?: number; audit_event: AuditEvent };
export type LoginResult = { token: string; user: User };
export type Health = { status: string; documents: number; users: number; database: string };
export type AuthOptions = { demo_login: boolean; password_login: boolean };

export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(/\/+$/, "");

/** Error carrying the HTTP status and the backend's own message when there is one. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export function detailOf(body: unknown): string | null {
  if (!body || typeof body !== "object" || !("detail" in body)) return null;
  const detail = (body as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: unknown };
    if (typeof first?.msg === "string") return first.msg;
  }
  return null;
}

export async function request<T>(path: string, init: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError("NETWORK", 0);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(detailOf(body) ?? response.statusText, response.status);
  return body as T;
}

export const api = {
  health: () => request<Health>("/health"),
  users: () => request<User[]>("/users"),
  authOptions: () => request<AuthOptions>("/auth/options"),
  login: (userId: string) => request<LoginResult>("/auth/demo-login", { method: "POST", body: JSON.stringify({ user_id: userId }) }),
  passwordLogin: (userId: string, password: string) =>
    request<LoginResult>("/auth/login", { method: "POST", body: JSON.stringify({ user_id: userId, password }) }),
  ask: (token: string, question: string) => request<AskResult>("/ask", { method: "POST", body: JSON.stringify({ question }) }, token),
};
