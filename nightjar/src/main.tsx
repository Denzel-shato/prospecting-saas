import { Campaigns } from "./Campaigns";
import { Spectre, Launcher } from "./Spectre";
import { SpectreKeySettings } from "./SpectreKeySettings";
import { Conversations } from "./Conversations";
import { Research } from "./Research";
import { migrateReview } from "./store";
import { Outbox } from "./Outbox";
import { QuickSend, SendGroup, sendable } from "./QuickSend";
import { Mail } from "lucide-react";
import { useState, useEffect, useRef, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  ChartNoAxesCombined,
  MessagesSquare,
  LayoutGrid,
  Building2,
  Layers3,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Inbox,
  Star,
  FileText,
  History,
  Sun,
  Moon,
  Sunrise,
  Upload,
  ArrowUpRight,
  ArrowRight,
  ChevronRight,
  ChevronLeft,
  Users,
  PauseCircle,
  Menu,
  X,
  Check,
  ExternalLink,
  Feather,
  Settings2,
  Download,
  FileJson,
  Sparkle,
} from "lucide-react";
import { Mark } from "./art";
import {
  check,
  connected,
  labels,
  load,
  persist,
  rowsOf,
  type State,
  type Stage,
  type Action,
  type Row,
  type Batch,
} from "./store";
import { ResearchPrompt } from "./ResearchPrompt";
import "./style.css";
import { Scene, scenes } from "./Scenes";
import { Detective } from "./Detective";
import { useCallback } from "react";
import "./branding.css";
const sections = [
  "Overview",
  "Prospects",
  "Review queue",
  "Shortlist",
  "Batches",
  "Activity",
  "Outbox",
  "Research inbox",
  "Conversations",
  "Campaigns",
];
type Overlay =
  | "Import prospects"
  | "Search"
  | "Research prompt"
  | "Preferences"
  | "Details"
  | null;
