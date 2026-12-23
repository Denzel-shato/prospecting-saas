import Ajv from "ajv/dist/2020";
import formats from "ajv-formats";
import schema from "./schema.json";
export type Stage = "review" | "hold" | "shortlist" | "rejected";
export type Draft = { subject: string; body: string };
export type Prospect = {
  company: string;
  domain: string;
  country: string;
  problem: string;
  priority_reason?: string;
  stage: Stage;
  draft: Draft;
  evidence: {
    quote: string;
    url: string;
    period: string;
    scale: string;
    consequence: string;
  };
  opportunity: {
    hypothesis: string;
    lower_cost_option: string;
    caveat: string;
    check: string;
  };
  contact: {
    name: string;
    role: string;
    email: string;
    route: string;
    role_url: string;
    email_url: string;
  };
};
export type Batch = {
  batch_id: string;
  research_date: string;
  researcher: string;
  history_check: string;
  items: Prospect[];
};
type Approval = {
  communication?: "ready" | "awaiting";
  delivery?: {
    status: string;
    due: string;
    outcome: string;
    job: string;
    messageId?: string;
  };
  approved?: string;
  reported?: string;
};
export type Row = Prospect & Approval & { batch: Batch; original: Prospect };
export type Entry = { label: string; time: string };
export type State = {
  prior?: string[];
  gmail?: {
    ownerTest: string | null;
    testDetail: string | null;
    retryTest: boolean;
    apiRecovery: string | null;
    sender: string;
    reply: string;
    daily: number;
    remaining: number;
    readyRemaining: number;
    footer: string;
    limit: number;
  } | null;
  batches: Batch[];
  edits: Record<string, Approval & { stage?: Stage; draft?: Draft }>;
  activity: Entry[];
  rev: number;
};
export type Action =
  | { kind: "communication_import"; items: { batch_id: string; domain: string; email: string; draft: Draft; score: number }[] }
  | { kind: "history"; values: string[] }
  | {
      kind: "send_shortlisted";
      items: unknown[];
      confirm: true;
      checks_confirmed: true;
    }
  | { kind: "schedule"; items: unknown[]; due: string; confirm: true }
  | { kind: "cancel_delivery"; job: string }
  | { kind: "suppress"; email: string }
  | { kind: "restore"; data: unknown }
  | { kind: "approve" | "revoke" | "report"; domains: string[] }
  | { kind: "import"; batch: Batch }
  | { kind: "review"; domains: string[]; stage: Stage }
  | { kind: "draft"; domain: string; draft: Draft };
