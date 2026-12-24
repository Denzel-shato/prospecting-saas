import { useState, useEffect, useRef } from "react";
import {
  FileJson,
  FolderOpen,
  RefreshCw,
  ArrowRight,
  ShieldCheck,
  ExternalLink,
  FileText,
} from "lucide-react";
import type { State, Action, Batch } from "./store";
import "./research.css";
import { CommunicationImport } from "./CommunicationImport";

type Preview = {
  batch: Batch;
  ledger: boolean;
  rows: { reason: string | null }[];
};
async function post<T>(path: string, data: unknown): Promise<T> {
  const res = await fetch("/api/research/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  const result = await res.json();
  if (!res.ok)
    throw Error(
      typeof result.detail === "string"
        ? result.detail
        : "Could not check file.",
    );
  return result;
}
export function Research({
  state,
  act,
  prompt,
}: {
  state: State;
  act: (a: Action) => Promise<void>;
  prompt: () => void;
}) {
  const [preview, show] = useState<Preview>();
  const [ignore, skip] = useState<number[]>([]);
  const [raw, paste] = useState("");
  const [outreachCsv, setOutreachCsv] = useState("");
  const [error, fail] = useState("");
  const [files, list] = useState<string[]>([]);
  const [watch, enable] = useState(
    () => localStorage.getItem("pr.discoverDownloads") === "on",
  );
  const [warning, warn] = useState("");
  const [history, edit] = useState("");
  const [pending, wait] = useState(false);
  const ticket = useRef(0);
  async function scan() {
    try {
      const found = await post<string[]>("downloads", {});
      list(found);
      warn(
        found.length
          ? ""
          : "No matching downloads yet. You can also choose a file above.",
      );
    } catch (e) {
      warn((e as Error).message);
    }
  }
  useEffect(() => {
    if (!watch) return;
    scan();
    const focus = () => {
      if (!document.hidden) scan();
    };
    window.addEventListener("focus", focus);
    const timer = setInterval(focus, 15000);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", focus);
    };
  }, [watch]);
  async function inspect(input: File | string | { name: string }) {
    const id = ++ticket.current;
    wait(true);
    show(undefined);
    fail("");
    skip([]);
    try {
      if (input instanceof File) {
        if (input.size > 2000000) throw Error("Maximum file size is 2 MB.");
        input = await input.text();
      }
      if (typeof input === "string") {
        const firstLine = input.replace(/^\\uFEFF/, "").split(/\\r?\\n/, 1)[0];
        if (firstLine === "batch_id,domain,contact.email,draft.subject,draft.body,quality_score,status") {
          setOutreachCsv(input);
          return;
        }
      }
      setOutreachCsv("");
      const payload =
        typeof input === "string"
          ? (input.trimStart().startsWith("{") ? { batch: JSON.parse(input) } : { csv: input })
          : input;
      const result = await post<Preview>("preview", payload);
      if (id === ticket.current) show(result);
    } catch (e) {
      if (id === ticket.current)
        fail(
          e instanceof SyntaxError
            ? "Invalid JSON batch file."
            : (e as Error).message,
        );
    } finally {
      if (id === ticket.current) wait(false);
    }
  }
  const prior = state.prior || [];
  const entries = [
    ...new Set(
      history
        .trim()
        .split(/[\s,;]+/)
        .map((x) => x.trim().replace(/^"|"$/g, "").toLowerCase())
        .filter((x) => x && !["domain", "email", "website"].includes(x)),
    ),
  ];
  const eligible =
    preview?.batch.items.filter(
      (_, i) => !preview.rows[i].reason && !ignore.includes(i),
    ) || [];
  return (
    <div className="research">
      <section className="card ri riWorkflow">
        <div><small>01 · DISCOVER</small><h3>Research businesses</h3><p>Choose 1–50 prospects and copy the research prompt.</p></div>
        <div><small>02 · VERIFY</small><h3>Challenge the findings</h3><p>Use a separate AI conversation to verify and export approved prospects.</p></div>
        <div><small>03 · IMPORT</small><h3>Review before outreach</h3><p>Upload the CSV below. Nothing is sent automatically.</p></div>
        <button className="outline" onClick={prompt}><FileText /> Open prompts</button>
      </section>
      <section className="card ri">
        <div className="obline">
          <h3>03 · Import verified prospects</h3>
          <button className="link" onClick={prompt}>
            <FileText /> Research & verification prompts
          </button>
        </div>
        <p>
          Upload a Phase 2 verified-prospects CSV or JSON batch here. You can also drop your final Phase 3 outreach CSV here; ProspectR will route it to communication drafts below.
        </p>
        <label
          className="drop"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (e.dataTransfer.files[0]) inspect(e.dataTransfer.files[0]);
          }}
        >
          <FileJson />
          Choose or drop a verified CSV, final outreach CSV or JSON batch
          <input
            type="file"
            accept=".csv,.json"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) inspect(f);
              e.target.value = "";
            }}
          />
        </label>
        <div className="obline">
          <button className="outline" onClick={scan}>
            <FolderOpen /> Find in Downloads
          </button>
          <label>
            <input
              type="checkbox"
              checked={watch}
              onChange={(e) => {
                enable(e.target.checked);
                localStorage.setItem(
                  "pr.discoverDownloads",
                  e.target.checked ? "on" : "off",
                );
              }}
            />{" "}
            Auto-detect while open
          </label>
        </div>
        <small>
          Looks for prospects-*.csv or prospects-*.json on the server. Choose file to upload from your device.
        </small>
        {warning && <p role="alert">{warning}</p>}
        {files.map((f) => (
          <button
            className="riFile"
            key={f}
            onClick={() => inspect({ name: f })}
          >
            <FileJson />
            {f}
            <ArrowRight />
          </button>
        ))}
        <details>
          <summary>Paste CSV or JSON instead</summary>
          <textarea
            rows={4}
            aria-label="Batch CSV or JSON"
            value={raw}
            onChange={(e) => paste(e.target.value)}
          />
          <button
            className="outline"
            disabled={!raw}
            onClick={() => inspect(raw)}
          >
            Check batch
          </button>
        </details>
        {pending && <p>Checking records…</p>}
        {error && <p role="alert">{error}</p>}
      </section>
      <section className="card ri">
        <div className="obline">
          <h3>Contact history</h3>
          <ShieldCheck />
        </div>
        <div className="riCounts">
          <div>
            <strong>
              {state.batches.reduce((a, b) => a + b.items.length, 0)}
            </strong>
            <small>Workspace prospects</small>
          </div>
          <div>
            <strong>{prior.length}</strong>
            <small>Prior entries</small>
          </div>
        </div>
        <p>
          {state.gmail
            ? "Gmail attempts, queued addresses and recorded opt-outs are checked."
            : "Gmail history unavailable. Only local workspace records are checked."}{" "}
          Earlier manual emails need a history list.
        </p>
        <details>
          <summary>Import prior contacts</summary>
          <p>
            One email or business domain per line, or a CSV with only domain and
            email columns. Emails block that address. Domains also block related
            subdomains.
          </p>
          <input
            type="file"
            aria-label="Prior contacts file"
            accept=".csv,.txt"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f && f.size < 1000000) edit(await f.text());
              else if (f) alert("Choose a file under 1 MB.");
            }}
          />
          <textarea
            rows={5}
            aria-label="Prior contacts"
            placeholder="example.org"
            value={history}
            onChange={(e) => edit(e.target.value)}
          />
          <button
            className="outline"
            disabled={!entries.length}
            onClick={() => {
              if (
                confirm(
                  "Save " +
                    entries.length +
                    " entries to the local exclusion list? Matching unsent prospects will be put on hold and their approvals removed. This list is append-only.",
                )
              )
                act({ kind: "history", values: entries });
            }}
          >
            Save history ({entries.length})
          </button>
        </details>
        {!!prior.length && (
          <details>
            <summary>View saved entries</summary>
            <textarea rows={6} readOnly value={prior.join("\n")} />
          </details>
        )}
      </section>
      <CommunicationImport state={state} act={act} rawCsv={outreachCsv} />
      {preview && (
        <section className="card ri riReview">
          <div className="obline">
            <h3>{preview.batch.batch_id}</h3>
            <button
              className="link"
              onClick={() => inspect(JSON.stringify(preview.batch))}
            >
              <RefreshCw /> Recheck
            </button>
          </div>
          <p>
            {eligible.length} selected ·{" "}
            {preview.rows.filter((r) => r.reason).length} blocked ·{" "}
            {preview.ledger ? "Delivery records checked" : "Local check only"}.
            Researcher’s history coverage is {preview.batch.history_check}.
          </p>
          {preview.batch.items.map((p, i) => {
            const reason = preview.rows[i].reason;
            return (
              <div className="riRow" key={i}>
                <label>
                  <input
                    type="checkbox"
                    aria-label={"Include " + p.company}
                    disabled={!!reason}
                    checked={!reason && !ignore.includes(i)}
                    onChange={(e) =>
                      skip(
                        e.target.checked
                          ? ignore.filter((n) => n !== i)
                          : [...ignore, i],
                      )
                    }
                  />
                  <strong>{p.company}</strong>{" "}
                  <small>
                    {p.country} · {p.contact.name} · {p.contact.route}
                  </small>
                  <span
                    className={
                      reason ? "blocked" : p.stage === "hold" ? "held" : "clear"
                    }
                  >
                    {reason || (p.stage === "hold" ? "Hold" : "To review")}
                  </span>
                </label>
                {!reason && p.priority_reason && (
                  <p className="held">
                    ★ Researcher’s top pick · {p.priority_reason}
                  </p>
                )}
                <p>{p.problem}</p>
                <details>
                  <summary>Evidence and draft</summary>
                  <blockquote>{p.evidence.quote}</blockquote>
                  <a target="_blank" rel="noreferrer" href={p.evidence.url}>
                    {p.evidence.period} <ExternalLink />
                  </a>
                  <p>
                    {p.evidence.consequence} {p.evidence.scale}
                  </p>
                  <p>{p.opportunity.hypothesis}</p>
                  <p>Risk · {p.opportunity.caveat}</p>
                  <a
                    href={p.contact.email_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {p.contact.email} ↗
                  </a>
                  <h4>{p.draft.subject}</h4>
                  <div className="obbody">{p.draft.body}</div>
                </details>
              </div>
            );
          })}
          <div className="obline">
            <small>Imports research and unsent drafts only.</small>
            <button
              disabled={!eligible.length}
              className="primary"
              onClick={() =>
                act({
                  kind: "import",
                  batch: { ...preview.batch, items: eligible },
                })
              }
            >
              Import selected ({eligible.length}) <ArrowRight />
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
