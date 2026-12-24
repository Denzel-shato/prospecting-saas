import { Delivery } from "./Delivery";
import { QuickSend, SendGroup, finalBody } from "./QuickSend";
import { connected, type State } from "./store";
import { useState } from "react";
import { Check, ExternalLink, Mail, Undo2 } from "lucide-react";
import { load, type Action, type Row } from "./store";
import "./outbox.css";

function stamp(s: string) {
  return new Date(s).toLocaleString("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function Outbox({
  initialDomain,
  rows,
  gmail,
  refresh,
  rev,
  act,
  open,
  browse,
}: {
  initialDomain?: string;
  rows: Row[];
  refresh: () => Promise<void>;
  gmail: State["gmail"];
  rev: number;
  act: (a: Action) => Promise<boolean>;
  open: (r: Row) => void;
  browse: () => void;
}) {
  const all = rows.filter(
    (r) => r.stage === "shortlist" || r.reported || r.delivery,
  );
  const tabs = gmail
    ? ["Ready to send", "In progress", "Sent"]
    : ["Drafts", "Approved", "Sent"];
  const bucket = (r: Row) =>
    r.reported ? 2 : (gmail ? r.delivery : r.approved) ? 1 : 0;
  const initial = all.find((r) => r.domain === initialDomain);
  const [tab, change] = useState(() =>
    initial
      ? bucket(initial)
      : all.some((r) => bucket(r) === 0)
        ? 0
        : all.some((r) => bucket(r) === 1)
          ? 1
          : 0,
  );
  const [focus, select] = useState(initialDomain || "");
  const [picked, pick] = useState<string[]>([]);
  const list = all.filter((r) => bucket(r) === tab);
  const current = list.find((r) => r.domain === focus) || list[0];
  const eligible = list.filter(r => r.communication !== "awaiting");
  const selected = eligible.filter((r) => picked.includes(r.domain));
  function navigate(i: number) {
    change(i);
    select("");
    pick([]);
  }
  async function decide(kind: "approve" | "revoke" | "report", items: Row[]) {
    const names = items
      .map((r) => r.company + " • " + r.contact.email)
      .join("\n");
    const question =
      kind === "approve"
        ? "Approve these exact drafts? Check the addresses, prior contact and opt-outs first. Nothing will be sent."
        : kind === "report"
          ? "Already sent this in Gmail? This manual record locks the draft."
          : "Remove approval? Any Gmail drafts must be discarded separately.";
    if (!confirm(question + "\n\n" + names)) return;
    if (!(await act({ kind, domains: items.map((r) => r.domain) }))) return;
    pick([]);
    if (kind === "approve") {
      change(1);
      select(items[0].domain);
    } else if (kind === "report") {
      change(2);
      select(items[0].domain);
    }
  }
  async function compose(r: Row) {
    const win = window.open("about:blank", "_blank");
    if (!win) return alert("Allow pop-ups to open Gmail.");
    win.opener = null;
    try {
      if ((await load()).rev !== rev) throw Error();
      const params = new URLSearchParams({
        authuser: "denzelshato.business@gmail.com",
        view: "cm",
        fs: "1",
        to: r.contact.email,
        su: r.draft.subject,
        body: r.draft.body,
      });
      win.location.replace("https://mail.google.com/mail/?" + params);
    } catch {
      win.close();
      alert("Could not confirm current approval. Reload ProspectR.");
    }
  }
  return (
    <section className="ob">
      <p style={{ color: "var(--sub)" }}>
        {gmail
          ? "Send one shortlisted email or send them together."
          : "Shortlist → approve the draft → open Gmail, send there and mark sent."}
      </p>
      <div className="obbar">
        {tabs.map((title, i) => (
          <button
            key={title}
            aria-pressed={i === tab}
            onClick={() => navigate(i)}
          >
            {title} <b>{all.filter((r) => bucket(r) === i).length}</b>
          </button>
        ))}
      </div>
      {!current ? (
        <div className="empty card">
          <Mail />
          <h3>
            {
              (gmail
                ? [
                    "No emails ready to send",
                    "No deliveries in progress",
                    "No messages sent",
                  ]
                : [
                    "No drafts awaiting approval",
                    "No approved drafts",
                    "No messages marked sent",
                  ])[tab]
            }
          </h3>
          <button onClick={tab === 0 ? browse : () => navigate(tab - 1)}>
            {
              (gmail
                ? [
                    "Shortlist a prospect",
                    "View ready emails",
                    "View deliveries",
                  ]
                : [
                    "Shortlist a prospect",
                    "Review drafts",
                    "View approved drafts",
                  ])[tab]
            }
          </button>
        </div>
      ) : (
        <div className="obgrid">
          <div className="card oblist">
            {!tab && (
              <div className="obtools">
                <label>
                  <input
                    type="checkbox"
                    aria-label="Select all drafts"
                    checked={eligible.length > 0 && selected.length === eligible.length}
                    onChange={(e) =>
                      pick(e.target.checked ? eligible.map((r) => r.domain) : [])
                    }
                  />{" "}
                  All
                </label>
                {gmail ? (
                  <SendGroup
                    rows={eligible}
                    selected={selected}
                    gmail={gmail}
                    act={act}
                    done={() => {
                      pick([]);
                      change(1);
                    }}
                  />
                ) : (
                  <button
                    className="outline"
                    disabled={!selected.length}
                    onClick={() => decide("approve", selected)}
                  >
                    Approve selected ({selected.length})
                  </button>
                )}
              </div>
            )}
            <div className="obscroll">
              {list.map((r) => (
                <div
                  className="obrow"
                  key={r.domain}
                  data-active={current === r}
                >
                  {!tab && (
                    <input
                      type="checkbox"
                      aria-label={"Select " + r.company}
                      disabled={r.communication === "awaiting"}
                      checked={r.communication !== "awaiting" && picked.includes(r.domain)}
                      onChange={(e) =>
                        pick(
                          e.target.checked
                            ? [...picked, r.domain]
                            : picked.filter((d) => d !== r.domain),
                        )
                      }
                    />
                  )}
                  <button onClick={() => select(r.domain)}>
                    <strong>{r.company}</strong>
                    <small>
                      {r.contact.name} · {r.contact.route}
                    </small>
                    <span>{r.communication === "awaiting" ? "Awaiting communication review" : r.draft.subject}</span>
                  </button>
                </div>
              ))}
            </div>
          </div>
          <article className="card obmail">
            <div className="obline">
              <span className="eyebrow">{current.company}</span>
              <button className="link" onClick={() => open(current)}>
                {tab === 2 ? "View evidence" : "Evidence & edit"}{" "}
                <ExternalLink />
              </button>
            </div>
            <h2>{current.draft.subject}</h2>
            <div className="obto">
              {current.contact.name} · {current.contact.role}
              <br />
              <a
                href={current.contact.email_url}
                target="_blank"
                rel="noreferrer"
              >
                {current.contact.email} ↗
              </a>{" "}
              · {current.contact.route} · unverified
            </div>
            <div className="obbody">
              {gmail && !current.reported
                ? finalBody(current, gmail.footer)
                : current.draft.body}
            </div>
            <div className="obfoot">
              <small>
                {current.delivery
                  ? current.delivery.outcome === "sent"
                    ? "Gmail accepted · " +
                      stamp(current.reported!) +
                      " · " +
                      current.delivery.messageId
                    : "Delivery locked · " + current.delivery.status
                  : current.reported
                    ? "Manually marked sent · " + stamp(current.reported)
                    : gmail
                      ? "Ready to send"
                      : current.approved
                        ? "Approved " +
                          stamp(current.approved) +
                          (gmail
                            ? ""
                            : " · Check the sender and message in Gmail before sending. Opening Gmail puts the address and draft in the URL.")
                        : "Approval saves this draft locally. Check prior outreach and opt-outs before sending."}
              </small>
              {current.communication === "awaiting" && !current.reported ? <small>Generate and import a reviewed draft using Prompt 03 in Research.</small> : !tab && gmail ? (
                <QuickSend
                  rows={[current]}
                  gmail={gmail}
                  act={act}
                  label="Send email"
                  done={() => {
                    select(current.domain);
                    change(1);
                    pick([]);
                  }}
                />
              ) : !tab ? (
                <button
                  className="primary"
                  onClick={() => decide("approve", [current])}
                >
                  <Check /> Approve draft
                </button>
              ) : tab === 1 && !current.delivery ? (
                <div className="obline">
                  <button
                    className="outline"
                    onClick={() => decide("revoke", [current])}
                  >
                    <Undo2 />
                    Revoke
                  </button>
                  <button
                    className="outline"
                    onClick={() => decide("report", [current])}
                  >
                    Mark sent
                  </button>
                  {!gmail && (
                    <button
                      className="primary"
                      onClick={() => compose(current)}
                    >
                      Open Gmail <ExternalLink />
                    </button>
                  )}
                </div>
              ) : null}
            </div>
          </article>
        </div>
      )}
      {connected && (
        <div className="obdelivery">
          <Delivery
            refresh={refresh}
            key={rev}
            gmail={gmail}
            rows={rows}
            act={async (a) => {
              await act(a);
            }}
          />
        </div>
      )}
    </section>
  );
}
