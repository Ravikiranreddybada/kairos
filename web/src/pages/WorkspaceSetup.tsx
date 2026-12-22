import { useRef, useState, type FormEvent } from "react";
import { createWorkspace, type Session } from "../api";
import { LogoMark } from "../shell/Logo";
import { hrefFor } from "../shell/router";

export function WorkspaceSetup({ onCreated, onSignOut, sampleAvailable, authError }: {
  onCreated: (user: Session) => void;
  authError: string;
  onSignOut: () => void;
  sampleAvailable?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const attempt = useRef<{ name: string; key: string }>();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = String(new FormData(event.currentTarget).get("name") ?? "").trim();
    if (!name || busy) return;
    if (attempt.current?.name !== name) attempt.current = { name, key: crypto.randomUUID() };
    setError("");
    setBusy(true);
    try {
      onCreated(await createWorkspace(name, attempt.current.key));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="h-full overflow-y-auto bg-frame px-5 text-text sm:px-10">
      <div className="mx-auto max-w-5xl">
        <header className="flex items-center justify-between border-b border-line-2 py-5">
          <a href="/" className="flex items-center gap-3 text-lg font-semibold"><LogoMark size={36} /> Kairos</a>
          <button type="button" onClick={onSignOut} className="text-sm text-blue-deep underline">Sign out</button>
        </header>
        <div className="grid items-start gap-10 py-12 md:grid-cols-[minmax(0,1fr)_16rem] md:py-20">
          <section className="max-w-xl">
            <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">Create your workspace</h1>
            <p className="mt-4 text-text-2">Use your organization or team name. Your workspace starts empty and holds the sales history you upload.</p>
            <form onSubmit={submit} className="mt-8 grid gap-4">
              <label className="grid gap-2 text-sm font-medium">Workspace name
                <input name="name" required maxLength={80} placeholder="e.g. Northwind Retail" className="rounded-xl border border-line-2 bg-card px-4 py-3" />
              </label>
              {(error || authError) && <p role="alert" className="text-sm text-red">{error || authError}</p>}
              <button type="submit" disabled={busy} className="w-fit rounded-xl bg-blue-action px-5 py-3 font-medium text-white disabled:opacity-60">
                {busy ? "Creating workspace…" : "Create workspace"}
              </button>
            </form>
          </section>
          <aside className="border-t border-line-2 pt-5 text-sm text-text-2 md:border-l md:border-t-0 md:pl-6 md:pt-0">
            <h2 className="font-semibold text-text">Your first forecast</h2>
            <ol className="mt-3 list-decimal space-y-2 pl-4">
              <li>Create your workspace</li>
              <li>Upload and review your CSVs</li>
              <li>Generate forecasts</li>
            </ol>
            {sampleAvailable && <a href={hrefFor("sample")} className="mt-5 inline-block text-blue-deep underline">Explore sample data</a>}
          </aside>
        </div>
      </div>
    </main>
  );
}
