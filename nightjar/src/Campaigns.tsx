import { useEffect, useState } from "react";
import { ArrowUpRight, ChevronRight, Clock, RefreshCw } from "lucide-react";
import type { Row, Batch } from "./store";
import type { Mailbox } from "./Conversations";
import "./campaigns.css";

import { type Thread, reply, issue, rate } from "./campaignStats";
const date = (ts: number) =>
  new Date(ts).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
const filters = [
  "Due now",
  "Upcoming",
  "Replied",
  "Delivery issues",
  "Followed up",
  "All contacted",
];

export function Campaigns({
  rows,
  batches,
  thread,
  browse,
}: {
  rows: Row[];
  batches: Batch[];
  thread: (domain: string) => void;
  browse: (batch: string) => void;
}) {
  const [box, setBox] = useState<Mailbox>(),
    [error, fail] = useState(false),
    [selected, select] = useState(""),
    [filter, choose] = useState(0),
    [revision, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let busy = false;
    async function read() {
      if (busy) return;
      busy = true;
      try {
        const res = await fetch("/api/mail", {
          signal: controller.signal,
          cache: "no-store",
        });
        if (!res.ok) throw Error();
        const result = await res.json();
        if (!controller.signal.aborted) {
          setBox(result);
          fail(false);
        }
      } catch {
        if (!controller.signal.aborted) fail(true);
      } finally {
        busy = false;
      }
    }
    read();
    const id = setInterval(() => {
      if (!document.hidden) read();
    }, 30000);
    return () => {
      controller.abort();
      clearInterval(id);
    };
  }, [revision]);
  if (error)
    return (
      <section className="card cp">
        <p role="alert">Couldn’t load campaign results.</p>
        <button className="outline" onClick={() => refresh(revision + 1)}>
          Try again
        </button>
      </section>
    );
  if (!box) return <p role="status">Loading campaign results…</p>;
  if (!batches.length)
    return (
      <section className="card cp">
        <h2>No campaigns yet</h2>
        <p>
          Import your first research batch to start tracking its outreach here.
        </p>
      </section>
    );
  const now = Date.now(),
    byDomain = new Map(rows.map((r) => [r.domain, r]));
  const groups = new Map<string, Thread[]>();
  for (const c of box.conversations) {
    const id = byDomain.get(c.domain)?.batch.batch_id;
    if (!id) continue;
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id)!.push(c);
  }
  const all = selected ? groups.get(selected) || [] : box.conversations;
  const members = selected
    ? rows.filter((r) => r.batch.batch_id === selected)
    : rows;
  const subsets = [
    all.filter((c) => !c.paused && c.due <= now),
    all.filter((c) => !c.paused && c.due > now),
    all.filter(reply),
    all.filter(issue),
    all.filter((c) => !!c.followed),
    all,
  ];
  const list = [...subsets[filter]].sort((a, b) =>
    filter < 2 ? a.due - b.due : b.stamp - a.stamp,
  );
  const stale =
    !box.connected ||
    !!box.error ||
    !box.checked ||
    now - box.checked * 1000 > 600000;
  const stages = [
    "Contacted",
    "Interested",
    "Meeting",
    "Proposal",
    "Won",
    "Closed",
  ];
  return (
    <section className="campaigns">
      <div className="cp-line">
        <select
          aria-label="Campaign"
          value={selected}
          onChange={(e) => select(e.target.value)}
        >
          <option value="">All campaigns</option>
          {batches.map((b) => (
            <option key={b.batch_id} value={b.batch_id}>
              {b.batch_id}
            </option>
          ))}
        </select>
        <span>
          {box.checked
            ? "Last mailbox check " +
              new Date(box.checked * 1000).toLocaleString("en-GB")
            : "No mailbox check recorded"}
        </span>
        <button
          className="outline"
          title="Reload saved results"
          onClick={() => refresh(revision + 1)}
        >
          <RefreshCw /> Refresh
        </button>
      </div>
      <div className="card cp-metrics">
        {[
          [
            "Initial sends",
            all.length,
            "of " + members.length + " prospects",
            5,
          ],
          [
            "Reply rate",
            rate(subsets[2].length, all.length),
            subsets[2].length +
              (subsets[2].length === 1
                ? " confirmed reply"
                : " confirmed replies"),
            2,
          ],
          ["Due now", subsets[0].length, subsets[1].length + " upcoming", 0],
          ["Delivery issues", subsets[3].length, "including delays", 3],
        ].map(([label, value, hint, id]) => (
          <button
            key={label}
            onClick={() => choose(Number(id))}
            aria-pressed={filter === id}
          >
            <span className="eyebrow">{label}</span>
            <strong>{value}</strong>
            <span>{hint}</span>
          </button>
        ))}
      </div>
      <div className="cp-stages">
        {stages.map((stage) => (
          <span key={stage}>
            {stage}
            <b>{all.filter((c) => c.stage === stage).length}</b>
          </span>
        ))}
      </div>
      <div className="card cp">
        <div className="cp-line">
          <h2>Outreach queue</h2>
          <select
            aria-label="Outreach queue"
            value={filter}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {filters.map((f, i) => (
              <option key={f} value={i}>
                {f} ({subsets[i].length})
              </option>
            ))}
          </select>
        </div>
        {stale && (
          <p className="cp-warning">
            <Clock />
            Mailbox data may be incomplete. Check Gmail for replies and opt-outs
            before following up.
          </p>
        )}
        {!list.length && (
          <p className="cp-empty">
            {!all.length
              ? "No recorded sends yet. Sent and manually marked prospects will appear here."
              : filter === 0
                ? "No follow-ups due right now."
                : "No matching conversations."}
          </p>
        )}
        {list.map((c) => (
          <button
            className="cp-row"
            key={c.domain}
            onClick={() => thread(c.domain)}
          >
            <span>
              {byDomain.get(c.domain)?.company || c.domain}
              <small>{c.email}</small>
            </span>
            <span>
              {c.stage}
              <small>{c.replies.at(-1)?.kind || "No recorded reply"}</small>
            </span>
            <span>
              {c.followed
                ? "Followed up " + date(c.followed)
                : c.paused
                  ? "Reminder paused"
                  : "Due " + date(c.due)}
            </span>
            <ChevronRight />
          </button>
        ))}
      </div>
      <div className="card cp">
        <div className="cp-line">
          <h2>Campaign comparison</h2>
          {selected && (
            <button className="link" onClick={() => select("")}>
              Clear filter
            </button>
          )}
        </div>
        <p>
          Each research batch counts as one campaign. Reply rate counts each
          contacted company once and excludes automated and unconfirmed replies.
        </p>
        <div className="cp-scroll">
          <div className="cp-grid eyebrow">
            <span>Batch</span>
            <span>Contacted</span>
            <span>Replied</span>
            <span>Followed up</span>
            <span>Won</span>
            <span />
          </div>
          {batches.map((b) => {
            const group = groups.get(b.batch_id) || [],
              replies = group.filter(reply).length;
            return (
              <div className="cp-grid" key={b.batch_id}>
                <button
                  aria-pressed={selected === b.batch_id}
                  onClick={() => select(b.batch_id)}
                >
                  {b.batch_id}
                </button>
                <span>
                  {group.length} / {b.items.length}
                </span>
                <span>
                  {replies} · {rate(replies, group.length)}
                </span>
                <span>{group.filter((c) => c.followed).length}</span>
                <span>{group.filter((c) => c.stage === "Won").length}</span>
                <button
                  title={"View prospects in " + b.batch_id}
                  onClick={() => browse(b.batch_id)}
                >
                  <ArrowUpRight />
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
