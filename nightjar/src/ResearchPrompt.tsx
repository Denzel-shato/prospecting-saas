import { useEffect, useState } from "react";
import { Clipboard } from "lucide-react";
import { connected, rowsOf, type State } from "./store";
import template from "./prompt.txt?raw";
import verification from "./verification.txt?raw";
import schema from "./schema.json";
import csvColumns from "./research-csv-columns.json";

type History = {
  domains: string[];
  emails: string[];
  sent: number;
  ledger: boolean;
  warning?: string;
};
function localHistory(state: State): History {
  const rows = rowsOf(state);
  const values = [
    ...rows.flatMap((r) => [r.domain, r.contact.email]),
    ...(state.prior || []),
  ];
  const unique = [...new Set(values.map((v) => v.toLowerCase()))].sort();
  return {
    domains: unique.filter((v) => !v.includes("@")),
    emails: unique.filter((v) => v.includes("@")),
    sent: rows.filter((r) => r.reported).length,
    ledger: false,
  };
}
export function ResearchPrompt({ state }: { state: State }) {
  const [size, setSize] = useState(() =>
    {
      const stored = Number(localStorage.getItem("pr.researchCount.v2"));
      return Number.isInteger(stored) && stored >= 1 && stored <= 50 ? stored : 30;
    },
  );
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
  const buildPrompt = (current: History, mode: "research" | "verify" = "research") => (mode === "verify" ? verification.replace("[CSV_HEADER]", csvColumns.join(",")).replace("[SCHEMA]", () => JSON.stringify(schema)) : template).replaceAll("[BATCH_SIZE]", String(size)).replace(
    "[EXCLUSIONS]",
    () => JSON.stringify(
      {
        history_coverage: "partial — separately verify earlier outreach",
        delivery_ledger_included: current.ledger,
        warning: current.warning || undefined,
        excluded_domains: current.domains,
        excluded_work_emails: current.emails,
      },
      null,
      2,
    ),
  );
  const prompt = buildPrompt(history);
  const copy = async (mode: "research" | "verify") => {
          setCopying(true);
          note("");
          try {
            let current = localHistory(state);
            if (connected) {
              const response = await fetch("/api/research/exclusions", { cache: "no-store" });
              if (!response.ok) throw Error("Could not refresh history. Retry before copying.");
              current = await response.json() as History;
              setHistory(current);
              if (current.warning) throw Error(current.warning);
            }
            setHistory(current);
            try {
              await navigator.clipboard.writeText(buildPrompt(current, mode));
              note(mode === "verify" ? "Verification prompt copied" : "Research prompt copied");
            } catch {
              note("History refreshed. Select the appropriate updated prompt and use Copy.");
            }
          } catch (error) {
            note(error instanceof Error ? error.message : "Could not refresh history.");
          } finally {
            setCopying(false);
          }
        };
  return (
    <>
      <h2>Research prompt</h2>
      <label>
        Target per batch: <strong>{size} prospects</strong>{" "}
        <input type="range" min={1} max={50} step={1}
          aria-label="Target per batch" value={size} disabled={copying}
          onChange={(e) => {
            const count = Number(e.target.value);
            setSize(count);
            localStorage.setItem("pr.researchCount.v2", String(count));
            note("");
          }} />
        <small>1–50</small>
      </label>
      <p>
        <strong>{history.domains.length} excluded domains</strong> ·{" "}
        {history.sent} recorded sends · {history.emails.length} known addresses.
      </p>
      <p>
        {history.warning ||
          (history.ledger
            ? "Delivery attempts, queued contacts and opt-outs included."
            : "Only workspace and imported history included. Delivery ledger unavailable while Gmail delivery is off.")}{" "}
        Earlier manual outreach must be imported under Research inbox → Contact
        history.
      </p>
      <textarea
        rows={12}
        aria-label="Research prompt"
        readOnly
        value={prompt}
        onFocus={(e) => e.currentTarget.select()}
      />
      <button
        className="primary"
        disabled={loading || copying}
        onClick={() => void copy("research")}
      >
        <Clipboard />
        {loading || copying ? "Refreshing history…" : "Copy research prompt"}
      </button>
      <h2>Verification prompt</h2>
      <p>Open a separate AI conversation, attach the research report and paste this prompt. Include every shortlisted prospect that passes factual and exclusion checks; do not create a Hold category.</p>
      <textarea rows={10} aria-label="Verification prompt" readOnly value={buildPrompt(history, "verify")} onFocus={(e) => e.currentTarget.select()} />
      <button className="primary" disabled={loading || copying} onClick={() => void copy("verify")}>
        <Clipboard />{copying ? "Refreshing history…" : "Copy verification prompt"}
      </button>
      <small role="status">{message}</small>
    </>
  );
}
