import { useEffect, useRef, useState } from "react";
import { Clipboard, Download, Maximize2, Minimize2 } from "lucide-react";
import { connected, rowsOf, type State } from "./store";
import "./prompt-studio.css";
import template from "./prompt.txt?raw";
import verification from "./verification.txt?raw";
import communication from "./communication.txt?raw";
type PromptMode = "research" | "verify" | "communication";
import schema from "./schema.json";
import csvColumns from "./research-csv-columns.json";

type History = {
  domains: string[];
  emails: string[];
  sent: number;
  ledger: boolean;
  warning?: string;
  communication_history?: {
    domains: string[];
    emails: string[];
    opted_out_emails: string[];
  };
};
function localHistory(state: State): History {
  const rows = rowsOf(state);
  const values = [
    ...rows.flatMap((r) => [r.domain, r.contact.email]),
    ...(state.prior || []),
  ];
  const unique = [...new Set(values.map((v) => v.toLowerCase()))].sort();
  const contacted = rows.filter((r) => r.reported).flatMap((r) => [r.domain, r.contact.email.toLowerCase()]);
  const prior = [...(state.prior || []), ...contacted];
  return {
    domains: unique.filter((v) => !v.includes("@")),
    emails: unique.filter((v) => v.includes("@")),
    sent: rows.filter((r) => r.reported).length,
    ledger: false,
    communication_history: {
      domains: [...new Set(prior.filter((v) => !v.includes("@")))].sort(),
      emails: [...new Set(prior.filter((v) => v.includes("@")))].sort(),
      opted_out_emails: [],
    },
  };
}
export function ResearchPrompt({ state }: { state: State }) {
  const [size, setSize] = useState(() => {
    const stored = Number(localStorage.getItem("pr.researchCount.v3"));
    return Number.isInteger(stored) && stored >= 1 && stored <= 50 ? stored : 50;
  });
  const [history, setHistory] = useState(() => localHistory(state));
  const [loading, wait] = useState(connected),
    [copying, setCopying] = useState(false),
    [message, note] = useState("");
  useEffect(() => {
    if (!connected) return;
    const controller = new AbortController();
    fetch("/api/research/exclusions", {
      signal: controller.signal,
      cache: "no-store",
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((h) => {
        if (!controller.signal.aborted) setHistory(h);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setHistory({
            ...localHistory(state),
            warning:
              "Could not refresh history. Only the current workspace is included.",
          });
      })
      .finally(() => {
        if (!controller.signal.aborted) wait(false);
      });
    return () => controller.abort();
  }, [state]);
  const buildPrompt = (current: History, mode: PromptMode = "research") => (mode === "verify" ? verification.replace("[CSV_HEADER]", csvColumns.join(",")).replace("[SCHEMA]", () => JSON.stringify(schema)) : mode === "communication" ? communication : template).replaceAll("[BATCH_SIZE]", String(size)).replace(
    "[EXCLUSIONS]",
    () => JSON.stringify(
      mode === "communication"
          ? {
              instruction: "Continue the same ChatGPT conversation used for Phase 1 and Phase 2. Use the discovery report and verified Phase 2 CSV already generated earlier in this conversation. Do not ask the user to attach, download, paste or re-upload those files. Do not include, enumerate or infer prospects from the ProspectR workspace. ProspectR enforces contact-history, suppression and delivery restrictions deterministically during import and sending; do not embed workspace history lists here.",
            }
          : {
            history_coverage: "partial — separately verify earlier outreach",
            delivery_ledger_included: current.ledger,
            warning: current.warning || undefined,
            excluded_domains: current.domains,
            excluded_work_emails: current.emails,
            workspace_domains: current.domains,
            workspace_emails: current.emails,
          },
      null,
      2,
    ),
  );
  const [mode, setMode] = useState<PromptMode>("research");
  const [expanded, setExpanded] = useState(false);
  const preview = useRef<HTMLTextAreaElement>(null);
  const scopedPrompt = (current: History, stage: PromptMode) => buildPrompt(current, stage);
  const prompt = scopedPrompt(history, mode);
  const copy = async (mode: PromptMode, download = false) => {
          setCopying(true);
          note("");
          try {
            let current = localHistory(state);
            if (connected && mode !== "communication") {
              const response = await fetch("/api/research/exclusions", { cache: "no-store" });
              if (!response.ok) throw Error("Could not refresh history. Retry before copying.");
              current = await response.json() as History;
              setHistory(current);
              if (current.warning) throw Error(current.warning);
            }
            setHistory(current);
            const full = scopedPrompt(current, mode);
            if (download) {
              const url = URL.createObjectURL(new Blob([full], { type: "text/plain;charset=utf-8" }));
              const link = document.createElement("a");
              link.href = url;
              link.download = `prospectr-${mode}-prompt.txt`;
              link.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
              note("Prompt downloaded");
              return;
            }
            try {
              await navigator.clipboard.writeText(full);
              note(mode === "communication" ? "Communication prompt copied" : mode === "verify" ? "Verification prompt copied" : "Research prompt copied");
            } catch {
              note("History refreshed. Use Select all and your keyboard copy shortcut.");
            }
          } catch (error) {
            note(error instanceof Error ? error.message : "Could not refresh history.");
          } finally {
            setCopying(false);
          }
        };
  return (
    <section className={"promptStudio" + (expanded ? " expanded" : "")}>
      <header className="psHeader">
        <div><small>RESEARCH WORKSPACE</small><h2>Prompt Studio</h2></div>
        <button type="button" onClick={() => setExpanded(!expanded)} aria-label={expanded ? "Exit expanded view" : "Expand prompt studio"}>
          {expanded ? <Minimize2 /> : <Maximize2 />}
        </button>
      </header>
      <nav className="psTabs" aria-label="Prompt stages">
        <button type="button" aria-pressed={mode === "research"} disabled={copying} onClick={() => { setMode("research"); note(""); }}>01 · Discovery</button>
        <button type="button" aria-pressed={mode === "verify"} disabled={copying} onClick={() => { setMode("verify"); note(""); }}>02 · Verification</button>
        <button type="button" aria-pressed={mode === "communication"} disabled={copying} onClick={() => { setMode("communication"); note(""); }}>03 · Communication</button>
      </nav>
      <div className="psMeta">
        {mode === "communication" && <small>Run Phase 1, Phase 2 and Phase 3 in the same ChatGPT conversation. Phase 3 uses the Phase 2 results already in that conversation; no re-upload is needed.</small>}
        {mode !== "communication" && <label>Target per batch: <strong>{size} prospects</strong>
          <input type="range" min={1} max={50} step={1} aria-label="Target per batch" value={size} disabled={copying}
            onChange={(e) => { const count = Number(e.target.value); setSize(count); localStorage.setItem("pr.researchCount.v3", String(count)); note(""); }} />
        </label>}
        <small>{mode === "communication" ? "Contact-history and sending safeguards are enforced by ProspectR at import/send time." : `${history.domains.length} excluded domains · ${history.sent} recorded sends · ${history.emails.length} known addresses`}</small>
        <small>{mode !== "communication" && (history.warning || (history.ledger ? "Delivery attempts, queued contacts and opt-outs included." : "Only workspace and imported history included. Delivery ledger unavailable."))} {mode !== "communication" && "Earlier manual outreach must be imported under Research inbox → Contact history."}</small>
        <small>{mode === "communication" ? "Stay in the same AI conversation for all three prompts. Import the Phase 2 verified prospects CSV into ProspectR, then import the Phase 3 outreach CSV and review report." : mode === "verify" ? "Stay in the same AI conversation as Phase 1. Use the discovery results already present; no re-upload is needed. Only approved prospects belong in the CSV." : "Copy the complete prompt, including the exclusion ledger."}</small>
      </div>
      <textarea ref={preview} aria-label={mode === "communication" ? "Communication prompt" : mode === "research" ? "Research prompt" : "Verification prompt"} readOnly value={prompt} spellCheck={false} wrap="soft" />
      <footer className="psFooter">
        <small role="status">{message || `${prompt.length.toLocaleString()} characters · UTF-8`}</small>
        <div className="psActions">
          <button type="button" disabled={loading || copying} onClick={() => { preview.current?.focus(); preview.current?.select(); }}>Select all</button>
          <button type="button" disabled={loading || copying} onClick={() => void copy(mode, true)}><Download /> Download</button>
          <button type="button" className="primary" disabled={loading || copying} onClick={() => void copy(mode)}><Clipboard />{loading || copying ? "Refreshing history…" : "Copy entire prompt"}</button>
        </div>
      </footer>
    </section>
  );
}
