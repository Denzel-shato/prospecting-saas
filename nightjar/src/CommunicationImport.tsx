import { useState } from "react";
import { connected, rowsOf, type State, type Action } from "./store";

const header = ["batch_id","domain","contact.email","draft.subject","draft.body","quality_score","status"];
function parseCsv(raw: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [], field = "", quoted = false, closed = false;
  raw = raw.replace(/^\uFEFF/, "");
  const push = () => { row.push(field); field = ""; closed = false; };
  const end = () => { push(); if (row.some(Boolean)) rows.push(row); row = []; };
  for (let i = 0; i < raw.length; i++) {
    const c = raw[i];
    if (quoted) {
      if (c === '"' && raw[i+1] === '"') { field += '"'; i++; }
      else if (c === '"') { quoted = false; closed = true; }
      else field += c;
    } else if (c === ",") push();
    else if (c === "\r" || c === "\n") { if (c === "\r" && raw[i+1] === "\n") i++; end(); }
    else if (closed) throw Error("Unexpected character after quoted field.");
    else if (c === '"' && !field) quoted = true;
    else if (c === '"') throw Error("Unexpected quote.");
    else field += c;
  }
  if (quoted) throw Error("Unclosed quoted field.");
  if (field || row.length || closed) end();
  return rows;
}
type Entry = { batch_id: string; domain: string; email: string; draft: { subject: string; body: string }; score: number; status: string };
function reconcile(entries: Entry[], report: string, scope: {batch_ids:string[];domains:string[]} | null): string | null {
  if (!scope) return "No Stage 3 selection was recorded in this browser. Copy or download the Communication prompt from Prompt Studio, then regenerate the files.";
  const match = report.match(/<!--\s*PROSPECTR_MANIFEST\s*\r?\n([\s\S]*?)\r?\n-->/i);
  if (!match) return "The review report is missing its reconciliation manifest. Regenerate it with the current Stage 3 prompt.";
  const fields: Record<string,string> = {};
  for (const line of match[1].split(/\r?\n/)) {
    const split = line.indexOf("=");
    if (split > 0) fields[line.slice(0,split).trim()] = line.slice(split+1).trim();
  }
  const batchIds = [...new Set(entries.map(e => e.batch_id))].sort().join(",");
  const domains = entries.map(e => e.domain).sort().join(";");
  const scopeBatchIds = [...scope.batch_ids].sort().join(",");
  const scopeDomains = [...scope.domains].sort().join(";");
  if (batchIds !== scopeBatchIds || domains !== scopeDomains) {
    return "The CSV is incomplete or contains prospects outside the exact Stage 3 selection. No drafts were imported.";
  }
  const ready = entries.filter(e => e.status === "ready").length;
  const held = entries.length - ready;
  if (fields.batch_ids !== batchIds ||
      fields.csv_rows !== String(entries.length) ||
      fields.ready_rows !== String(ready) ||
      fields.hold_rows !== String(held) ||
      fields.domains !== domains) {
    return "The communication report does not match this CSV (batch IDs, prospect domains or row counts differ). No drafts were imported.";
  }
  return null;
}

function inspect(raw: string): Entry[] {
  const [columns,...rows] = parseCsv(raw);
  if (JSON.stringify(columns) !== JSON.stringify(header)) throw Error("Unexpected outreach CSV header.");
  if (!rows.length) throw Error("The outreach CSV contains a header but no prospect rows. No workspace records were changed.");
  if (rows.length > 500) throw Error("Maximum 500 rows.");
  const seen = new Set<string>();
  return rows.map(r => {
    if (r.length !== header.length) throw Error("Incorrect number of CSV columns.");
    const [batch_id,domain,email,subject,body,score,status] = r;
    if (!batch_id || !domain || !email || seen.has(domain)) throw Error("Missing identity or duplicate domain.");
    seen.add(domain);
    if (!/^\d{1,3}$/.test(score) || Number(score)>100 || !["ready","hold"].includes(status)) throw Error("Invalid score or status.");
    if (status === "ready" && (Number(score)<90 || !subject.trim() || subject.length>100 || /[\r\n]/.test(subject) || !body.trim() || body.length>1500)) throw Error("Invalid ready draft: "+domain);
    if (status === "hold" && (subject.trim() || body.trim())) throw Error("Held rows must have blank subject and body: "+domain);
    return {batch_id,domain,email,draft:{subject,body},score:Number(score),status};
  });
}
export function CommunicationImport({state,act}:{state:State;act:(a:Action)=>Promise<void>}) {
  const [entries,setEntries] = useState<Entry[]>([]);
  const [report,setReport] = useState("");
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const rows = rowsOf(state);
  const checked = entries.map(entry => {
    const row = rows.find(r=>r.domain===entry.domain && r.batch.batch_id===entry.batch_id && r.contact.email===entry.email);
    const reason = entry.status==="hold" ? "Held by reviewer" : !row ? "Identity mismatch" : row.reported || row.delivery ? "Delivery record locked" : !["review","shortlist"].includes(row.stage) ? "Prospect not eligible" : "";
    return {entry,reason};
  });
  const ready = checked.filter(x=>!x.reason).map(x=>x.entry);
  return <section className="card ri riReview">
    <h3>03 · Import communication results</h3>
    <p>Import reviewed drafts for existing verified prospects. The CSV and review report must reconcile to the same batch and exact prospect list. Nothing is sent automatically. Held rows remain in the workspace and are not applied.</p>
    <label>Outreach CSV <input type="file" accept=".csv" disabled={busy} onChange={async e=>{
      const f=e.target.files?.[0]; e.target.value=""; setEntries([]); setReport(""); setError("");
      if(!f)return;
      try { if(f.size>2000000)throw Error("Maximum file size is 2 MB."); setEntries(inspect(await f.text())); }
      catch(err){setError((err as Error).message);}
    }}/></label>
    <label>Communication review Markdown <input type="file" accept=".md,.txt" disabled={busy} onChange={async e=>{
      const f=e.target.files?.[0]; e.target.value=""; setReport(""); setError("");
      if(f && f.size<=2000000)setReport(await f.text()); else if(f)setError("Review report exceeds 2 MB.");
    }}/></label>
    {report && <details><summary>Review report (session preview)</summary><textarea readOnly rows={12} value={report}/></details>}
    {error && <p role="alert">{error}</p>}
    {checked.map(({entry,reason})=><details className="riRow" key={entry.domain}><summary>{entry.domain} · {entry.score}/100 · {reason || "Ready to import"}</summary><p>{entry.email}</p><h4>{entry.draft.subject}</h4><div className="obbody">{entry.draft.body}</div></details>)}
    {!report && entries.length > 0 && <p role="status">Upload the matching communication-review Markdown to enable import.</p>}
    <button className="primary" disabled={!connected || busy || !ready.length || !report.trim()} onClick={async()=>{
      let scope: {batch_ids:string[];domains:string[]} | null = null;
      try {
        const raw = localStorage.getItem("pr.communicationScope.v1");
        if (raw) scope = JSON.parse(raw);
      } catch { scope = null; }
      const mismatch = reconcile(entries, report, scope);
      if (mismatch) { setError(mismatch); return; }
      if(!confirm("Replace "+ready.length+" unsent drafts and reset their approvals?"))return;
      setBusy(true);setError("");
      try {
        await act({kind:"communication_import",items:ready});
        localStorage.removeItem("pr.communicationScope.v1");
      } catch(err){setError((err as Error).message);}
      finally{setBusy(false);}
    }}>Import ready drafts ({ready.length})</button>
    {!connected && <p>Connected workspace required.</p>}
  </section>;
}
