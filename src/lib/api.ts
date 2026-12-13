import { createSupabaseBrowserClient, hasSupabaseConfig } from "@/lib/supabase/client";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";

function errorMessage(payload: unknown, statusCode: number): string {
  if (typeof payload === "object" && payload !== null && "detail" in payload) {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const messages = detail.flatMap((issue: unknown) => {
        if (typeof issue !== "object" || issue === null || !("msg" in issue)) return [];
        const message = (issue as { msg?: unknown }).msg;
        return typeof message === "string" ? [message] : [];
      });
      if (messages.length) return messages.join(" ");
    }
  }
  return `Request failed (${statusCode}).`;
}

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (hasSupabaseConfig()) {
    const { data, error } = await createSupabaseBrowserClient().auth.getSession();
    if (error) throw new Error("Could not read the Supabase session. Sign in again.");
    if (data.session?.access_token) {
      headers.set("Authorization", `Bearer ${data.session.access_token}`);
    }
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new Error(errorMessage(payload, response.status));
  return payload as T;
}
