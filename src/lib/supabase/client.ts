import { createBrowserClient } from "@supabase/ssr";

export function isLocalDevelopmentMode(): boolean {
  return process.env.NODE_ENV !== "production" &&
    process.env.NEXT_PUBLIC_PROOFTRAIL_STORAGE_MODE?.trim() === "local-development";
}

export function hasSupabaseConfig(): boolean {
  return Boolean(
    process.env.NEXT_PUBLIC_SUPABASE_URL?.trim() &&
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY?.trim(),
  );
}

export function isSupabaseAuthEnabled(): boolean {
  return hasSupabaseConfig() && !isLocalDevelopmentMode();
}

export function createSupabaseBrowserClient() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim();
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY?.trim();
  if (!url || !key) {
    throw new Error("Set the public Supabase URL and publishable key to enable sign-in.");
  }
  return createBrowserClient(url, key);
}
