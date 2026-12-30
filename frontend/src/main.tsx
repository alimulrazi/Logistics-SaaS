import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { logout, refreshSession, setSignedOutHandler } from "./api";
import { Dashboard } from "./Dashboard";
import { Login } from "./Login";
import "./styles.css";
import type { Session } from "./types";

function App() {
  // undefined = still checking the refresh cookie, null = signed out
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [error, setError] = useState("");

  useEffect(() => {
    setSignedOutHandler(() => setSession(null));
    refreshSession().then(setSession).catch(() => setSession(null));
  }, []);

  async function signOut() {
    // Stay signed in if the server could not revoke the cookie, so the user is not misled.
    try { await logout(); setError(""); setSession(null); }
    catch { setError("Sign out failed. Check your connection and try again."); }
  }

  if (session === undefined) return <main><p>Loading…</p></main>;
  if (!session) return <Login onLogin={setSession} />;
  return (
    <>
      {error && <p role="alert" className="error">{error}</p>}
      <Dashboard session={session} onLogout={signOut} />
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
