import type { Mailbox } from "./Conversations";
export type Thread = Mailbox["conversations"][number];
export const reply = (c: Thread) => c.replies.some((r) => r.kind === "Reply");
export const issue = (c: Thread) =>
  c.replies.some((r) =>
    ["Bounce", "Delayed", "Check delivery"].includes(r.kind),
  );
export const rate = (count: number, total: number) =>
  total ? Number(((100 * count) / total).toFixed(1)) + "%" : "—";
export function campaignBrief(box?: Mailbox) {
  if (!box)
    return "Campaign results are unavailable. Reload the local workspace.";
  const all = box.conversations;
  if (!all.length) return "No outreach has been recorded yet.";
  const confirmed = all.filter(reply).length;
  const due = all.filter((c) => !c.paused && c.due <= Date.now()).length;
  const caution =
    !box.connected ||
    !box.checked ||
    box.error ||
    Date.now() - box.checked * 1000 > 600000
      ? " Mailbox data may be incomplete."
      : "";
  return (
    "Across all campaigns, " +
    confirmed +
    " of " +
    all.length +
    " contacted companies replied (" +
    rate(confirmed, all.length) +
    "). " +
    due +
    " follow-ups due, " +
    all.filter(issue).length +
    " with delivery issues and " +
    all.filter((c) => c.stage === "Won").length +
    " won." +
    caution
  );
}
