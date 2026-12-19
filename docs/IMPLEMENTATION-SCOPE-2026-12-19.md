# Prospecting System — implementation scope (2026-12-19)

**Status: user-approved implementation scope.** This document records the December 19 direction and supersedes the November 21 pilot-only authorization limits for the new implementation. It does not waive legal, provider-terms, sender-security, or deliverability safeguards.

## Product objective

Build a practical, research-led prospecting system for Denzel's software and automation consulting business. It should discover, qualify, research, and prepare highly personalised outreach to businesses with credible, observable operational problems that could justify engagements of approximately **US$1,500–$10,000+**.

The system is for the user's own prospecting workflow first, not a multi-tenant SaaS launch. Do not build billing, tenant management, or customer-facing SaaS features unless separately requested.

## Confirmed decisions

- Daily operating target: **up to 100 highly qualified prospect emails**, treated as a capacity goal to validate and ramp toward, not a promise of immediate safe sending.
- Initial infrastructure budget: **US$0**. Reuse existing infrastructure and accounts; no paid subscriptions, API charges, or new hosting without separate approval.
- Email delivery: **hybrid, configurable per campaign**:
  - `individual_approval`: each message must be approved individually before sending.
  - `batch_approval`: reviewer approves a complete batch; the system then sends it gradually under campaign and account caps.
  - Campaign setting chooses the mode. Both modes retain edit, pause, cancel, suppression, unsubscribe, and audit controls.
- Discovery and research must be evidence-led. No fabricated companies, contacts, emails, operational problems, buying intent, or source claims.
- Prioritise businesses with a live product/service and visible operational friction; favour founders and decision-makers with credible direct business contact routes.
- Commercial qualification should explain why a project could be worth $1,500–$10,000+, but must not invent company budgets or assert unsupported monetary losses.
- No free audits, free implementation plans, or complimentary consulting deliverables in outreach. CTA should invite a brief introductory fit conversation.
- Preserve the user's existing sender identity and current outreach style; avoid generic mass-mail copy.

## Reuse existing infrastructure

- Existing Oracle Cloud VM and self-hosted n8n instance, subject to checking actual available capacity and configuration.
- Existing domain/mailbox and Gmail account, subject to sender-domain authentication and account limits.
- Existing portfolio and project demonstrations as proof of capability.
- No new paid infrastructure in the initial build.

Do not assume API access, free-tier availability, provider storage rights, or Gmail OAuth verification. Prefer first-party company websites, public business information, user-provided URLs/CSV, and permitted free discovery methods. If a step requires a paid service or terms permission, expose the blocker and continue with a permitted alternative.

## Core workflow

1. **Campaign / ICP setup** — services offered, target markets, company profile, disqualifiers, project-value range, daily target, sending mode and caps.
2. **Discovery** — find candidate businesses from permitted sources; canonicalise and deduplicate domains; record source and discovery date.
3. **Company research** — inspect first-party websites and relevant public pages for actual operational evidence, product/service context, customer journey friction, manual workflows, integration gaps, scaling bottlenecks and other software/automation opportunities.
4. **Evidence ledger** — every material observation has URL, excerpt, fetched date and confidence class. Separate source-supported claims, corroborated facts, inference and unknown. Do not turn keyword matches into operational facts.
5. **Qualification** — score fit, problem clarity/severity, likely commercial relevance, accessibility of decision-maker, evidence quality and contactability. Missing data never increases a score. Explain exclusions and negative signals.
6. **Decision-maker/contact research** — prioritise founders, owners, CEOs, COOs and relevant operations/technology leaders. Prefer public, role-relevant business contact routes. Never guess email addresses or mark them verified without actual verification.
7. **Outreach drafting** — produce a distinct, concise message for each prospect. Tie the opening to verifiable research, describe the operational issue carefully, connect to a relevant paid capability, and use a low-pressure introductory-conversation CTA. Do not offer free audits.
8. **Approval and sending** — support both individual and batch approval per campaign. Batch approval is not permission to ignore suppressions, eligibility, caps or pauses. Use at-most-once send semantics; ambiguous send outcomes become `unknown` and must not be retried blindly.
9. **Follow-up and pipeline** — track sent/accepted-by-provider, failed, unknown, manually marked reply, follow-up due, interested, not interested, meeting, proposal and won/lost. No inbox-reading/reply-sync scope unless separately approved.
10. **Analytics** — track discovery yield, qualification yield, evidence quality, decision-maker coverage, email approval rate, sends, replies, meetings, proposals, wins, opt-outs, failures, cost and time per qualified prospect.

