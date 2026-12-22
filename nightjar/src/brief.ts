import { campaignBrief, reply } from "./campaignStats";
import type { Row, State } from "./store";
import type { Mailbox } from "./Conversations";
export type Answer = {
  text: string;
  row?: Row;
  page?: number;
  choices?: Row[];
};
const norm = (x: string) =>
  x
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f'’]/g, "")
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
const pages = [
  "overview|dashboard|home",
  "prospects|companies",
  "review queue|queue",
  "shortlist",
  "batches",
  "activity",
  "outbox",
  "research inbox|research",
  "conversations|inbox",
  "campaigns|campaign tracking|campaign results",
];
function matches(q: string, rows: Row[]) {
  const names = rows.map((row) => ({
    row,
    keys: [
      row.company,
      row.domain,
      row.domain.split(".")[0],
      row.contact.name,
      row.company.replace(/\s+(limited|ltd|inc|llc)\.?$/i, ""),
    ]
      .map(norm)
      .filter((x) => x.length > 1),
  }));
  const exactDomain = names.filter((n) =>
    (" " + q + " ").includes(" " + norm(n.row.domain) + " "),
  );
  if (exactDomain.length) return exactDomain.map((n) => n.row);
  const hit = names.filter((n) =>
    n.keys.some((key) => (" " + q + " ").includes(" " + key + " ")),
  );
  if (hit.length) {
    const exact = hit.filter((n) => q.endsWith(norm(n.row.company)));
    return (exact.length === 1 ? exact : hit).map((n) => n.row);
  }
  const part = q
    .replace(
      /^(please )?(pull up|find|look up|show me|open|tell me about|search for|show|bring up) (the )?/,
      "",
    )
    .replace(/ (please|for me)$/, "");
  return part.length > 1
    ? names
        .filter((n) =>
          n.keys.some(
            (x) =>
              x.includes(part) ||
              x.replaceAll(" ", "") === part.replaceAll(" ", ""),
          ),
        )
        .map((n) => n.row)
    : [];
}
export function brief(
  input: string,
  rows: Row[],
  s: State,
  current: Row | undefined,
  page: string,
  online: boolean,
  box?: Mailbox,
): Answer {
  const q = norm(input)
    .replace(/^(hey )?(spectre|specter) /, "")
    .replace(/^(can|could|would) you (please )?/, "");
  const review = rows.filter((r) => r.stage === "review"),
    short = rows.filter((r) => r.stage === "shortlist");
  const pending = short.filter(
    (r) => !r.approved && !r.delivery && !r.reported,
  );
  const approved = short.filter(
    (r) => r.approved && !r.delivery && !r.reported,
  );
  const sent = rows.filter((r) => r.reported || r.delivery?.outcome === "sent");
  const scheduled = rows.filter((r) => r.delivery?.status === "scheduled");
  const pipeline =
    rows.length +
    " prospects. " +
    review.length +
    " to review, " +
    short.length +
    " shortlisted, " +
    rows.filter((r) => r.stage === "hold").length +
    " on hold and " +
    rows.filter((r) => r.stage === "rejected").length +
    " rejected.";
  const out =
    pending.length +
    " need approval, " +
    approved.length +
    " approved and unscheduled, " +
    scheduled.length +
    " scheduled, " +
    sent.length +
    " recorded as sent.";
  const threads = box?.conversations || [];
  const replies = threads.filter(reply);
  const due = threads.filter((c) => !c.paused && c.due <= Date.now());
  const mail = box?.checked
    ? "Last mailbox check " +
      new Date(box.checked * 1000).toLocaleString("en-GB") +
      ". " +
      replies.length +
      " threads with replies, " +
      due.length +
      " follow-ups due." +
      (box.error || !box.connected ? " Sync unavailable." : "")
    : "No verified mailbox check available.";
  const list = (items: Row[], label: string) => ({
    text:
      items.length +
      " " +
      label +
      ". " +
      items
        .slice(0, 4)
        .map((r) => r.company)
        .join(", "),
    choices: items.slice(0, 6),
  });
  if (
    /^(please )?(send|email|approve|delete|schedule|reject|edit|mark|cancel|remove|import|move |change |reply to)\b/.test(
      q,
    )
  )
    return {
      text: "I can inspect records and open pages. Changes and sending require your manual approval.",
    };
  const i = pages.findIndex((p) =>
    new RegExp(
      "^(please )?((show me|navigate to|take me to|open|switch to|go to|show|pull up) (my |the )?)?(" +
        p +
        ")( page)?$",
    ).test(q),
  );
  if (i >= 0)
    return !online && (i === 7 || i === 8 || i === 9)
      ? { text: "Start the local server to use that section." }
      : {
          page: i,
          text:
            "Opening " +
            pages[i].split("|")[0] +
            ". " +
            (i === 9
              ? campaignBrief(box)
              : i === 6
                ? out
                : i === 8
                  ? mail
                  : i === 2
                    ? review.length + " awaiting review."
                    : ""),
        };
  if (/\b(campaigns?|reply rate|response rate)\b/.test(q))
    return { text: campaignBrief(box) };
  if (
    /^(summary|status)$|brief|overview|going on|workspace summary|summari[sz]e (everything|my|the workspace)|pipeline|how are we|catch me up|how many prospects|where am i|status report/.test(
      q,
    )
  )
    return {
      text: "You're on " + page + ". " + pipeline + " " + out + " " + mail,
    };
  if (
    /^(who|what|which).*prioriti[sz]e|^priority$|who.*first|next prospect|what.*next|start with|top prospect/.test(
      q,
    )
  ) {
    const r = review[0];
    return r
      ? {
          row: r,
          text:
            r.company +
            " is first in your review queue. " +
            (r.priority_reason || r.problem) +
            " Check this before outreach. " +
            r.opportunity.check,
        }
      : { text: "Your review queue is clear. " + out };
  }
  if (/recent activity|what.*changed|^what happened$|latest activity/.test(q))
    return {
      text:
        s.activity
          .slice(0, 4)
          .map((a) => a.label)
          .join(". ") || "No activity recorded.",
    };
  const hits = matches(q, rows);
  if (hits.length > 1) return list(hits, "matches. Which company?");
  if (!hits.length) {
    if (
      /replies|replied|follow up|responded|inbox|mailbox/.test(q) &&
      !/(they|their|this company)/.test(q)
    ) {
      const group = /follow up/.test(q) ? due : replies;
      return {
        text:
          mail +
          " " +
          group
            .slice(0, 4)
            .map((c) => c.domain)
            .join(", "),
        choices: rows
          .filter((r) => group.some((c) => c.domain === r.domain))
          .slice(0, 6),
      };
    }
    if (/awaiting approval|need.*approval|unapproved/.test(q))
      return list(pending, "awaiting approval");
    if (
      /approved|scheduled|sent|outbox|delivery summary/.test(q) &&
      !/(they|them|their|this|it)\b/.test(q)
    )
      return {
        text:
          out +
          (s.gmail
            ? " Remaining daily capacity is " + s.gmail.remaining + "."
            : ""),
      };
    if (/on hold|shortlisted|rejected|to review/.test(q))
      return list(
        /on hold/.test(q)
          ? rows.filter((r) => r.stage === "hold")
          : /shortlisted/.test(q)
            ? short
            : /rejected/.test(q)
              ? rows.filter((r) => r.stage === "rejected")
              : review,
        "prospects",
      );
    if (
      /^(please )?(pull up|find|look up|open|show me|tell me about|bring up) (?!their |them\b|this |the |it\b)/.test(
        q,
      )
    )
      return {
        text: "I couldn't identify that company. Try its domain or a shorter name.",
      };
  }
  const r = hits[0] || current;
  if (!r)
    return {
      text: "Try “Brief me”, “Open Outbox”, or “Pull up” followed by a company name.",
    };
  const c = r.contact,
    o = r.opportunity,
    e = r.evidence,
    t = threads.find((x) => x.domain === r.domain);
  let detail = "";
  if (/why|worth|priorit/.test(q))
    detail =
      (r.priority_reason || r.problem) +
      " " +
      e.consequence +
      " Caveat: " +
      o.caveat;
  else if (/evidence|source|proof|quote/.test(q))
    detail = e.quote + " " + e.period + ". " + e.consequence;
  else if (/contact|decision maker|who|email address|reach/.test(q))
    detail =
      [c.name, c.role, c.email, c.route].filter(Boolean).join(" · ") ||
      "No contact saved.";
  else if (/draft|read.*email/.test(q))
    detail = r.draft.subject + "\n" + r.draft.body;
  else if (/risk|check|caveat|verify/.test(q))
    detail = o.caveat + " " + o.check;
  else if (/offer|help|solution|opportunity|pitch|automate/.test(q))
    detail =
      "Hypothesis: " +
      o.hypothesis +
      " Lower-cost option: " +
      o.lower_cost_option;
  else if (/reply|replie|respond|follow up|conversation/.test(q))
    detail = t
      ? t.stage +
        ". " +
        (t.paused ? "Follow-ups paused. " : "") +
        (t.replies.at(-1)?.body || "No saved reply.")
      : "No saved thread. " + mail;
  else if (/status|stage|delivery|sent|approved/.test(q))
    detail =
      r.stage +
      ". " +
      (r.delivery
        ? [r.delivery.status, r.delivery.outcome, r.delivery.due].join(" ")
        : r.reported
          ? "Marked sent"
          : r.approved
            ? "Approved"
            : "No approval recorded.");
  else if (hits.length || /this|them|more|problem|explain|summary/.test(q))
    detail =
      r.problem +
      " " +
      (r.priority_reason || e.consequence) +
      " Possible approach: " +
      o.hypothesis;
  else
    return {
      text: "Try asking about their evidence, contact, draft, delivery status or risks.",
    };
  return { row: r, text: r.company + ". " + detail };
}

