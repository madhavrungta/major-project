"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { apiRequest } from "@/lib/api";
import type { Health } from "@/lib/prooftrail-types";
import { createSupabaseBrowserClient, hasSupabaseConfig } from "@/lib/supabase/client";

export type WorkspaceAccess = {
  health: Health | null;
  email: string;
  ready: boolean;
  error: string;
  connected: boolean;
  markConnected: () => void;
};

export function useWorkspaceAccess(): WorkspaceAccess {
  const router = useRouter();
  const pathname = usePathname();
  const [health, setHealth] = useState<Health | null>(null);
  const [email, setEmail] = useState("");
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let current = true;
    async function initialize() {
      try {
        const result = await apiRequest<Health>("/health");
        if (result.status !== "ok") throw new Error(result.configuration_error ?? "The API is not configured.");
        if (current) setHealth(result);
        if (result.storage_mode === "supabase") {
          if (!hasSupabaseConfig()) throw new Error("Set the public Supabase URL and publishable key in .env.");
          const { data, error: authError } = await createSupabaseBrowserClient().auth.getUser();
          if (authError || !data.user) {
            router.replace(`/login?next=${encodeURIComponent(pathname)}`);
            return;
          }
          if (current) setEmail(data.user.email ?? "");
        }
        if (current) setReady(true);
      } catch (initializationError) {
        if (current) {
          setError(initializationError instanceof Error ? initializationError.message : "The workspace could not be initialized.");
          setReady(true);
        }
      }
    }
    void initialize();
    return () => { current = false; };
  }, [pathname, router]);

  const markConnected = useCallback(() => setConnected(health?.storage_mode === "supabase"), [health]);

  return {
    health,
    email,
    ready,
    error,
    connected,
    markConnected,
  };
}

export function WorkspaceHeader({ access }: { access: WorkspaceAccess }) {
  const router = useRouter();
  const mode = access.health?.storage_mode ?? "local-development";

  async function signOut() {
    try {
      await createSupabaseBrowserClient().auth.signOut();
      router.replace("/login");
    } catch {
      router.refresh();
    }
  }

  return (
    <header className="topbar">
      <Link className="brand" href="/" aria-label="ProofTrail home">
        <span className="brand-mark" aria-hidden="true">P</span><span>ProofTrail</span>
      </Link>
      <div className="topbar-meta">
        <span className={`local-indicator ${access.connected ? "is-connected" : "is-disconnected"}`} role="status">
          <span aria-hidden="true" />{access.connected ? `Supabase connected${access.email ? ` · ${access.email}` : ""}` : !access.health ? access.error ? "Workspace unavailable" : "Checking workspace" : mode === "supabase" ? "Supabase · awaiting case check" : "Local workspace"}
        </span>
        {mode === "supabase" && <button className="signout-button" type="button" onClick={() => void signOut()}>Sign out</button>}
        <Link className="docs-link" href="/research">Public research</Link>
        <a className="docs-link" href="http://localhost:8000/docs" target="_blank" rel="noreferrer">API docs</a>
      </div>
    </header>
  );
}

export function WorkspaceNotice({ mode }: { mode: "local-development" | "supabase" }) {
  if (mode !== "local-development") return null;
  return (
    <aside className="environment-banner" role="status">
      <span><strong>Local development storage</strong><span>Case records and files are currently stored on this machine.</span></span>
      <a href="https://supabase.com/dashboard" target="_blank" rel="noreferrer">Connect Supabase</a>
    </aside>
  );
}

export function WorkspaceFooter({ mode }: { mode: "local-development" | "supabase" }) {
  return <footer className="footer"><span>ProofTrail</span><span>Keep every claim close to its source.</span><span>{mode === "supabase" ? "Private workspace · India" : "Local workspace · India"}</span></footer>;
}
