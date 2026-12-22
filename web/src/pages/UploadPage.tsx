import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, fetchTrainingJob, startTraining, uploadCsv, type UploadReport, type WorkspaceStatus } from "../api";
import { Card } from "../dashboard/Card";

const PRIMARY = "rounded-xl bg-blue-action px-4 py-2 font-medium text-white disabled:opacity-60";
const UPLOAD_LIMIT = 4_000_000;

export function UploadPage({ status, onDataChanged, onPublished }: {
  status?: WorkspaceStatus;
  onDataChanged: () => void;
  onPublished: () => void;
}) {
  const [report, setReport] = useState<UploadReport>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [training, setTraining] = useState("");
  const [job, setJob] = useState<string>(() => {
    const run = status?.job;
    return run?.status === "queued" || run?.status === "running" ? run.id : "";
  });
  const [pollError, setPollError] = useState("");
  const lastUpload = useRef<{ body: string; key: string }>();
  const trainKey = useRef<string>();
  const personal = !!status;
  const quality = report?.quality ?? status?.quality;
  const priorFailure = status?.job?.status === "failed" ? status.job.error : "";
  const [showPriorFailure, setShowPriorFailure] = useState(true);
  useEffect(() => {
    if (!job || pollError) return;
    const ctrl = new AbortController();
    let timer: number | undefined;
    async function check(id: string) {
      try {
        const result = await fetchTrainingJob(id, ctrl.signal);
        if (ctrl.signal.aborted) return;
        if (result.status === "succeeded") {
          setTraining(personal ? "Forecast published." : "Training finished. Forecasts show the current champion.");
          onPublished();
        } else if (result.status === "failed") {
          setTraining("");
          setError(result.error ?? "Training failed.");
        } else {
          setTraining("Generating forecasts. This can take a few minutes.");
          timer = window.setTimeout(() => void check(id), 2000);
          return;
        }
        setJob("");
      } catch (err) {
        if (ctrl.signal.aborted) return;
        if (err instanceof ApiError && err.status === 404) {
          setJob("");
          setTraining("");
          setError("This training job is no longer available. Your uploads are saved. You can generate a forecast again.");
          return;
        }
        setPollError((err as Error).message);
      }
    }
    void check(job);
    return () => { ctrl.abort(); if (timer != null) window.clearTimeout(timer); };
  }, [job, pollError, personal, onPublished]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || job) return;
    setBusy(true);
    setError("");
    setShowPriorFailure(false);
    setTraining("");
    try {
      const input = new FormData(event.currentTarget);
      const selected = input.getAll("files").filter((file): file is File => file instanceof File && file.size > 0);
      if (!selected.length) throw new Error("Choose at least one non-empty CSV file.");
      if (selected.length > 12) throw new Error("Choose up to 12 CSV files per upload.");
      if (selected.reduce((size, file) => size + file.size, 0) > UPLOAD_LIMIT) {
        throw new Error("Upload up to 4 MB at a time. Split large files into batches.");
      }
      const files = await Promise.all(selected.map(async (file) => ({ name: file.name, text: await file.text() })));
      const body = JSON.stringify({ files });
      if (new TextEncoder().encode(body).length > UPLOAD_LIMIT) {
        throw new Error("Upload up to 4 MB at a time. Split large files into batches.");
      }
      if (lastUpload.current?.body !== body) lastUpload.current = { body, key: crypto.randomUUID() };
      setReport(await uploadCsv(body, lastUpload.current.key));
      trainKey.current = undefined;
      onDataChanged();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function train() {
    if (busy || job) return;
    setBusy(true);
    setError("");
    setShowPriorFailure(false);
    trainKey.current ??= crypto.randomUUID();
    try {
      const result = await startTraining(trainKey.current);
      trainKey.current = undefined;
      setJob(result.job_id ?? "");
      setTraining(result.job_id ? "Generating forecasts. This can take a few minutes." : result.detail);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto grid max-w-4xl gap-5 pb-8">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Upload planning data</h1>
        <p className="mt-2 max-w-xl text-text-2">Bring daily sales and product, store, and supplier records. Add an inventory snapshot to get reorder recommendations.</p>
      </div>
      <Card id="csv-upload" title="Upload CSV files">
        <p className="mt-2 text-sm text-text-2">Use stores.csv, suppliers.csv, skus.csv, sales.csv and inventory.csv. Upload related files together, or load stores, suppliers, and SKUs before sales and inventory. You can upload up to 4 MB at a time.</p>
        <p className="mt-2 text-sm text-text-2"><a href="/data/kairos-planning-sample.zip" download className="text-blue-deep underline">Download sample CSVs</a> and unzip them before uploading to a test workspace.</p>
        {status?.templates && <details className="mt-3 text-sm text-text-2">
          <summary className="cursor-pointer font-medium text-text">Download CSV headers</summary>
          <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-2">
            {Object.entries(status.templates).map(([name, columns]) => <li key={name}>
              <a className="text-blue-deep underline" href={`data:text/csv;charset=utf-8,${encodeURIComponent(columns.join(",") + "\n")}`} download={name}>{name}</a>
            </li>)}
          </ul>
          <p className="mt-2">Use YYYY-MM-DD dates. Include zero-sale days and mark stockouts in your sales file.</p>
        </details>}
        <form onSubmit={upload} className="mt-5 flex flex-wrap items-end gap-3">
          <label className="grid min-w-0 max-w-full gap-2 text-sm">Planning CSV files
            <input name="files" type="file" accept=".csv,text/csv" multiple required disabled={busy || !!job} className="min-w-0 max-w-full rounded-xl border border-line-2 p-2" />
          </label>
          <button type="submit" disabled={busy || !!job} className={PRIMARY}>Upload and validate</button>
        </form>
        {error && <p className="mt-3 text-sm text-red" role="alert">{error}</p>}
        {showPriorFailure && priorFailure && <p className="mt-3 text-sm text-red" role="alert">{priorFailure}</p>}
      </Card>
      {(report || (quality && quality.coverage.rows > 0)) && (
        <Card id="data-quality" title="Data quality">
          {report && <ul className="mt-3 grid gap-3">
            {report.files.map((file) => <li key={file.source} className="rounded-xl bg-card-2 p-3">
              <p className="font-medium">{file.source} · {file.status}</p>
              <p className="text-sm text-text-2">{file.rows_loaded} loaded, {file.rows_quarantined} quarantined</p>
              {file.detail && <p className="text-sm text-text-2">{file.detail}</p>}
              {Object.entries(file.reasons).map(([reason, count]) => <p key={reason} className="text-sm">{reason.replaceAll("_", " ")} ({count})</p>)}
            </li>)}
          </ul>}
          {quality && <p className="mt-4 text-sm">
            {quality.coverage.rows.toLocaleString()} sales rows across {quality.coverage.stores} stores and {quality.coverage.skus} SKUs.
            {!!quality.quarantine_rows && ` ${quality.quarantine_rows.toLocaleString()} rows quarantined in this workspace.`}
          </p>}
        </Card>
      )}
      {(quality || job) && <Card id="generate-forecast" title="Generate forecast">
        {quality?.ready_to_train ? <>
          <p className="mt-2 text-sm text-text-2">Your valid sales history is ready for backtesting. Kairos publishes the forecast once it passes the model checks.</p>
          <button type="button" disabled={busy || !!job} onClick={() => void train()} className={`mt-4 ${PRIMARY}`}>{personal ? "Generate forecast" : "Train forecast"}</button>
        </> : <ul className="mt-2 space-y-1 text-sm text-text-2">
          {(quality?.train_blockers ?? ["Add sufficient valid sales history to train a forecast."]).map((detail) => <li key={detail}>{detail}</li>)}
        </ul>}
        {training && <p className="mt-3 text-sm" role="status">{training}</p>}
        {pollError && <div className="mt-3 text-sm">
          <p className="text-red" role="alert">Could not check training status. {pollError}</p>
          <button type="button" className="text-blue-deep underline" onClick={() => setPollError("")}>Retry training status</button>
        </div>}
      </Card>}
    </div>
  );
}