// Default to ordinary conversation. Only route explicit workspace requests,
// record matches and selected-company follow-ups through the local analyst.
export function workspaceQuestion(
  input: string,
  rows: Row[],
  selected: boolean,
) {
  const q = norm(input).replace(/^(hey )?(spectre|specter) /, "");
  if (
    /^(please )?(open|navigate to|go to|switch to|pull up|bring up|find|look up|take me to|send|approve|reject|schedule|delete|cancel|import|mark|edit|remove)\b/.test(
      q,
    )
  )
    return true;
  if (pages.some((p) => new RegExp("^(" + p + ")$").test(q))) return true;
  if (
    /\b(campaigns?|reply rate|response rate|prospectr|workspace|prospects?|leads?|pipeline|outbox|inbox|shortlist(ed)?|batches|follow ups?|mailbox|replied|replies|approval|scheduled|drafts?|on hold|review queue|to review|recent activity|next prospect|brief me|catch me up|who should i review|who.*first|what s next|whats next|what is next|whats going on|what is going on|how many companies)\b/.test(
      q,
    )
  )
    return true;
  if (
    /^(summary|status|priority|what happened|what changed|what next|where am i)$/.test(
      q,
    )
  )
    return true;
  if (
    selected &&
    /\b(their|they|them|this company|this record|this business|risks?|caveat|contact|evidence|decision maker|opportunity|pitch|delivery status|email address|worth contacting|why this one)\b/.test(
      q,
    )
  )
    return true;
  return matches(q, rows).length > 0;
}
