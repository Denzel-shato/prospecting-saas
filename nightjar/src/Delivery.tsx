import { useState } from "react";
import { type Row, type State, type Action } from "./store";
import { Clock, ShieldOff, Send } from "lucide-react";

const checks = {
  email_verified: "I verified the published address",
  contact_route_confirmed: "This contact route reaches the intended recipient",
  jurisdiction_cleared: "I checked the applicable outreach rules",
  recipient_type_cleared: "This recipient type is eligible",
  history_checked: "I checked prior contact and opt-outs",
};

export function Delivery({
  gmail: g,
  refresh,
  rows,
  act,
}: {
  refresh: () => Promise<void>;
  gmail: State["gmail"];
  rows: Row[];
  act: (a: Action) => Promise<void>;
}) {
  const [checkedSent, setCheckedSent] = useState(false);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [editing, set] = useState(false);
  const [due, time] = useState("");
  const [picked, pick] = useState<string[]>([]);
  const [address, email] = useState("");
  const ready = rows.filter(
    (r) => r.stage === "shortlist" && r.approved && !r.reported && !r.delivery,
  );
  const unapproved = rows.filter(
    (r) => r.stage === "shortlist" && !r.approved && !r.reported && !r.delivery,
  );
  const selected = ready.filter((r) => picked.includes(r.domain));
  const jobs = Array.from(
    new Set(
      rows
        .filter((r) => r.delivery && r.delivery.status !== "sent")
        .map((r) => r.delivery!.job),
    ),
  );
  return (
    <section className="dispatch card">
      <div className="obline">
        <strong>
          {g ? "Gmail delivery enabled" : "Gmail delivery paused"}
        </strong>
        {g && (
          <span>
            {g.readyRemaining} of {g.daily} available now · rolling 24h
          </span>
        )}
      </div>
      {!g && (
        <p>
          Direct sending is off. Approve a draft and open Gmail to send
          manually. To enable sending from ProspectR, stop this server and run{" "}
          <code>bash ~/ProspectR/nightjar/start-mac.sh</code> with your
          configured Gmail account. Previously confirmed jobs may resume.
        </p>
      )}
      {g ? (
        <>
          <p>
            From {g.sender} · Reply to {g.reply}
          </p>
          <div className="obline">
            <button
              disabled={!ready.length && !unapproved.length}
              className="outline"
              onClick={() => set(!editing)}
            >
              <Send />
              {editing ? "Close review" : "Advanced scheduling"}
            </button>
            {g.retryTest && !editing && (
              <label>
                <input
                  type="checkbox"
                  checked={checkedSent}
                  onChange={(e) => setCheckedSent(e.target.checked)}
                />
                {g.apiRecovery
                  ? "I enabled the Gmail API and checked that the test is missing from Gmail Sent"
                  : "I checked Sent in denzelshato.business@gmail.com and found no “ProspectR delivery test”"}
              </label>
            )}
            {(!g.ownerTest || g.retryTest) && !editing && (
              <button
                className="outline"
                disabled={
                  testing || !g.remaining || (g.retryTest && !checkedSent)
                }
                onClick={async () => {
                  const owner = "denzelshato.business@gmail.com";
                  if (
                    !confirm(
                      (g.apiRecovery
                        ? "Send a new delivery test to "
                        : g.retryTest
                          ? "The first result is unknown. A duplicate is possible. Send one more test to "
                          : "Send one real email to ") +
                        owner +
                        "?\nSubject: ProspectR delivery test\nThis uses one daily send. No prospects will be contacted.",
                    )
                  )
                    return;
                  setTesting(true);
                  setFeedback("");
                  try {
                    const res = await fetch("/api/owner-check", {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify(
                        g.retryTest
                          ? {
                              confirm: owner,
                              checkedSentAndMissing: checkedSent,
                              enabledAfter: g.apiRecovery || undefined,
                            }
                          : { confirm: owner },
                      ),
                    });
                    const result = await res.json();
                    if (res.ok && result.status === "sent") {
                      setTesting(false);
                      await refresh();
                      return;
                    }
                    setFeedback(
                      result.detail || "Check Gmail Sent and reload.",
                    );
                    await refresh();
                  } catch {
                    setFeedback(
                      "Connection interrupted. Check Gmail Sent before proceeding.",
                    );
                  }
                }}
              >
                {testing
                  ? feedback
                    ? "Test paused"
                    : "Sending test…"
                  : g.apiRecovery
                    ? "Test after enabling Gmail"
                    : g.retryTest
                      ? "Retry test once"
                      : "Send test to myself"}
              </button>
            )}
            <details>
              <summary>
                <ShieldOff /> Record opt-out
              </summary>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (confirm("Block future API delivery to " + address + "?"))
                    act({ kind: "suppress", email: address });
                }}
              >
                <input
                  required
                  type="email"
                  aria-label="Opt-out address"
                  value={address}
                  placeholder="recipient@example.com"
                  onChange={(e) => email(e.target.value)}
                />
                <button className="outline">Suppress address</button>
              </form>
            </details>
            {(g.ownerTest || feedback) && (
              <p role="status">
                {g.ownerTest === "sent"
                  ? "Gmail accepted your test. Look for “ProspectR delivery test” in Gmail."
                  : (g.testDetail ||
                      feedback ||
                      "The previous test has no confirmed Gmail message ID.") +
                    " Check Gmail Sent. No automatic retry." +
                    (feedback ? " Reload to refresh status." : "")}
              </p>
            )}
          </div>
          {editing && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                const items = selected.map((r, i) => ({
                  domain: r.domain,
                  source: data.get("source" + i),
                  checks: Object.fromEntries(
                    Object.keys(checks).map((k) => [k, data.has(k + i)]),
                  ),
                  message: {
                    domain: r.domain,
                    recipient: r.contact.email.trim().toLowerCase(),
                    subject: r.draft.subject,
                    body: body(r, g.footer),
                    sender_identity: g.sender,
                    reply_to: g.reply,
                  },
                }));
                const when = due ? new Date(due).toISOString() : "now";
                if (
                  items.length &&
                  confirm(
                    "Authorize Gmail to send " +
                      items.length +
                      " email(s) " +
                      (due ? new Date(due).toLocaleString() : "now") +
                      "?\nFrom " +
                      g.sender +
                      "\n" +
                      items
                        .map(
                          (x) =>
                            x.message.recipient + " — " + x.message.subject,
                        )
                        .join("\n"),
                  )
                )
                  act({ kind: "schedule", items, due: when, confirm: true });
              }}
            >
              {!!unapproved.length && (
                <details>
                  <summary>
                    Approve drafts for scheduled delivery ({unapproved.length})
                  </summary>
                  <p>
                    For sending later only. Immediate sends from Shortlist or
                    Outbox need no separate approval.
                  </p>
                  {unapproved.map((r) => (
                    <p key={r.domain}>
                      {r.company} · {r.contact.email}
                    </p>
                  ))}
                  <button
                    type="button"
                    className="outline"
                    onClick={() => {
                      if (
                        confirm(
                          "Approve these " +
                            unapproved.length +
                            " drafts for scheduling? Nothing will be sent.",
                        )
                      ) {
                        act({
                          kind: "approve",
                          domains: unapproved.map((r) => r.domain),
                        });
                      }
                    }}
                  >
                    Approve for scheduling
                  </button>
                </details>
              )}
              <h3>Select up to {g.limit} approved drafts</h3>
              {ready.map((r) => (
                <label key={r.domain}>
                  <input
                    type="checkbox"
                    checked={picked.includes(r.domain)}
                    disabled={
                      selected.length >= g.limit && !picked.includes(r.domain)
                    }
                    onChange={(e) =>
                      pick(
                        e.target.checked
                          ? [...picked, r.domain]
                          : picked.filter((x) => x !== r.domain),
                      )
                    }
                  />
                  {r.company} · {r.contact.email}
                </label>
              ))}
              {selected.map((r, i) => (
                <div className="proof" key={r.domain}>
                  <strong>
                    {r.contact.name} · {r.country} · {r.contact.route}
                  </strong>
                  <p>
                    <a
                      target="_blank"
                      rel="noreferrer"
                      href={r.contact.email_url}
                    >
                      {r.contact.email} ↗
                    </a>
                  </p>
                  <h3>{r.draft.subject}</h3>
                  <div className="obbody">{body(r, g.footer)}</div>
                  <input
                    required
                    minLength={3}
                    maxLength={500}
                    name={"source" + i}
                    aria-label={"Verification source for " + r.company}
                    placeholder="How did you verify this address?"
                  />
                  {Object.entries(checks).map(([k, title]) => (
                    <label key={k}>
                      <input type="checkbox" name={k + i} required />
                      {title}
                    </label>
                  ))}
                </div>
              ))}
              {!!selected.length && (
                <>
                  <label>
                    Send time ·{" "}
                    {Intl.DateTimeFormat().resolvedOptions().timeZone} · blank
                    for now
                    <input
                      type="datetime-local"
                      value={due}
                      onChange={(e) => time(e.target.value)}
                    />
                  </label>
                  <p>
                    Keep the Mac awake and the local server running. Jobs over
                    15 minutes late are blocked.
                  </p>
                  <button className="primary">
                    <Clock />
                    {due ? "Schedule" : "Send now"} ({selected.length})
                  </button>
                </>
              )}
            </form>
          )}
        </>
      ) : null}
      {jobs.map((job) => {
        const members = rows.filter((r) => r.delivery?.job === job);
        const d = members[0].delivery!;
        return (
          <div className="proof" key={job}>
            <div className="obline">
              <strong>
                {d.status} · {new Date(d.due).toLocaleString()}
              </strong>
              {["scheduled", "blocked"].includes(d.status) && (
                <button
                  className="outline"
                  onClick={() => {
                    if (
                      confirm(
                        "Cancel the whole batch of " + members.length + "?",
                      )
                    )
                      act({ kind: "cancel_delivery", job });
                  }}
                >
                  Cancel batch
                </button>
              )}
            </div>
            {members.map((r) => (
              <p key={r.domain}>
                {r.company} · {r.delivery?.outcome}
              </p>
            ))}
            {d.status === "blocked" && (
              <small>
                See Activity for details. Cancel and review before rescheduling.
              </small>
            )}
            {["hold", "sending"].includes(d.status) && (
              <small>
                If interrupted, inspect Gmail Sent. No automatic retry.
              </small>
            )}
          </div>
        );
      })}
    </section>
  );
}
function body(r: Row, footer: string) {
  return (
    r.draft.body +
    (/unsubscribe|opt[- ]out|stop receiving/i.test(r.draft.body) ? "" : footer)
  );
}
