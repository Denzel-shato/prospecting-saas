import { useEffect, useState } from "react";
import { Clipboard } from "lucide-react";
import { connected, rowsOf, type State } from "./store";
import template from "./prompt.txt?raw";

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
    localStorage.getItem("pr.researchCount") === "10" ? 10 : 20,
  );
  const [history, setHistory] = useState(() => localHistory(state));
  const [loading, wait] = useState(connected),
    [includeEmail, include] = useState(true),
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
  const prompt = template.replaceAll("[BATCH_SIZE]", String(size)).replace(
    "[EXCLUSIONS]",
    JSON.stringify(
      {
        history_coverage:
          "partial — records available to ProspectR; separately verify any earlier outreach",
        excluded_domains: history.domains,
        excluded_work_emails: includeEmail ? history.emails : [],
      },
      null,
      2,
    ),
  );
  return (
    <>
      <h2>Research prompt</h2>
      <label>
        Target per batch{" "}
        <select
          aria-label="Target per batch"
          value={size}
          onChange={(e) => {
            const count = Number(e.target.value);
            setSize(count);
            localStorage.setItem("pr.researchCount", String(count));
            note("");
          }}
        >
          <option value={10}>10 prospects</option>
          <option value={20}>20 prospects</option>
        </select>
      </label>
      <p>
        <strong>{history.domains.length} excluded domains</strong> ·{" "}
        {history.sent} recorded sends · {history.emails.length} known addresses.
      </p>
      <label>
        <input
          type="checkbox"
          checked={includeEmail}
          onChange={(e) => {
            include(e.target.checked);
            note("");
          }}
        />{" "}
        Include known email addresses to avoid repeat contacts
      </label>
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
        disabled={loading}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(prompt);
            note("Copied");
          } catch {
            note("Select the text and use Copy.");
          }
        }}
      >
        <Clipboard />
        {loading ? "Refreshing history…" : "Copy prompt"}
      </button>
      <small role="status">{message}</small>
    </>
  );
}
