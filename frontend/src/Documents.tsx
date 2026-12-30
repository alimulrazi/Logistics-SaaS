import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api, ApiError } from "./api";
import type { DeliveryNote, Doc, Issue } from "./types";

const FIELDS = ["delivery_note_number", "job_reference", "customer_name", "delivery_address",
  "delivery_date", "total_weight_kg", "received_by"] as const;

interface Props { canWrite: boolean; onChanged: () => Promise<void>; onError: (e: unknown) => void }

export function Documents({ canWrite, onChanged, onError }: Props) {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api<Doc[]>("/documents").then(setDocs).catch(onError), [onError]);
  useEffect(() => { void load(); }, [load]);

  async function upload(e: ChangeEvent<HTMLInputElement>) {
    const input = e.target;
    const file = input.files?.[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    setBusy(true);
    try { await api("/documents", { method: "POST", body }); await load(); }
    catch (err) { onError(err); }
    finally { setBusy(false); input.value = ""; }
  }

  const reviewed = async () => { await Promise.all([load(), onChanged()]); };

  return (
    <section className="card">
      <h2>Delivery documents</h2>
      {canWrite && <label>Upload PDF, image or text<input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt" onChange={upload} disabled={busy} /></label>}
      {busy && <p>Extracting…</p>}
      {docs.map((doc) => (
        <article key={doc.id} className="doc">
          <h3>{doc.filename} <span className={`badge ${doc.status}`}>{doc.status.replace("_", " ").toLowerCase()}</span></h3>
          <small>Extracted by: {doc.extractor}</small>
          <ul>{doc.issues.map((i: Issue, n) => <li key={n} className={i.severity}>{i.severity}: {i.field.replaceAll("_", " ")} – {i.message}</li>)}</ul>
          {canWrite && (doc.status === "NEEDS_REVIEW" || doc.status === "FAILED") &&
            <Review doc={doc} onDone={reviewed} />}
        </article>
      ))}
    </section>
  );
}

/** The human approval step: every value is editable and nothing is saved until approved. */
function Review({ doc, onDone }: { doc: Doc; onDone: () => Promise<void> }) {
  const [message, setMessage] = useState("");
  const [issues, setIssues] = useState<Issue[]>([]);

  async function send(path: string, body: unknown) {
    setMessage(""); setIssues([]);
    try { await api(`/documents/${doc.id}/${path}`, { method: "POST", body }); await onDone(); }
    catch (err) {
      setMessage((err as Error).message);
      if (err instanceof ApiError) setIssues((err.detail as { issues?: Issue[] })?.issues ?? []);
    }
  }

  function approve(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = (k: string) => String(form.get(k) ?? "").trim() || null;
    const weight = text("total_weight_kg");
    const data = {
      ...Object.fromEntries(FIELDS.map((f) => [f, text(f)])),
      total_weight_kg: weight === null ? null : Number(weight),
      signature_present: form.has("signature_present"),
      confidence: doc.extracted?.confidence ?? "low",
    } as DeliveryNote;
    void send("approve", { data, accept_warnings: form.has("accept_warnings"), complete_job: form.has("complete_job") });
  }

  return (
    <form className="grid" onSubmit={approve}>
      {FIELDS.map((f) => (
        <label key={f}>{f.replaceAll("_", " ")}
          <input name={f} type={f === "total_weight_kg" ? "number" : "text"} step="any" defaultValue={doc.extracted?.[f] ?? ""} />
        </label>
      ))}
      <label className="inline"><input type="checkbox" name="signature_present" defaultChecked={!!doc.extracted?.signature_present} />Signed</label>
      <label className="inline"><input type="checkbox" name="accept_warnings" />I have checked the warnings</label>
      <label className="inline"><input type="checkbox" name="complete_job" />Also mark job completed</label>
      {message && <div role="alert" className="error wide">{message}
        <ul>{issues.map((i, n) => <li key={n}>{i.field.replaceAll("_", " ")}: {i.message}</li>)}</ul></div>}
      <div className="row">
        <button>Approve</button>
        <button type="button" className="secondary" onClick={() => {
          const note = window.prompt("Why are you rejecting this document?");
          if (note) void send("reject", { note });
        }}>Reject</button>
      </div>
    </form>
  );
}
