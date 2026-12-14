import { useState, type FormEvent } from "react";
import { fetchSession, signIn, type Session } from "../api";
import { useLoad } from "./useLoad";
import { Card } from "../dashboard/Card";

export function SignIn({ onSignIn }: { onSignIn: (session: Session) => void }) {
  const workspace = useLoad(fetchSession, []);
  const account = workspace.data?.account;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      onSignIn(await signIn(String(form.get("credential")), form.get("kind") === "oidc"));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="mx-auto my-8 max-w-lg">
      <h1 className="mb-4 text-2xl font-semibold">Sign in to Kairos</h1>
      <Card id="workspace-credentials" title="Workspace credentials">
        <form onSubmit={submit} className="mt-4 grid gap-4">
          <label className="grid gap-1 text-sm">Credential type
            <select name="kind" className="rounded-xl border border-line-2 bg-card px-3 py-2">
              <option value="key">Planner or approver API key</option>
              <option value="oidc">Workspace OIDC access token</option>
            </select>
          </label>
          <label className="grid gap-1 text-sm">Credential
            <input name="credential" type="password" required autoComplete="off" className="rounded-xl border border-line-2 px-3 py-2" />
          </label>
          {error && <p role="alert" className="text-sm text-red">{error}</p>}
          <button type="submit" disabled={busy} className="rounded-xl bg-blue-action px-4 py-2 font-medium text-white">
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
        {(account?.signup || account?.reset) && (
          <div className="mt-4 flex gap-4 text-sm">
            {account.signup && <a href={account.signup} className="text-blue-deep underline">Create account</a>}
            {account.reset && <a href={account.reset} className="text-blue-deep underline">Reset password</a>}
          </div>
        )}
      </Card>
    </div>
  );
}