declare const __BATCH__: Batch | null;
const validate = formats(new Ajv({ strict: false })).compile<Batch>(schema);
export const labels: Record<Stage, string> = {
  review: "To review",
  hold: "On hold",
  shortlist: "Shortlisted",
  rejected: "Rejected",
};
export const connected = !!document.querySelector("meta[name=nightjar-server]");
const key = "nightjar.v1." + (__BATCH__?.batch_id || "workspace");
export function rowsOf(s: State): Row[] {
  return s.batches.flatMap((batch) =>
    batch.items.map((original) => ({
      ...original,
      ...s.edits[original.domain],
      original,
      batch,
    })),
  );
}
export function check(value: unknown, s: State) {
  if (!validate(value)) {
    const e = validate.errors![0];
    throw Error((e.instancePath || "Batch") + " " + e.message);
  }
  if (!value.items.length) throw Error("This batch is empty.");
  if (s.batches.some((b) => b.batch_id === value.batch_id))
    throw Error("Batch already imported.");
  const prev = rowsOf(s),
    domains = new Set(prev.map((x) => x.domain)),
    addresses = new Set(prev.map((x) => x.contact.email.toLowerCase()));
  for (const p of value.items) {
    const mail = p.contact.email.toLowerCase();
    if (domains.has(p.domain) || addresses.has(mail))
      throw Error(
        "Duplicate company or email for " +
          p.company +
          ". Remove that row before importing.",
      );
    if (p.domain.startsWith("www."))
      throw Error("Remove www. from " + p.domain);
    domains.add(p.domain);
    addresses.add(mail);
  }
  return value;
}
export async function load(): Promise<State> {
  if (connected) {
    const r = await fetch("/api/workspace");
    if (!r.ok) throw Error("Could not open database.");
    return r.json();
  }
  const saved = localStorage.getItem(key);
  if (saved) return JSON.parse(saved);
  const s: State = { rev: 0, batches: [], edits: {}, activity: [] };
  if (__BATCH__) {
    const b = check(__BATCH__, s);
    s.batches = [b];
    s.activity = [
      { label: b.researcher + " research batch loaded", time: b.research_date },
    ];
  }
  return s;
}
export async function persist(s: State, a: Action): Promise<State> {
  if (connected) {
    const res = await fetch("/api/workspace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rev: s.rev, action: a }),
    });
    if (!res.ok)
      throw Error(
        res.status === 409
          ? "Workspace changed. Reload before editing."
          : (await res.json()).detail || "Changes could not be saved.",
      );
    return res.json();
  }
  if (
    a.kind === "communication_import" ||
    a.kind === "history" ||
    a.kind === "schedule" ||
    a.kind === "send_shortlisted" ||
    a.kind === "restore" ||
    a.kind === "cancel_delivery" ||
    a.kind === "suppress"
  )
    throw Error("Local server required");
  const edits = { ...s.edits },
    batches = [...s.batches];
  let label = "";
  if (a.kind === "import") {
    batches.unshift(check(a.batch, s));
    label = "Imported " + a.batch.items.length + " prospects";
  } else if (a.kind === "review") {
    for (const d of a.domains) {
      edits[d] = { ...edits[d], stage: a.stage };
      if (a.stage !== "shortlist" && !edits[d].reported)
        delete edits[d].approved;
    }
    label =
      labels[a.stage] +
      " · " +
      (a.domains.length === 1
        ? rowsOf(s).find((p) => p.domain === a.domains[0])?.company
        : a.domains.length + " prospects");
  } else if (a.kind === "draft") {
    if (edits[a.domain]?.reported) throw Error("Sent drafts are locked.");
    edits[a.domain] = {
      ...edits[a.domain],
      draft: a.draft,
      approved: undefined,
    };
    label = "Draft saved · " + a.domain;
  } else {
    const now = new Date().toISOString();
    const rows = rowsOf(s);
    if (
      !a.domains.length ||
      new Set(a.domains).size !== a.domains.length ||
      (a.kind === "report" && a.domains.length !== 1)
    )
      throw Error("Invalid selection");
    for (const domain of a.domains) {
      const row = rows.find((r) => r.domain === domain);
      if (
        !row ||
        row.reported ||
        row.stage !== "shortlist" ||
        !!row.approved === (a.kind === "approve")
      )
        throw Error("Check the draft status.");
      if (
        a.kind === "approve" &&
        (!row.draft.subject.trim() ||
          !row.draft.body.trim() ||
          /[\r\n]/.test(row.draft.subject))
      )
        throw Error("Check the message and subject.");
      edits[domain] = {
        ...edits[domain],
        approved: a.kind === "revoke" ? undefined : row.approved || now,
        reported: a.kind === "report" ? now : undefined,
      };
    }
    label =
      {
        approve: "Draft approved",
        revoke: "Approval removed",
        report: "Marked sent manually",
      }[a.kind] +
      " · " +
      a.domains.join(", ");
  }
  const result = {
    batches,
    edits,
    rev: s.rev + 1,
    activity: [{ label, time: new Date().toISOString() }, ...s.activity],
  };
  const latest = localStorage.getItem(key);
  if ((latest ? JSON.parse(latest).rev : 0) !== s.rev)
    throw Error("Workspace changed. Reload before editing.");
  localStorage.setItem(key, JSON.stringify(result));
  return result;
}

// Only the legacy review edition can be migrated. Never import mail approvals.
export function migrateReview(raw: string, current: State) {
  if (connected || current.rev !== 0)
    throw Error("Use a fresh standalone workspace.");
  const prev = JSON.parse(raw);
  const state: State = { rev: 1, batches: [], edits: {}, activity: [] };
  if (
    !Array.isArray(prev.batches) ||
    !prev.batches.length ||
    !prev.edits ||
    !Array.isArray(prev.activity)
  )
    throw Error("Choose a review snapshot.");
  for (const value of prev.batches) state.batches.push(check(value, state));
  for (const b of current.batches)
    if (!state.batches.some((v) => JSON.stringify(v) === JSON.stringify(b)))
      throw Error("The original research batch doesn't match.");
  const domains = new Set(rowsOf(state).map((r) => r.domain));
  const validDraft = new Ajv({ strict: false }).compile<Draft>(
    schema.properties.items.items.properties.draft,
  );
  for (const [domain, edit] of Object.entries(prev.edits as State["edits"])) {
    if (
      !domains.has(domain) ||
      Object.keys(edit).some((k) => !["stage", "draft"].includes(k)) ||
      (edit.stage !== undefined &&
        !(
          Object.hasOwn(labels, edit.stage) && typeof edit.stage === "string"
        )) ||
      (edit.draft !== undefined && !validDraft(edit.draft))
    )
      throw Error(
        "Only earlier review snapshots without outbox records are supported.",
      );
    state.edits[domain] = edit;
  }
  for (const entry of prev.activity) {
    if (
      typeof entry.label !== "string" ||
      typeof entry.time !== "string" ||
      !Number.isFinite(Date.parse(entry.time))
    )
      throw Error("Invalid activity.");
    state.activity.push({ label: entry.label, time: entry.time });
  }
  if (
    !confirm(
      "Restore " +
        domains.size +
        " prospects and their review decisions in this file?",
    )
  )
    return;
  if (localStorage.getItem(key))
    throw Error("Workspace changed. Reload first.");
  state.activity.unshift({
    label: "Review snapshot restored",
    time: new Date().toISOString(),
  });
  localStorage.setItem(key, JSON.stringify(state));
  location.reload();
}