## Safety, compliance and deliverability

- Sending eligibility is separate from research eligibility.
- Keep jurisdiction policy configurable. UK/EU outreach remains blocked until applicable legal review and recipient-type safeguards are established. Unknown recipient type or jurisdiction is blocked by default.
- Include sender identity, required postal/contact information where applicable, and a functioning unsubscribe/opt-out mechanism. Maintain a durable suppression list and check it immediately before each send.
- Never send to opted-out, bounced/invalid (when known), suppressed, duplicate, or currently held addresses.
- Check SPF, DKIM and DMARC before enabling sending; show warnings and do not claim delivery when the provider only confirms acceptance.
- Start with conservative account-level daily/weekly caps. Increase only after observed deliverability and provider/account limits support it. The 100/day target is not a reason to bypass limits or warm-up safeguards.
- Respect website terms, robots policies, privacy rules and provider contracts. Do not scrape behind authentication, evade rate limits, or persist/redistribute provider data without rights.
- Do not enable autonomous sending without an explicit user-configured approval mode and a visible campaign launch action.

## Initial build sequence

### Milestone 0 — inspect and stabilise existing pilot
Review all current VM1 branches, tests and reports. Preserve useful work; do not merge branches blindly. Identify the best validated evidence, contact attribution and scoring components. Fix known semantic false positives before building higher-level workflows.

### Milestone 1 — usable prospecting workbench
Build a local-first web application and data store with campaign configuration, CSV/URL import, prospect table, research records, evidence viewer, deterministic qualification, decision-maker/contact status and unsent draft review. Keep integrations optional and fail closed.

### Milestone 2 — research and qualification automation
Add repeatable discovery adapters, website fetching under SSRF/robots protections, page selection, extraction, evidence validation, scoring, contact research and run-cost accounting. Start with free/permitted sources; no paid services.

### Milestone 3 — campaign approvals and controlled sending
Add Gmail send-only or another already-authorised sending path after checking OAuth and account constraints. Implement per-campaign individual/batch approval, gradual queue, idempotency/at-most-once handling, unknown-send resolution, caps, pause, opt-out and suppression.

### Milestone 4 — follow-up and performance
Manual reply marking, follow-up queue, pipeline, outcomes and analytics. Use outcomes to calibrate scoring and messaging over time.

## Definition of done for first useful release

- Can import or discover companies and deduplicate them.
- Every important research claim is inspectable and correctly classified.
- Qualification explains why a prospect is strong, weak or excluded.
- No fabricated contact details or unsupported operational claims.
- Generates distinct outreach drafts tied to evidence and the user's services.
- Campaign supports both individual and batch approval modes in its settings.
- Sending remains disabled until sender, jurisdiction, opt-out, suppression and rate-limit checks pass.
- A reviewer can pause a campaign and inspect an audit trail.
- All initial operation is possible without adding paid infrastructure.

## Explicit non-goals for now

- Public multi-tenant SaaS, billing and subscriptions.
- Paid enrichment/search providers or new paid hosting.
- Inbox-reading scopes and automatic reply detection.
- Guaranteed 100 emails/day from day one.
- AI-generated claims without verifiable source context.
- Free consulting offers as an outreach hook.
