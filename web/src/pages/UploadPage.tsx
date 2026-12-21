import { useEffect, useRef, useState, type FormEvent } from "react";
import { fetchTrainingJob, startTraining, uploadCsv, type UploadReport } from "../api";
import { Card } from "../dashboard/Card";

export function UploadPage({ onDataChanged }: { onDataChanged: () => void }) {
  const [report, setReport] = useState<UploadReport>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [training, setTraining] = useState("");
  const [job, setJob] = useState<string>();
  const [pollError, setPollError] = useState("");
  const lastUpload = useRef<{ body: string; key: string }>();
  useEffect(() => {
    if (!job || pollError) return;
    const ctrl = new AbortController();
    let timer: number | undefined;
    async function check(id: string) {
      try {
        const result = await fetchTrainingJob(id, ctrl.signal);
        if (ctrl.signal.aborted) return;
        if (result.status === "succeeded") {
          onDataChanged();
          setTraining("Training finished. Open Forecasts to see the current champion.");
        } else if (result.status === "failed") {
          setTraining("");
          setError(result.error ?? "Training failed.");
        } else {
          timer = window.setTimeout(() => void check(id), 1500);
          return;
        }
        setJob(undefined);
      } catch (err) {
        if (ctrl.signal.aborted) return;
        setPollError((err as Error).message);
      }
    }
    void check(job);
    return () => { ctrl.abort(); if (timer != null) window.clearTimeout(timer); };
  }, [job, pollError, onDataChanged]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setReport(undefined);
    setTraining("");
    try {
      const input = new FormData(event.currentTarget);
      const selected = input.getAll("files").filter((file): file is File => file instanceof File && file.size > 0);
      if (!selected.length) throw new Error("Choose at least one non-empty CSV file.");
      const files = await Promise.all(selected.map(async (file) => ({ name: file.name, text: await file.text() })));
      const body = JSON.stringify({ files });
      if (lastUpload.current?.body !== body) lastUpload.current = { body, key: crypto.randomUUID() };
      setReport(await uploadCsv(body, lastUpload.current.key));
      onDataChanged();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function train() {
    setBusy(true);
    setError("");
    try {
      const result = await startTraining();
      setJob(result.job_id);
      setTraining(result.job_id ? `Training queued as job ${result.job_id}.` : result.detail);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto grid max-w-4xl gap-4">
      <h1 className="text-2xl font-semibold">Upload planning data</h1>
      <Card id="csv-upload" title="Upload CSV files">
        <p className="mt-2 text-sm text-text-2">For a new workspace, upload stores.csv, suppliers.csv, skus.csv, sales.csv and inventory.csv together.</p>
        <p className="mt-2 text-sm text-text-2"><a href="/data/kairos-planning-sample.zip" download className="text-blue-deep underline">Download sample CSVs</a> and unzip them before uploading to a test workspace.</p>
        <form onSubmit={upload} className="mt-4 flex flex-wrap items-center gap-3">
          <label className="grid min-w-0 max-w-full gap-1 text-sm">Planning CSV files
            <input name="files" type="file" accept=".csv,text/csv" multiple required className="min-w-0 max-w-full" />
          </label>
          <button type="submit" disabled={busy || !!job} className="rounded-xl bg-blue-action px-4 py-2 text-white">{busy ? "Working…" : "Upload and validate"}</button>
        </form>
        {error && <p className="mt-3 text-red" role="alert">{error}</p>}
      </Card>
      {report && (
        <Card id="data-quality" title="Data quality">
          <ul className="mt-3 grid gap-3">
            {report.files.map((file) => <li key={file.source} className="rounded-xl bg-card-2 p-3">
              <p className="font-medium">{file.source} · {file.status}</p>
              <p className="text-sm text-text-2">{file.rows_loaded} loaded, {file.rows_quarantined} quarantined</p>
              {file.detail && <p className="text-sm text-text-2">{file.detail}</p>}
              {Object.entries(file.reasons).map(([reason, count]) => <p key={reason} className="text-sm">{reason.replaceAll("_", " ")} ({count})</p>)}
            </li>)}
          </ul>
          <p className="mt-4 text-sm">{report.quality.coverage.rows} sales rows across {report.quality.coverage.stores} stores and {report.quality.coverage.skus} SKUs.</p>
          {report.quality.ready_to_train ? (
            <button type="button" disabled={busy || !!job} onClick={train} className="mt-3 rounded-xl bg-blue-action px-4 py-2 text-white">Train forecast</button>
          ) : <p className="mt-2 text-sm text-text-2">Add sufficient valid sales history to train a forecast.</p>}
          {training && <p className="mt-3 text-sm" role="status">{training}</p>}
          {pollError && <div className="mt-3 text-sm">
            <p className="text-red" role="alert">Could not check training status. {pollError}</p>
            <button type="button" className="text-blue underline" onClick={() => setPollError("")}>Retry training status</button>
          </div>}
        </Card>
      )}
    </div>
  );
}
