"use client";

import Link from "next/link";
import { Suspense } from "react";
import { FormEvent, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { createSupabaseBrowserClient, isSupabaseAuthEnabled, isLocalDevelopmentMode } from "@/lib/supabase/client";

export default function LoginPage() {
  return (
    <Suspense fallback={<main className="auth-page"><p className="auth-copy">Loading account access…</p></main>}>
      <LoginContent />
    </Suspense>
  );
}

function LoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [signUp, setSignUp] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const configured = isSupabaseAuthEnabled();
  const localDevelopment = isLocalDevelopmentMode();
  const requestedPath = searchParams.get("next");
  const destination = requestedPath?.startsWith("/") && !requestedPath.startsWith("//") ? requestedPath : "/";

  useEffect(() => {
    if (!configured) return;
    let current = true;
    createSupabaseBrowserClient().auth.getUser().then(({ data }) => {
      if (current && data.user) router.replace(destination);
    });
    return () => { current = false; };
  }, [configured, destination, router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!configured) return;
    setError("");
    setMessage("");
    setWorking(true);
    const values = new FormData(event.currentTarget);
    const email = String(values.get("email") ?? "").trim();
    const password = String(values.get("password") ?? "");
    const client = createSupabaseBrowserClient();
    try {
      if (signUp) {
        const callbackUrl = new URL("/auth/callback", window.location.origin);
        if (destination !== "/") callbackUrl.searchParams.set("next", destination);
        const { data, error: authError } = await client.auth.signUp({
          email,
          password,
          options: { emailRedirectTo: callbackUrl.toString() },
        });
        if (authError) throw authError;
        if (data.session) router.replace(destination);
        else setMessage("Check your email to confirm the account, then sign in.");
      } else {
        const { error: authError } = await client.auth.signInWithPassword({ email, password });
        if (authError) throw authError;
        router.replace(destination);
      }
    } catch (authError) {
      setError(authError instanceof Error ? authError.message : "Supabase sign-in failed.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <main className="auth-page">
      <header className="topbar auth-topbar">
        <Link className="brand" href="/"><span className="brand-mark">P</span><span>ProofTrail</span></Link>
        <div className="topbar-meta"><Link className="docs-link" href="/research">Public research</Link><Link className="docs-link" href="/">Back to workspace</Link></div>
      </header>
      <section className="auth-panel">
        <p className="eyebrow">PROOFTRAIL ACCOUNT</p>
        <h1>{signUp ? "Create your account." : "Welcome back."}</h1>
        <p className="auth-copy">Sign in to keep your cases and source documents private to your account.</p>
        {!configured ? (
          <div className="alert" role="status">
            <strong>{localDevelopment ? "Account sign-in is disabled in local-development mode." : "Supabase is not configured."}</strong>
            <span>{localDevelopment ? "Local cases use this machine's storage and do not need Supabase authentication." : "Set the public URL and publishable key in `.env` to enable account access."}</span>
          </div>
        ) : (
          <form className="auth-form" onSubmit={submit}>
            <label htmlFor="email">Email</label>
            <input id="email" name="email" type="email" autoComplete="email" required />
            <label htmlFor="password">Password</label>
            <input id="password" name="password" type="password" autoComplete={signUp ? "new-password" : "current-password"} minLength={8} required />
            {error && <p className="auth-error" role="alert">{error}</p>}
            {message && <p className="auth-message" role="status">{message}</p>}
            {searchParams.get("auth") === "callback" && <p className="auth-error" role="alert">The email confirmation link could not be completed. Request a new link and try again.</p>}
            <button className="button button-dark button-full" type="submit" disabled={working}>{working ? "Please wait…" : signUp ? "Create account" : "Sign in"}</button>
          </form>
        )}
        {configured && <button className="auth-switch" type="button" onClick={() => { setSignUp((value) => !value); setError(""); setMessage(""); }}>{signUp ? "Already have an account? Sign in" : "New to ProofTrail? Create an account"}</button>}
      </section>
      <p className="auth-footnote">Accounts are managed by your configured Supabase project.</p>
    </main>
  );
}
