import { useEffect, useState, type FormEvent, type InputHTMLAttributes } from "react";
import { fetchSession, signIn, signInFromAccount, type Session } from "../api";
import { resetPassword, sendResetCode, signInWithEmail, signInWithGoogle, signUpWithEmail } from "../auth";
import { useLoad } from "./useLoad";
import { Card } from "../dashboard/Card";

type Mode = "signin" | "signup" | "forgot" | "reset";

const TEXT: Record<Mode, { title: string; action: string }> = {
  signin: { title: "Sign in to Kairos", action: "Sign in" },
  signup: { title: "Create your Kairos account", action: "Create account" },
  forgot: { title: "Reset your password", action: "Email me a code" },
  reset: { title: "Choose a new password", action: "Save new password" },
};

const INPUT = "rounded-xl border border-line-2 bg-card px-3 py-2";
const PRIMARY = "rounded-xl bg-blue-action px-4 py-2 font-medium text-white disabled:opacity-60";
const LINK = "text-blue-deep underline";

function Field({ label, ...input }: { label: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="grid gap-1 text-sm">{label}
      <input required className={INPUT} {...input} />
    </label>
  );
}

export function SignIn({ onSignIn }: { onSignIn: (session: Session) => void }) {
  const workspace = useLoad(fetchSession, []);
  const account = workspace.data?.account;
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  // Google reports a failed attempt in the query string.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("error")) setError("Google sign-in did not finish. Try again.");
  }, []);

  function show(next: Mode) {
    setMode(next);
    setError("");
    setNotice("");
  }

  async function run(task: () => Promise<void>) {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      await task();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function enter() {
    const session = await signInFromAccount();
    if (!session) throw new Error("Your browser did not keep the session. Allow cookies for this site and try again.");
    onSignIn(session);
  }

  function submitAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name) ?? "");
    void run(async () => {
      if (mode === "signup") {
        await signUpWithEmail(value("name").trim(), email, value("password"));
        await enter();
      } else if (mode === "signin") {
        await signInWithEmail(email, value("password"));
        await enter();
      } else if (mode === "forgot") {
        await sendResetCode(email);
        setMode("reset");
        setNotice("If that email has an account, a code is on its way.");
      } else {
        await resetPassword(email, value("code").trim(), value("password"));
        setMode("signin");
        setNotice("Password changed. Sign in with the new one.");
      }
    });
  }

  function submitKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    void run(async () => onSignIn(await signIn(String(form.get("credential")), form.get("kind") === "oidc")));
  }

  return (
    <div className="mx-auto my-8 max-w-lg">
      <h1 className="mb-4 text-2xl font-semibold">{TEXT[mode].title}</h1>
      <p className="mb-4 text-sm text-text-2">Public accounts have read access. Ask your workspace administrator for planner, approver or upload permissions.</p>
      <Card id="account" title="Your account">
        {(mode === "signin" || mode === "signup") && (
          <>
            <button type="button" disabled={busy} onClick={() => void run(signInWithGoogle)} className="mt-4 w-full rounded-xl border border-line-2 bg-card px-4 py-2 font-medium hover:bg-chip disabled:opacity-60">
              Continue with Google
            </button>
            <p className="my-3 text-center text-xs text-text-2">or use your email</p>
          </>
        )}
        <form key={mode} onSubmit={submitAccount} className="mt-3 grid gap-4">
          {mode === "signup" && <Field label="Name" name="name" autoComplete="name" />}
          <Field label="Email" name="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          {mode === "reset" && <Field label="Code from the email" name="code" inputMode="numeric" autoComplete="one-time-code" />}
          {mode !== "forgot" && (
            <Field label={mode === "reset" ? "New password" : "Password"} name="password" type="password" minLength={mode === "signin" ? undefined : 8} autoComplete={mode === "signin" ? "current-password" : "new-password"} />
          )}
          {error && <p role="alert" className="text-sm text-red">{error}</p>}
          {notice && <p role="status" className="text-sm text-text-2">{notice}</p>}
          <button type="submit" disabled={busy} className={PRIMARY}>{busy ? "Please wait…" : TEXT[mode].action}</button>
        </form>
        <div className="mt-4 flex flex-wrap justify-between gap-3 text-sm">
          {mode === "signin" ? (
            <>
              <button type="button" onClick={() => show("signup")} className={LINK}>Create account</button>
              <button type="button" onClick={() => show("forgot")} className={LINK}>Forgot password?</button>
            </>
          ) : (
            <button type="button" onClick={() => show("signin")} className={LINK}>Back to sign in</button>
          )}
        </div>
      </Card>
      <details className="mt-4 text-sm">
        <summary className="cursor-pointer text-text-2">Use a workspace key or access token</summary>
        <Card id="workspace-credentials" title="Workspace credentials">
          <form onSubmit={submitKey} className="mt-4 grid gap-4">
            <label className="grid gap-1 text-sm">Credential type
              <select name="kind" className={INPUT}>
                <option value="key">Planner or approver API key</option>
                <option value="oidc">Workspace OIDC access token</option>
              </select>
            </label>
            <Field label="Credential" name="credential" type="password" autoComplete="off" />
            <button type="submit" disabled={busy} className={PRIMARY}>Sign in with key</button>
          </form>
          {(account?.signup || account?.reset) && (
            <div className="mt-4 flex gap-4">
              {account.signup && <a href={account.signup} className={LINK}>Create workspace account</a>}
              {account.reset && <a href={account.reset} className={LINK}>Reset workspace password</a>}
            </div>
          )}
        </Card>
      </details>
    </div>
  );
}
