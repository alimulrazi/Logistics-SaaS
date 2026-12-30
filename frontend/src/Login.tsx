import { useState, type FormEvent } from "react";
import { login } from "./api";
import type { Session } from "./types";

export function Login({ onLogin }: { onLogin: (s: Session) => void }) {
  const [error, setError] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    try {
      const body = Object.fromEntries(new FormData(e.currentTarget));
      onLogin(await login(body));
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <main className="login">
      <h1>Logistics sign in</h1>
      <form onSubmit={submit} className="card stack">
        <label>Company<input name="tenant" defaultValue="acme" required /></label>
        <label>Email<input name="email" type="email" defaultValue="dispatcher@acme.test" required /></label>
        <label>Password<input name="password" type="password" required /></label>
        {error && <p role="alert" className="error">{error}</p>}
        <button>Sign in</button>
      </form>
    </main>
  );
}
