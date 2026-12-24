import { useState } from "react";
import { Send } from "lucide-react";
import { type Row, type State, type Action } from "./store";

export const sendable = (r: Row) =>
  r.stage === "shortlist" && !r.reported && !r.delivery && r.communication !== "awaiting";

export function finalBody(r: Row, footer: string) {
  const body = r.draft.body.replace(/^[ \t]*If you[’\']d prefer no further emails from me, just let me know\.[ \t]*(?:\r?\n|$)/gim, "").trimEnd();
  return body + (/unsubscribe|opt[- ]out|stop receiving/i.test(body) ? "" : footer);
}

export function QuickSend({
  rows,
  gmail: g,
  act,
  label,
  done,
  compact,
}: {
  rows: Row[];
  gmail: State["gmail"];
  act: (a: Action) => Promise<boolean>;
  label: string;
  done?: () => void;
  compact?: boolean;
}) {
  const [sending, setSending] = useState(false);
  const eligible = rows.length > 0 && rows.every(sendable);
  if (!g) return null;
  const available = g.readyRemaining;
  return (
    <button
      className={compact ? "primary short-send" : "primary"}
      aria-label={compact ? "Send email to " + rows[0]?.company : undefined}
      disabled={sending || !eligible || rows.length > available}
      title={
        rows.length > available
          ? "Only " + available + " sends available now"
          : undefined
      }
      onClick={async () => {
        const items = rows.map((r) => ({
          domain: r.domain,
          message: {
            domain: r.domain,
            recipient: r.contact.email.trim().toLowerCase(),
            subject: r.draft.subject,
            body: finalBody(r, g.footer),
            sender_identity: g.sender,
            reply_to: g.reply,
          },
        }));
        if (
          !confirm(
            "Send " +
              items.length +
              (items.length === 1 ? " email" : " emails") +
              " now?\n" +
              "From: " +
              g.sender +
              "\nReply to: " +
              g.reply +
              "\n\n" +
              items
                .map((x) => x.message.recipient + " — " + x.message.subject)
                .join("\n") +
              "\n\nBy confirming, I approve these drafts and confirm I checked the published addresses, contact routes, applicable outreach rules, recipient eligibility, prior contact and opt-outs. Each recipient gets a separate email.",
          )
        )
          return;
        setSending(true);
        try {
          if (
            await act({
              kind: "send_shortlisted",
              items,
              confirm: true,
              checks_confirmed: true,
            })
          )
            done?.();
        } finally {
          setSending(false);
        }
      }}
    >
      <Send /> {sending ? "Submitting…" : label}
    </button>
  );
}

export function SendGroup({
  rows,
  selected,
  gmail,
  act,
  done,
}: {
  rows: Row[];
  selected: Row[];
  gmail: State["gmail"];
  act: (a: Action) => Promise<boolean>;
  done?: () => void;
}) {
  if (!gmail || !rows.length) return null;
  const remaining = gmail.readyRemaining;
  const chosen = (selected.length ? selected : rows).filter(sendable);
  const limited = !selected.length && chosen.length > remaining;
  const batch = limited ? chosen.slice(0, remaining) : chosen;
  return (
    <div className="quickgroup">
      <QuickSend
        rows={batch}
        gmail={gmail}
        act={act}
        done={done}
        label={
          selected.length
            ? "Send selected (" + batch.length + ")"
            : limited && remaining > 0
              ? "Send next " + remaining
              : "Send all (" + batch.length + ")"
        }
      />
      {chosen.length > remaining && (
        <small>
          {remaining} available now · {chosen.length - remaining} remain unsent
        </small>
      )}
    </div>
  );
}
