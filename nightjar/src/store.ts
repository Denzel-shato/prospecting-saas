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
export type Row = Prospect & { batch: Batch; original: Prospect };
export type Entry = { label: string; time: string };
export type State = {
  batches: Batch[];
  edits: Record<string, { stage?: Stage; draft?: Draft }>;
  activity: Entry[];
  rev: number;
};
export type Action =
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
          : "Changes could not be saved. Please check your data.",
      );
    return res.json();
  }
  const edits = { ...s.edits },
    batches = [...s.batches];
  let label = "";
  if (a.kind === "import") {
    batches.unshift(check(a.batch, s));
    label = "Imported " + a.batch.items.length + " prospects";
  } else if (a.kind === "review") {
    for (const d of a.domains) edits[d] = { ...edits[d], stage: a.stage };
    label =
      labels[a.stage] +
      " · " +
      (a.domains.length === 1
        ? rowsOf(s).find((p) => p.domain === a.domains[0])?.company
        : a.domains.length + " prospects");
  } else {
    edits[a.domain] = { ...edits[a.domain], draft: a.draft };
    label = "Draft saved · " + a.domain;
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
