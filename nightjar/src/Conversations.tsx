import { useState, useEffect, useRef } from "react";
import {
  RefreshCw,
  MessagesSquare,
  ExternalLink,
  MailCheck,
  ShieldCheck,
  Clock,
  ArrowRight,
} from "lucide-react";
import type { Row, Action } from "./store";
import "./conversations.css";

type Message = {
  kind: string;
  stamp: number;
  title: string;
  body: string;
  thread: string;
};
type Conversation = {
  stage: string;
  domain: string;
  email: string;
  paused: boolean;
  suppressed: boolean;
  due: number;
  followed?: number | null;
  draft: string;
  subject: string;
  body: string;
  thread: string;
  stamp: number;
  replies: Message[];
};
export type Mailbox = {
  connected: boolean;
  enabled: boolean;
  busy: boolean;
  checked: number | null;
  error: string | null;
  conversations: Conversation[];
};
const stages = [
  "Contacted",
  "Interested",
  "Meeting",
  "Proposal",
  "Won",
  "Closed",
];
const filters = ["All", "Replies", "Delivery issues", "Follow-ups"];
const format = (n: number) =>
  new Date(n).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
const delivery = (m: Message) =>
  ["Bounce", "Delayed", "Check delivery"].includes(m.kind);
const last = (c: Conversation) => c.replies.at(-1)?.stamp || c.stamp;
function Thread({ id }: { id: string }) {
  return id && /^[a-z0-9]+$/i.test(id) ? (
    <a
      href={
        "https://mail.google.com/mail/u/?authuser=denzelshato.business%40gmail.com#all/" +
        id
      }
      target="_blank"
      rel="noreferrer"
    >
      View in Gmail <ExternalLink />
    </a>
  ) : null;
}
export function Conversations({
  initialDomain,
  rows,
  outbox,
  review,
  act,
  revision,
}: {
  initialDomain?: string;
  rows: Row[];
  revision: number;
  outbox: () => void;
  review: () => void;
  act: (a: Action) => Promise<void>;
}) {
  const [box, update] = useState<Mailbox>();
  const [filter, setFilter] = useState(0);
  const [focus, select] = useState(initialDomain || "");
  const [pending, wait] = useState(false);
  const [error, fail] = useState("");
  const [query, search] = useState("");
  const serial = useRef(0);
  async function run(action?: Record<string, unknown>) {
    const id = ++serial.current;
    if (action) wait(true);
    try {
      const res = await fetch(
        "/api/mail",
        action
          ? {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(action),
            }
          : {},
      );
      const value = await res.json();
      if (!res.ok) throw Error(value.detail || "Reload ProspectR.");
      if (id !== serial.current) return;
      if (action?.kind === "connect") {
        location.assign(value.url);
        return;
      }
      update(value);
      if (action) fail("");
    } catch (e) {
      if (id === serial.current) fail((e as Error).message);
    } finally {
      if (action) wait(false);
    }
  }
  useEffect(() => {
    if (pending) return;
    run();
    const timer = setInterval(() => {
      if (!document.hidden) run();
    }, 30000);
    return () => clearInterval(timer);
  }, [pending, revision]);
  const all = box?.conversations || [];
  const find = (c: Conversation) => rows.find((r) => r.domain === c.domain);
  const matches = (c: Conversation, i: number) =>
    [
      true,
      c.replies.some((m) => !delivery(m)),
      c.replies.some(delivery),
      !c.paused && Date.now() >= c.due,
    ][i];
  const list = all
    .filter(
      (c) =>
        matches(c, filter) &&
        [c.email, c.subject, c.stage, find(c)?.company, find(c)?.contact.name]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort((a, b) => last(b) - last(a));
  const current = list.find((c) => c.domain === focus) || list[0];
  const row = current && find(current);
  return (
    <section className="inbox">
      {error && <p role="alert">{error}</p>}
      {box && (
        <>
          <div className="card connection obline">
            <div>
              <div className="eyebrow">
                <ShieldCheck />{" "}
                {box.connected
                  ? "Read-only Gmail connected"
                  : "Manual tracking"}
              </div>
              <p>
                {box.connected
                  ? box.error ||
                    (box.busy
                      ? "Checking Gmail…"
                      : box.checked
                        ? "Last check " +
                          format(box.checked * 1000) +
                          " · checks every 5 minutes"
                        : "Ready for first check")
                  : "Connect Gmail to detect replies and delivery notices for sent prospects."}
              </p>
            </div>
            {box.connected ? (
              <div className="obline">
                <button
                  className="link"
                  disabled={pending || box.busy}
                  onClick={() => {
                    if (
                      confirm(
                        "Remove the local reader token? Saved conversations stay on this Mac. Sending is unchanged.",
                      )
                    )
                      run({ kind: "disconnect" });
                  }}
                >
                  Disconnect
                </button>
                <button
                  className="outline"
                  disabled={pending || box.busy}
                  onClick={() => run({ kind: "sync" })}
                >
                  <RefreshCw />
                  {pending || box.busy ? "Checking…" : "Sync now"}
                </button>
              </div>
            ) : (
              <button
                className="primary"
                disabled={pending || !box.enabled}
                onClick={() => {
                  if (
                    confirm(
                      "Google read-only permission covers your mailbox. ProspectR searches for tracked recipients and delivery notices. Matching text is stored locally. Continue to Google as denzelshato.business@gmail.com?",
                    )
                  )
                    run({ kind: "connect" });
                }}
              >
                <MailCheck />
                Connect inbox
              </button>
            )}
          </div>
          <div className="obbar">
            {filters.map((f, i) => (
              <button
                key={f}
                aria-pressed={filter === i}
                onClick={() => {
                  setFilter(i);
                  select("");
                  search("");
                }}
              >
                {f} <b>{all.filter((c) => matches(c, i)).length}</b>
              </button>
            ))}
          </div>
          {!all.length ? (
            <div className="card startThread">
              <MessagesSquare />
              <h2>Waiting for your first outreach</h2>
              <p>
                Sent prospects appear here automatically. Your Gmail test and
                unsent drafts stay out of the pipeline.
              </p>
              <div className="obline">
                <button className="primary" onClick={review}>
                  Review prospects <ArrowRight />
                </button>
                <button className="outline" onClick={outbox}>
                  Open Outbox
                </button>
              </div>
            </div>
          ) : (
            <div className="obgrid">
              <div className="card oblist">
                <div className="obtools">
                  <input
                    type="search"
                    placeholder="Find a conversation"
                    aria-label="Find a conversation"
                    value={query}
                    onChange={(e) => search(e.target.value)}
                  />
                </div>
                <div className="obscroll">
                  {list.map((c) => (
                    <div
                      className="obrow"
                      key={c.domain}
                      data-active={current === c}
                    >
                      <button onClick={() => select(c.domain)}>
                        <strong>{find(c)?.company || c.domain}</strong>
                        <small>
                          {c.replies.at(-1)?.kind || "Awaiting reply"} ·{" "}
                          {format(last(c))}
                        </small>
                        <span>
                          {c.stage} · {c.subject}
                        </span>
                      </button>
                    </div>
                  ))}
                  {!list.length && (
                    <p className="obtools">No matching conversations</p>
                  )}
                </div>
              </div>
              {current && (
                <article className="card obmail">
                  <div className="obline">
                    <span className="eyebrow">
                      {row?.company || current.domain}
                    </span>
                    <select
                      aria-label="Pipeline stage"
                      value={current.stage}
                      disabled={pending}
                      onChange={(e) =>
                        run({
                          kind: "stage",
                          domain: current.domain,
                          stage: e.target.value,
                        })
                      }
                    >
                      {stages.map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                    </select>
                  </div>
                  <h2>{current.subject}</h2>
                  <div className="obto">
                    {row?.contact.name} · {current.email}
                  </div>
                  <details className="letter" open={!current.replies.length}>
                    <summary>Sent · {format(current.stamp)}</summary>
                    <div>{current.body}</div>
                    <Thread id={current.thread} />
                  </details>
                  {current.replies.map((m, i) => (
                    <section key={i} className="letter">
                      <div className="obline">
                        <strong>{m.kind}</strong>
                        <small>{format(m.stamp)}</small>
                      </div>
                      <h4>{m.title}</h4>
                      {m.body && <div>{m.body}</div>}
                      <Thread id={m.thread} />
                    </section>
                  ))}
                  <div className="obline">
                    <select
                      aria-label="Record manually"
                      disabled={pending}
                      value=""
                      onChange={(e) => {
                        const event = e.target.value;
                        if (
                          confirm("Record " + event + " and pause follow-ups?")
                        )
                          run({ kind: "event", event, domain: current.domain });
                      }}
                    >
                      <option value="" disabled>
                        Record manually
                      </option>
                      {["Reply", "Auto-reply", "Bounce"].map((k) => (
                        <option key={k}>{k}</option>
                      ))}
                    </select>
                    {box.enabled && (
                      <button
                        className="link"
                        onClick={() => {
                          if (
                            confirm(
                              "Block future delivery to " + current.email + "?",
                            )
                          )
                            act({ kind: "suppress", email: current.email });
                        }}
                      >
                        Record opt-out
                      </button>
                    )}
                  </div>
                  <div className="follow">
                    <div className="eyebrow">
                      <Clock />
                      {current.followed
                        ? "Follow-up recorded · " + format(current.followed)
                        : current.paused
                          ? "Follow-up paused"
                          : Date.now() >= current.due
                            ? "Follow-up due"
                            : "Follow up " + format(current.due)}
                    </div>
                    {current.paused ? (
                      <p>
                        {current.followed
                          ? "Marked sent manually. No more reminders."
                          : current.suppressed
                            ? "This address is suppressed."
                            : "Review the conversation before taking further action."}
                      </p>
                    ) : (
                      <>
                        <p>
                          {!box.connected ||
                          box.error ||
                          !box.checked ||
                          Date.now() - box.checked * 1000 > 600000
                            ? "Check Gmail for replies before following up. "
                            : ""}
                          Draft only. Nothing is sent automatically.
                        </p>
                        <form
                          key={current.domain + current.draft}
                          onSubmit={(e) => {
                            e.preventDefault();
                            run({
                              kind: "draft",
                              domain: current.domain,
                              body: new FormData(e.currentTarget).get("body"),
                            });
                          }}
                        >
                          <textarea
                            name="body"
                            aria-label="Follow-up draft"
                            rows={6}
                            maxLength={1500}
                            defaultValue={
                              current.draft ||
                              "Hi " +
                                (row?.contact.name.split(" ")[0] || "there") +
                                ",\n\nI’m following up on my note about “" +
                                current.subject +
                                "”. Has your team found a way around this, or would a brief conversation still be useful?\n\nDenzel Shato"
                            }
                          />
                          <button className="outline" disabled={pending}>
                            Save draft
                          </button>
                        </form>
                        <div className="reminder-actions">
                          <select
                            aria-label="Postpone follow-up"
                            value=""
                            disabled={pending}
                            onChange={(e) => {
                              const days = Number(e.target.value);
                              if (days)
                                run({
                                  kind: "snooze",
                                  days,
                                  domain: current.domain,
                                  due: current.due,
                                });
                            }}
                          >
                            <option value="">Postpone…</option>
                            {[1, 3, 7].map((days) => (
                              <option key={days} value={days}>
                                {days} day{days === 1 ? "" : "s"} later
                              </option>
                            ))}
                          </select>
                          <button
                            className="outline"
                            disabled={pending}
                            onClick={() => {
                              if (
                                confirm(
                                  "Already sent a follow-up to " +
                                    current.email +
                                    " outside ProspectR? This closes the reminder. No email will be sent.",
                                )
                              ) {
                                run({
                                  kind: "followed",
                                  domain: current.domain,
                                  due: current.due,
                                  confirm: true,
                                });
                              }
                            }}
                          >
                            Mark follow-up sent
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                </article>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}