function fmt(t: string) {
  return new Date(t.length === 10 ? t + "T12:00:00" : t).toLocaleDateString(
    "en-GB",
    { day: "numeric", month: "short", year: "numeric" },
  );
}
function Logo({ row: r }: { row: Row }) {
  const i = r.batch.items.indexOf(r.original);
  const shape = [
    "M1 20 11 3h4L5 20Zm7 0 9-15 2 4-6 11Zm8 0 5-8 2 4-2 4Z",
    "M12 1 22 5v7q-1 6-10 11Q3 18 2 12V5Zm0 3L5 7v5q1 4 7 8 6-4 7-8V7ZM8 8h3v6h5v2H8Z",
    "M11 22V12Q3 9 6 1q8 1 7 10Q14 4 22 5q0 8-9 9v8ZM9 19Q1 19 1 11q8 0 8 8Z",
    "M4 2h5v8h6V2h5v20h-5v-8H9v8H4Z",
    "M1 19 9 6l3 5 4-9 8 17H13l-4-7-4 7Zm14-4h4l-3-6-2 4Z",
  ][i % 5];
  return (
    <span className={"logo l" + i}>
      {r.batch.batch_id === "2026-12-21-01" ? (
        <svg width="21" height="21" viewBox="0 0 24 24">
          <path d={shape} fill="currentColor" fillRule="evenodd" />
        </svg>
      ) : (
        r.company.slice(0, 1)
      )}
    </span>
  );
}
function Modal({
  name,
  children,
  close,
}: {
  name: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={name}
      className={name === "Details" ? "detail" : ""}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">
        <button className="close icon" aria-label="Close" onClick={close}>
          <X />
        </button>
        {children}
      </div>
    </dialog>
  );
}
function Importer({
  state,
  submit,
}: {
  state: State;
  submit: (a: Action) => void;
}) {
  const [raw, setRaw] = useState(""),
    [error, fail] = useState(""),
    [preview, set] = useState<Batch | null>(null);
  const parse = (s: string) => {
    setRaw(s);
    try {
      const b = check(JSON.parse(s), state);
      set(b);
      fail("");
    } catch (e) {
      set(null);
      fail(
        e instanceof SyntaxError
          ? "Expected a JSON object. Check the pasted text."
          : (e as Error).message,
      );
    }
  };
  async function file(f?: File) {
    if (!f) return;
    if (f.size > 2000000) {
      set(null);
      fail("Maximum file size is 2 MB.");
      return;
    }
    parse(await f.text());
  }
  return (
    <>
      <h2>Import prospects</h2>
      <label
        className="drop"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          file(e.dataTransfer.files[0]);
        }}
      >
        <FileJson />
        Choose or drop a JSON file
        <input
          type="file"
          accept=".json"
          onChange={(e) => file(e.target.files?.[0])}
        />
      </label>
      <label>
        Or paste a research batch
        <textarea
          rows={5}
          value={raw}
          onChange={(e) => {
            setRaw(e.target.value);
            set(null);
            fail("");
          }}
          placeholder="Paste JSON here…"
        />
      </label>
      {error && <p role="alert">{error}</p>}
      {preview ? (
        <>
          <p>
            {preview.researcher} · {preview.batch_id}
          </p>
          {preview.items.map((p) => (
            <div key={p.domain} className="line">
              {p.company}
              <span>{labels[p.stage]}</span>
            </div>
          ))}
          <p>
            Prior contact check · {preview.history_check}. No email will be
            sent.
          </p>
          <button
            className="primary"
            onClick={() => submit({ kind: "import", batch: preview })}
          >
            Import {preview.items.length} prospects <ArrowRight />
          </button>
        </>
      ) : (
        <button className="primary" disabled={!raw} onClick={() => parse(raw)}>
          Preview batch <ArrowRight />
        </button>
      )}
    </>
  );
}
function Link({ url, children }: { url: string; children: ReactNode }) {
  return (
    <a href={url} target="_blank" rel="noreferrer">
      {children} <ExternalLink size={13} />
    </a>
  );
}
function Details({
  row: r,
  move,
  submit,
  dirty,
  prepare,
  gmail,
  send,
}: {
  row: Row;
  gmail: State["gmail"];
  send: (a: Action) => Promise<boolean>;
  prepare: () => void;
  move: (n: number) => void;
  submit: (a: Action) => void;
  dirty: (v: boolean) => void;
}) {
  const [mail, tab] = useState(false),
    [draft, set] = useState(r.draft);
  const c = r.contact,
    o = r.opportunity,
    e = r.evidence;
  const update = (d: typeof draft) => {
    set(d);
    dirty(JSON.stringify(d) !== JSON.stringify(r.draft));
  };
  useEffect(() => {
    const handler = (ev: KeyboardEvent) => {
      if (
        (ev.target as HTMLElement).closest(".spectre") ||
        ev.ctrlKey ||
        ev.metaKey ||
        ev.altKey ||
        /INPUT|TEXTAREA/.test((ev.target as HTMLElement).tagName)
      )
        return;
      const key = ev.key.toLowerCase();
      if (key === "j" || key === "k") move(key === "j" ? 1 : -1);
      if (key === "e") tab(true);
      const stage = (
        { a: "shortlist", h: "hold", r: "rejected" } as Record<string, Stage>
      )[key];
      if (stage) submit({ kind: "review", stage, domains: [r.domain] });
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  });
  return (
    <>
      <div className="eyebrow">
        {r.country} / {labels[r.stage]}
      </div>
      <h2>{r.company}</h2>
      <div className="tabs">
        {["Intelligence", "Email draft"].map((t, i) => (
          <button
            key={t}
            className={mail === !!i ? "chosen" : ""}
            onClick={() => tab(!!i)}
          >
            {t}
          </button>
        ))}
        <span style={{ flex: 1 }} />
        {[-1, 1].map((n) => (
          <button
            className="icon"
            key={n}
            aria-label={n === 1 ? "Next prospect" : "Previous prospect"}
            onClick={() => move(n)}
          >
            {n === 1 ? <ChevronRight /> : <ChevronLeft />}
          </button>
        ))}
      </div>
      <div className="scroll">
        <div className="contact">
          <strong>{c.name}</strong> · {c.role}
          <br />
          <Link url={c.email_url}>{c.email}</Link> · {c.route}, unverified
        </div>
        {mail ? (
          <>
            {r.reported ? (
              <p>
                {r.delivery?.outcome === "sent"
                  ? "Gmail accepted this email."
                  : "Marked sent manually."}{" "}
                This draft is locked.
              </p>
            ) : r.delivery ? (
              <p>Delivery {r.delivery.status}. This draft is locked.</p>
            ) : r.approved ? (
              <p>
                Saving edits removes approval. Discard any old Gmail drafts
                separately.
              </p>
            ) : null}
            <label>
              Subject
              <input
                readOnly={!!r.reported || !!r.delivery}
                value={draft.subject}
                maxLength={100}
                onChange={(e) => update({ ...draft, subject: e.target.value })}
              />
            </label>
            <label>
              Message
              <textarea
                rows={12}
                maxLength={1500}
                readOnly={!!r.reported || !!r.delivery}
                value={draft.body}
                onChange={(e) => update({ ...draft, body: e.target.value })}
              />
            </label>
            <div className="line">
              <button
                disabled={!!r.reported || !!r.delivery}
                onClick={() => update(r.original.draft)}
              >
                Restore original
              </button>
              <button
                className="primary"
                disabled={
                  !!r.reported ||
                  !!r.delivery ||
                  JSON.stringify(draft) === JSON.stringify(r.draft) ||
                  !draft.body.trim() ||
                  !draft.subject.trim()
                }
                onClick={() =>
                  submit({ kind: "draft", domain: r.domain, draft })
                }
              >
                {JSON.stringify(draft) === JSON.stringify(r.draft)
                  ? "Saved"
                  : "Save draft"}
              </button>
            </div>
          </>
        ) : (
          <>
            {r.priority_reason && (
              <>
                <h4>Researcher’s top pick</h4>
                {r.priority_reason}
              </>
            )}
            <h4>Operational problem</h4>
            {r.problem}
            <blockquote>
              “{e.quote}”<br />
              <Link url={e.url}>{e.period}</Link>
            </blockquote>
            <h4>Commercial impact</h4>
            {e.consequence} {e.scale}
            <h4>Possible solution</h4>
            {o.hypothesis}
            <h4>Lower-cost option</h4>
            {o.lower_cost_option}
            <h4>What could rule it out</h4>
            {o.caveat}
            <p>
              <strong>{o.check}</strong>
            </p>
            <Link url={c.role_url}>Role source</Link> · Prior contact check{" "}
            {r.batch.history_check}
          </>
        )}
      </div>
      <div className="line" style={{ margin: "8px 0", flexWrap: "wrap" }}>
        {gmail &&
          sendable(r) &&
          JSON.stringify(draft) === JSON.stringify(r.draft) && (
            <QuickSend rows={[r]} gmail={gmail} act={send} label="Send email" />
          )}
        <button className="outline" onClick={prepare}>
          <Mail />{" "}
          {r.reported
            ? "View sent email"
            : r.stage === "shortlist"
              ? "Open email in Outbox"
              : "Shortlist & open Outbox"}
        </button>
      </div>
      <div className="actions">
        {(["rejected", "hold", "shortlist"] as Stage[]).map((stage, i) => (
          <button
            className={i === 2 ? "primary" : "outline"}
            key={stage}
            onClick={() =>
              submit({ kind: "review", stage, domains: [r.domain] })
            }
          >
            {["Reject", "Hold", "Shortlist"][i]} <kbd>{"RHA"[i]}</kbd>
          </button>
        ))}
      </div>
    </>
  );
}
function App({ initial }: { initial: State }) {
  const [scene, setScene] = useState(() =>
    Math.max(0, scenes.indexOf(localStorage.getItem("pr.scene") || "")),
  );
  const [motion, setMotion] = useState(
    () =>
      localStorage.getItem("pr.motion") !== "off" &&
      !matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [intro, setIntro] = useState(
    () => motion && localStorage.getItem("pr.intro") !== "off",
  );
  const [thread, setThread] = useState("");
  const [spectre, summon] = useState(false);
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const [welcome, play] = useState(intro);
  const stop = useCallback(() => play(false), []);
  function applyScene(i: number) {
    localStorage.setItem("pr.scene", scenes[i]);
    setScene(i);
  }
  const [state, save] = useState(initial),
    [page, go] = useState(
      connected && location.hash === "#conversations" ? 8 : 0,
    ),
    [overlay, show] = useState<Overlay>(null),
    [focus, select] = useState(""),
    [q, query] = useState(""),
    [filter, filterBy] = useState("all"),
    [chosen, pick] = useState<string[]>([]),
    [batch, scope] = useState(""),
    [collapsed, fold] = useState(false),
    [mobile, menu] = useState(false),
    [notice, say] = useState(""),
    [theme, setTheme] = useState(localStorage.getItem("nj.theme") || "dark");
  const [lookup, find] = useState("");
  const [outboxDomain, setOutboxDomain] = useState("");
  const timer = useRef(0),
    dirty = useRef(false),
    busy = useRef(false);
  const rows = rowsOf(state).sort(
      (a, b) =>
        Number(!!b.priority_reason && b.stage === "review") -
        Number(!!a.priority_reason && a.stage === "review"),
    ),
    todo = rows.filter((r) => r.stage === "review"),
    next = todo[0],
    selected = rows.find((x) => x.domain === focus);
  useEffect(() => {
    if (
      !connected ||
      overlay ||
      !rows.some(
        (r) =>
          r.delivery && ["scheduled", "sending"].includes(r.delivery.status),
      )
    )
      return;
    let live = true;
    const id = setInterval(async () => {
      try {
        const fresh = await load();
        if (live && !busy.current && fresh.rev > state.rev) save(fresh);
      } catch {
        /* A stopped local server cannot report progress. */
      }
    }, 3500);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [state, overlay]);
  const search = (r: Row) =>
    [r.company, r.domain, r.contact.name, r.country, r.problem, r.contact.email]
      .join(" ")
      .toLowerCase()
      .includes(q.trim().toLowerCase());
  const visible =
    page === 0
      ? [
          ...todo,
          ...rows.filter((r) => r.stage !== "review" && r.stage !== "rejected"),
        ].slice(0, 5)
      : rows.filter(
          (r) =>
            search(r) &&
            (!batch || r.batch.batch_id === batch) &&
            (page === 2
              ? r.stage === "review"
              : page === 3
                ? r.stage === "shortlist"
                : filter === "all" || filter === r.stage),
        );
  const matches = rows.filter((r) =>
    [r.company, r.domain, r.contact.name, r.problem, r.contact.email]
      .join(" ")
      .toLowerCase()
      .includes(lookup.trim().toLowerCase()),
  );
  const [now, tick] = useState(new Date());
  useEffect(() => {
    let timer = setInterval(() => tick(new Date()), 60000);
    return () => clearInterval(timer);
  }, []);
  const hour = now.getHours(),
    greeting = hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening";
  function notify(msg: string) {
    say(msg);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => say(""), 3200);
  }
  function switchTheme() {
    const val = theme === "dark" ? "light" : "dark";
    setTheme(val);
    localStorage.setItem("nj.theme", val);
  }
  function clean() {
    if (dirty.current && !confirm("Discard unsaved draft edits?")) return false;
    dirty.current = false;
    return true;
  }
  function close() {
    if (clean()) show(null);
  }
  function nav(i: number, f = "all", b = "") {
    setThread("");
    setOutboxDomain("");
    go(i);
    filterBy(f);
    scope(b);
    pick([]);
    query("");
    menu(false);
    show(null);
    window.scrollTo(0, 0);
  }
  function open(p: Row) {
    select(p.domain);
    show("Details");
  }
  function move(n: number) {
    if (!clean()) return;
    const list = selected && visible.includes(selected) ? visible : rows;
    open(list[(list.indexOf(selected!) + n + list.length) % list.length]);
  }
  async function perform(a: Action, prepareDomain?: string): Promise<boolean> {
    if (busy.current || (a.kind !== "draft" && !clean())) return false;
    busy.current = true;
    try {
      const updated = await persist(state, a);
      save(updated);
      dirty.current = false;
      pick([]);
      if (a.kind === "send_shortlisted" && overlay === "Details") show(null);
      if (a.kind === "restore") nav(1);
      if (a.kind === "import") nav(1, "all", a.batch.batch_id);
      if (a.kind === "review") {
        const follow =
          overlay === "Details" &&
          (page === 2 || page === 0) &&
          todo.find((r) => !a.domains.includes(r.domain));
        if (follow) open(follow);
        else show(null);
      }
      if (prepareDomain) {
        nav(6);
        setOutboxDomain(prepareDomain);
      }
      if (overlay === "Import prospects") show(null);
      notify(
        a.kind === "draft"
          ? "Draft saved"
          : a.kind === "import"
            ? "Batch imported"
            : a.kind === "review"
              ? "Review updated"
              : updated.activity[0].label.split(" · ")[0],
      );
      return true;
    } catch (e) {
      alert((e as Error).message);
      return false;
    } finally {
      busy.current = false;
    }
  }
  async function act(a: Action, prepareDomain?: string) {
    await perform(a, prepareDomain);
  }
  useEffect(() => {
    function handle(e: KeyboardEvent) {
      if (
        (e.metaKey || e.ctrlKey) &&
        e.key.toLowerCase() === "k" &&
        !overlay &&
        !welcome
      ) {
        e.preventDefault();
        find("");
        show("Search");
      }
      if (e.key === "Escape") menu(false);
    }
    const leave = (e: BeforeUnloadEvent) => {
      if (dirty.current) {
        e.preventDefault();
        e.returnValue = true;
      }
    };
    window.addEventListener("keydown", handle);
    window.addEventListener("beforeunload", leave);
    return () => {
      window.removeEventListener("keydown", handle);
      window.removeEventListener("beforeunload", leave);
    };
  }, [overlay, welcome]);
  const metric = (type: Stage) => rows.filter((r) => r.stage === type).length;
  const navItem = (i: number, Icon: typeof Star, count?: number) => (
    <button
      className={page === i ? "active" : ""}
      title={sections[i]}
      onClick={() => nav(i)}
    >
      <Icon />
      <span>{sections[i]}</span>
      {!!count && <em>{count}</em>}
    </button>
  );
  const activity = (limit = 100) => (
    <div className="card log">
      <div className="bar">
        <h3>Recent activity</h3>
        {page === 0 && (
          <button aria-label="All activity" onClick={() => nav(5)}>
            <ArrowUpRight />
          </button>
        )}
      </div>
      {!state.activity.length && (
        <p>Activity will appear after your first import.</p>
      )}
      {state.activity.slice(0, limit).map((e, i) => (
        <div className="event" key={i}>
          <span className="event-icon">
            <History />
          </span>
          <div>
            {e.label}
            <small>{fmt(e.time)}</small>
          </div>
        </div>
      ))}
    </div>
  );
  const table = (
    <div
      className={
        "card table" + (page === 3 && state.gmail ? " shortlist-table" : "")
      }
    >
      {page === 0 ? (
        <div className="bar">
          <h3>Priority prospects</h3>
          <button className="link" onClick={() => nav(1)}>
            View all <ArrowUpRight />
          </button>
        </div>
      ) : (
        <>
          <div className="bar tools">
            <div className="input">
              <Search />
              <input
                placeholder="Search prospects"
                value={q}
                onChange={(e) => {
                  query(e.target.value);
                  pick([]);
                }}
              />
            </div>
            {page === 3 &&
              state.gmail &&
              (!chosen.length ||
                visible.some(
                  (r) => chosen.includes(r.domain) && sendable(r),
                )) && (
                <SendGroup
                  rows={visible.filter(sendable)}
                  selected={visible.filter(
                    (r) => chosen.includes(r.domain) && sendable(r),
                  )}
                  gmail={state.gmail}
                  act={perform}
                />
              )}
            {page === 1 && (
              <select
                aria-label="Review status"
                value={filter}
                onChange={(e) => {
                  filterBy(e.target.value);
                  pick([]);
                }}
              >
                <option value="all">All statuses</option>
                {Object.entries(labels).map(([k, v]) => (
                  <option value={k} key={k}>
                    {v}
                  </option>
                ))}
              </select>
            )}
            {batch && (
              <button className="outline" onClick={() => nav(1)}>
                {batch} <X />
              </button>
            )}
          </div>
          {chosen.length > 0 && (
            <div className="bar tools">
              {chosen.length} selected{" "}
              {Object.entries(labels).map(([k, v]) => (
                <button
                  key={k}
                  onClick={() =>
                    act({ kind: "review", domains: chosen, stage: k as Stage })
                  }
                >
                  {v}
                </button>
              ))}
            </div>
          )}
        </>
      )}
      <div className="row head">
        {page !== 0 && (
          <input
            aria-label="Select all"
            type="checkbox"
            checked={!!visible.length && visible.length === chosen.length}
            onChange={(e) =>
              pick(e.target.checked ? visible.map((r) => r.domain) : [])
            }
          />
        )}
        <span>Company</span>
        <span>Contact</span>
        <span>Status</span>
        <span />
      </div>
      {visible.map((r) => (
        <div className="row" key={r.domain}>
          {page !== 0 && (
            <input
              type="checkbox"
              aria-label={"Select " + r.company}
              checked={chosen.includes(r.domain)}
              onChange={(e) =>
                pick(
                  e.target.checked
                    ? [...chosen, r.domain]
                    : chosen.filter((d) => r.domain !== d),
                )
              }
            />
          )}
          <button className="company" onClick={() => open(r)}>
            <Logo row={r} />
            <span>
              {r.priority_reason && (
                <span
                  title="Researcher’s top pick"
                  style={{ color: "var(--gold)" }}
                >
                  ★{" "}
                </span>
              )}
              {r.company}
              <small>
                {{ UK: "United Kingdom", USA: "United States" }[r.country] ||
                  r.country}
              </small>
            </span>
          </button>
          <span className="who">
            {r.contact.name}
            <small>
              {r.contact.route === "direct" ? "Direct email" : "Shared inbox"}
            </small>
          </span>
          <span className={"badge " + r.stage}>
            <i />
            {r.reported
              ? "Marked sent"
              : r.delivery
                ? r.delivery.status === "scheduled"
                  ? "Queued"
                  : r.delivery.status
                : state.gmail && sendable(r)
                  ? "Ready to send"
                  : r.approved
                    ? "Approved"
                    : labels[r.stage]}
          </span>
          {page === 3 && state.gmail && sendable(r) ? (
            <QuickSend
              rows={[r]}
              gmail={state.gmail}
              act={perform}
              label="Send"
              compact
            />
          ) : (
            <ChevronRight className="chev" />
          )}
        </div>
      ))}
      {!visible.length && (
        <div className="empty">
          <Feather />
          <h3>
            {rows.length ? "No matching prospects" : "Your workspace is ready"}
          </h3>
          {rows.length ? (
            <button onClick={() => nav(1)}>See all prospects</button>
          ) : (
            <button
              onClick={() => (connected ? nav(7) : show("Import prospects"))}
            >
              Import a research batch
            </button>
          )}
        </div>
      )}
    </div>
  );
  if (welcome) return <Detective onDone={stop} />;
  return (
    <div
      className={
        "app " +
        (motion ? "" : "still ") +
        theme +
        (collapsed ? " folded" : "") +
        (mobile ? " expanded" : "") +
        (page === 0 ? " home" : "")
      }
    >
      {mobile && (
        <button
          className="scrim"
          aria-label="Close menu"
          onClick={() => menu(false)}
        />
      )}
      <aside>
        <div className="brand">
          <Mark />
          <span>
            Prospect<b>R</b>
          </span>
          <button
            className="icon"
            aria-label="Toggle sidebar"
            onClick={() => (mobile ? menu(false) : fold(!collapsed))}
          >
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
          </button>
        </div>
        <button
          className="search"
          title="Search"
          onClick={() => {
            find("");
            menu(false);
            show("Search");
          }}
        >
          <Search />
          <span>Search</span>
          <kbd>⌘ K</kbd>
        </button>
        <Launcher
          launch={() => {
            menu(false);
            summon(true);
          }}
        />
        <nav>
          <div className="group">Workspace</div>
          {navItem(0, LayoutGrid)}
          {navItem(1, Building2)}
          {navItem(2, Inbox, todo.length)}
          {navItem(3, Star)}
          {navItem(
            6,
            Mail,
            rows.filter((r) => r.stage === "shortlist" && !r.reported).length,
          )}
          {connected && navItem(8, MessagesSquare)}
          {connected && navItem(9, ChartNoAxesCombined)}
          <div className="group">Research</div>
          {connected && navItem(7, FileJson)}
          {navItem(4, Layers3)}
          <button
            title="Research prompt"
            onClick={() => {
              show("Research prompt");
              menu(false);
            }}
          >
            <FileText />
            <span>Research prompt</span>
          </button>
          {navItem(5, History)}
        </nav>
        <div className="bottom">
          <button title="Switch theme" onClick={switchTheme}>
            {theme === "dark" ? <Sun /> : <Moon />}
            <span>{theme === "dark" ? "Light" : "Dark"} mode</span>
          </button>
          <button
            className="user"
            title="Preferences"
            onClick={() => {
              menu(false);
              show("Preferences");
            }}
          >
            <b>DS</b>
            <span>
              Denzel Shato<small>Personal workspace</small>
            </span>
            <Settings2 />
          </button>
        </div>
      </aside>
      <main>
        <div className="mobilebar">
          <button onClick={() => menu(true)}>
            <Menu />
          </button>
          <Mark />
          <span>
            Prospect<b>R</b>
          </span>
          <button
            onClick={() => (connected ? nav(7) : show("Import prospects"))}
          >
            <Upload />
          </button>
        </div>
        <header>
          {page === 0 && (
            <>
              <Scene id={scene} />
              <button
                className="switch-scene"
                aria-label="Change animated scene"
                title={"Change scene · " + scenes[scene]}
                onClick={() => {
                  const i = (scene + 1) % scenes.length;
                  applyScene(i);
                  notify(scenes[i]);
                }}
              >
                <Sparkle />
              </button>
            </>
          )}
          <div>
            <div className="eyebrow date">
              {page === 0 ? (
                <>
                  {hour >= 18 || hour < 5 ? <Moon /> : <Sunrise />}
                  {now.toLocaleDateString("en-GB", {
                    weekday: "long",
                    day: "numeric",
                    month: "long",
                    year: "numeric",
                  })}
                </>
              ) : (
                "ProspectR / Workspace"
              )}
            </div>
            <h1>
              {page === 0 ? (
                <>
                  Good {greeting}, Denzel<span>.</span>
                </>
              ) : (
                sections[page]
              )}
            </h1>
            <div className="subtitle">
              {page === 0 ? (
                next ? (
                  <>
                    You have{" "}
                    <strong>
                      {todo.length}{" "}
                      {todo.length === 1 ? "prospect" : "prospects"}
                    </strong>{" "}
                    ready for review.
                  </>
                ) : (
                  "Your review queue is clear."
                )
              ) : (
                [
                  "",
                  "All imported companies and contacts",
                  "Assess each opportunity and its evidence",
                  "Prospects selected for further consideration",
                  "Your original research imports",
                  "A history of your workspace changes",
                  state.gmail
                    ? "Send shortlisted emails individually or together"
                    : "Review shortlisted drafts and send manually in Gmail",
                  "Check new research against past outreach before importing",
                  "Track replies, delivery issues and your next conversations",
                  "Compare outreach results by research batch and review follow-ups",
                ][page]
              )}
            </div>
          </div>
          <button
            className="primary import"
            onClick={() =>
              page === 7
                ? show("Research prompt")
                : connected
                  ? nav(7)
                  : show("Import prospects")
            }
          >
            <Upload /> {page === 7 ? "New research batch" : "Import prospects"}
          </button>
        </header>
        {page === 0 && (
          <div className="stats card">
            {[Users, Inbox, Star, PauseCircle].map((Icon, i) => (
              <button
                key={i}
                onClick={() => nav([1, 2, 3, 1][i], i === 3 ? "hold" : "all")}
              >
                <span className={"statIcon s" + i}>
                  <Icon />
                </span>
                <div>
                  <small>
                    {
                      [
                        "Total prospects",
                        "To review",
                        "Shortlisted",
                        "On hold",
                      ][i]
                    }
                  </small>
                  <strong>
                    {
                      [
                        rows.length,
                        todo.length,
                        metric("shortlist"),
                        metric("hold"),
                      ][i]
                    }
                  </strong>
                </div>
                <ArrowUpRight className="up" />
              </button>
            ))}
          </div>
        )}
        {page === 0 ? (
          <div className="grid">
            {table}
            <div className="right">
              <div className="card next">
                <div className="eyebrow">
                  <Sparkle />
                  {next ? "Up next" : "Review queue"}
                </div>
                <h2>{next?.company || "All caught up"}</h2>
                <p>
                  {next?.problem || "Import a new batch to continue reviewing."}
                </p>
                {next && (
                  <div className="owner">
                    <span>
                      {next.contact.name
                        .split(" ")
                        .map((w) => w[0])
                        .slice(0, 2)}
                    </span>
                    <div>
                      {next.contact.name}
                      <small>{next.contact.role}</small>
                    </div>
                  </div>
                )}
                <button
                  className="primary wide"
                  onClick={() =>
                    next
                      ? open(next)
                      : connected
                        ? nav(7)
                        : show("Import prospects")
                  }
                >
                  {next ? "Review prospect" : "Import prospects"}
                  <ArrowRight />
                </button>
              </div>
              {activity(3)}
            </div>
          </div>
        ) : page === 9 ? (
          <Campaigns
            rows={rows}
            batches={state.batches}
            browse={(batch) => nav(1, "all", batch)}
            thread={(domain) => {
              nav(8);
              setThread(domain);
            }}
          />
        ) : page === 8 ? (
          <Conversations
            initialDomain={thread}
            revision={state.rev}
            rows={rows}
            outbox={() => nav(6)}
            review={() => nav(2)}
            act={act}
          />
        ) : page === 7 ? (
          <Research
            key={state.rev}
            state={state}
            act={act}
            prompt={() => show("Research prompt")}
          />
        ) : page === 6 ? (
          <Outbox
            initialDomain={outboxDomain}
            rows={rows}
            gmail={state.gmail}
            refresh={async () => {
              const fresh = await load();
              save((old) => (fresh.rev >= old.rev ? fresh : old));
            }}
            rev={state.rev}
            act={perform}
            open={open}
            browse={() => nav(1)}
          />
        ) : page === 5 ? (
          activity(state.activity.length)
        ) : page === 4 ? (
          <div className="card batches">
            {!state.batches.length && <p>Import a batch to get started.</p>}
            {state.batches.map((b) => (
              <button
                key={b.batch_id}
                onClick={() => nav(1, "all", b.batch_id)}
              >
                <Layers3 />
                <div>
                  {b.batch_id}
                  <small>
                    {b.researcher} · {fmt(b.research_date)}
                  </small>
                </div>
                <span>{b.items.length} prospects</span>
                <ChevronRight />
              </button>
            ))}
          </div>
        ) : (
          table
        )}
      </main>
      {spectre && (
        <Spectre
          host={host}
          state={state}
          rows={rows}
          page={sections[page]}
          current={overlay === "Details" ? selected : undefined}
          motion={motion}
          close={() => summon(false)}
          navigate={(i, row) => {
            if (
              busy.current ||
              (overlay && overlay !== "Details") ||
              dirty.current
            )
              return false;
            if (row) open(row);
            else nav(i);
            return true;
          }}
        />
      )}
      {overlay && (
        <Modal name={overlay} close={close}>
          <div ref={setHost} />
          {overlay === "Details" && !spectre && (
            <Launcher launch={() => summon(true)} />
          )}
          {overlay === "Details" && selected && (
            <Details
              key={selected.domain}
              row={selected}
              gmail={state.gmail}
              send={perform}
              submit={act}
              prepare={() => {
                if (selected.reported || selected.stage === "shortlist") {
                  if (clean()) {
                    nav(6);
                    setOutboxDomain(selected.domain);
                  }
                } else
                  void act(
                    {
                      kind: "review",
                      stage: "shortlist",
                      domains: [selected.domain],
                    },
                    selected.domain,
                  );
              }}
              move={move}
              dirty={(v) => (dirty.current = v)}
            />
          )}
          {overlay === "Import prospects" && (
            <Importer state={state} submit={act} />
          )}
          {overlay === "Search" && (
            <>
              <h2>Find a prospect</h2>
              <input
                autoFocus
                placeholder="Company, contact or problem"
                value={lookup}
                onChange={(e) => find(e.target.value)}
              />
              {!matches.length && <p>No matching prospects.</p>}
              {matches.map((r) => (
                <button
                  key={r.domain}
                  className="result"
                  onClick={() => {
                    find("");
                    open(r);
                  }}
                >
                  <Logo row={r} />
                  {r.company}
                  <ChevronRight />
                </button>
              ))}
            </>
          )}
          {overlay === "Research prompt" && <ResearchPrompt state={state} />}
          {overlay === "Preferences" && (
            <>
              <h2>Workspace</h2>
              {connected && (
                <button
                  className="outline"
                  onClick={async () => {
                    try {
                      const response = await fetch("/api/auth/logout", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        credentials: "same-origin",
                        body: "{}",
                      });
                      if (!response.ok) throw new Error("Sign-out failed.");
                      location.reload();
                    } catch (error) {
                      alert((error as Error).message);
                    }
                  }}
                >
                  Sign out
                </button>
              )}
              {connected && <SpectreKeySettings />}
              <h4>Overview illustration</h4>
              <div className="options">
                {scenes.map((title, i) => (
                  <button
                    key={title}
                    className="outline"
                    aria-pressed={i === scene}
                    onClick={() => {
                      applyScene(i);
                      nav(0);
                    }}
                  >
                    {i === scene && <Check />}
                    {title}
                  </button>
                ))}
              </div>
              <label>
                <input
                  type="checkbox"
                  checked={motion}
                  onChange={(e) => {
                    const on = e.target.checked;
                    setMotion(on);
                    localStorage.setItem("pr.motion", on ? "on" : "off");
                  }}
                />{" "}
                Animate the overview
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={intro}
                  disabled={!motion}
                  onChange={(e) => {
                    const on = e.target.checked;
                    setIntro(on);
                    localStorage.setItem("pr.intro", on ? "on" : "off");
                  }}
                />{" "}
                Play the detective intro on launch
              </label>
              <button
                className="outline replay"
                onClick={() => {
                  close();
                  play(true);
                }}
              >
                Replay detective intro
              </button>
              <h4>Local data</h4>
              {connected && state.batches.length === 0 && (
                <label className="drop">
                  Import standalone snapshot
                  <input
                    type="file"
                    accept=".json"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      e.target.value = "";
                      if (f)
                        try {
                          const data = JSON.parse(await f.text());
                          if (
                            confirm(
                              "Import " +
                                data.batches.length +
                                " batches? Draft approvals reset. Manually sent records stay locked.",
                            )
                          )
                            act({ kind: "restore", data });
                        } catch {
                          alert("Select an exported ProspectR snapshot.");
                        }
                    }}
                  />
                </label>
              )}
              {!connected && state.rev === 0 && (
                <label className="drop">
                  Restore previous review snapshot
                  <input
                    type="file"
                    accept=".json"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      e.target.value = "";
                      if (f)
                        try {
                          migrateReview(await f.text(), state);
                        } catch (err) {
                          alert((err as Error).message);
                        }
                    }}
                  />
                </label>
              )}
              <p>
                Denzel Shato ·{" "}
                {connected ? "Local SQLite database" : "Local browser storage"}
              </p>
              <p>
                {connected
                  ? "Your data stays on this machine."
                  : "Changes are saved in this browser only. Keep this file private and export your work before moving it."}{" "}
                Shortlisting does not approve or send email.
              </p>
              <button className="outline" onClick={switchTheme}>
                Switch to {theme === "dark" ? "light" : "dark"} mode
              </button>{" "}
              <button
                className="outline"
                onClick={() => {
                  const a = document.createElement("a");
                  a.href = URL.createObjectURL(
                    new Blob([JSON.stringify(state, null, 2)], {
                      type: "application/json",
                    }),
                  );
                  a.download = "prospectr-workspace.json";
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
                }}
              >
                <Download />
                Export snapshot
              </button>
            </>
          )}
        </Modal>
      )}
      {notice && (
        <div role="status" className="toast">
          <Check />
          {notice}
        </div>
      )}
    </div>
  );
}
function Login({ onLogin }: { onLogin: () => void }) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ password }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Sign-in failed.");
      setPassword("");
      onLogin();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 24, background: "#10100f", color: "#f4f0e8", fontFamily: "inherit" }}>
      <form onSubmit={submit} style={{ width: "min(100%, 390px)", padding: 32, border: "1px solid #38352f", borderRadius: 18, background: "#191816", boxShadow: "0 24px 80px #0008" }}>
        <div style={{ letterSpacing: ".22em", fontSize: 11, color: "#c5a878", marginBottom: 14 }}>PRIVATE WORKSPACE</div>
        <h1 style={{ fontSize: 32, margin: "0 0 8px" }}>ProspectR</h1>
        <p style={{ color: "#aaa49a", margin: "0 0 28px", lineHeight: 1.6 }}>Sign in to continue to your workspace.</p>
        <label htmlFor="owner-password" style={{ display: "block", fontSize: 13, marginBottom: 8 }}>Owner password</label>
        <input id="owner-password" type="password" autoComplete="current-password" autoFocus value={password} onChange={e => setPassword(e.target.value)} required style={{ boxSizing: "border-box", width: "100%", padding: "13px 14px", borderRadius: 9, border: "1px solid #514b40", background: "#11100f", color: "#fff", fontSize: 16, marginBottom: 16 }} />
        {error && <p role="alert" style={{ color: "#f0a09a", fontSize: 13 }}>{error}</p>}
        <button type="submit" disabled={busy || !password} style={{ width: "100%", padding: 13, border: 0, borderRadius: 9, background: "#c5a878", color: "#17130d", fontWeight: 700, cursor: "pointer" }}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </main>
  );
}

const root = createRoot(document.getElementById("root")!);
async function start() {
  try {
    if (!connected) {
      const state = await load();
      root.render(<App initial={state} />);
      return;
    }
    const response = await fetch("/api/auth/session", { credentials: "same-origin", cache: "no-store" });
    if (!response.ok) throw new Error("Could not verify your session.");
    const session = await response.json();
    if (!session.authenticated) {
      root.render(<Login onLogin={() => start()} />);
      return;
    }
    const state = await load();
    root.render(<App initial={state} />);
  } catch (error) {
    root.render(<p style={{ color: "white", padding: 30 }}>ProspectR could not load. {(error as Error).message}</p>);
  }
}
start();
