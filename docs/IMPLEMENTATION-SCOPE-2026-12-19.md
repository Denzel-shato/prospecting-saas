# Prospecting System — implementation scope (2026-12-19)

The user approved this expanded implementation on 2026-12-19. This scope supersedes the earlier pilot-only authorization for the new build, while retaining provider, legal, security and deliverability safeguards.

## Objective
Build a research-first prospecting system for Denzel's software and automation consulting. Find businesses with credible, observable operational friction where a custom software, integration or automation engagement could reasonably be worth US$1,500–$10,000+. Target capacity is up to 100 genuinely qualified prospect emails/day after quality and deliverability validation; not an immediate sending promise.

## Decisions
- Initial infrastructure and paid API budget: US$0. Reuse existing infrastructure; no new spend without approval.
- Hybrid email approval is configurable per campaign: `individual_approval` or `batch_approval`.
- Discovery, research and qualification run independently of sending.
- Evidence-led research only; no invented companies, contacts, emails, operational problems, buyer intent, budgets or financial losses.
- Prefer decision-makers with credible public business contact routes.
- No free audits, free roadmaps or free consulting deliverables in outreach; CTA is a brief introductory fit conversation.

## Service positioning
- Custom business software and internal operations systems.
- Workflow automation and system integrations.
- Operational dashboards, client portals and admin workspaces.
- Customer support and intake workflows.
- Inventory, order, fulfilment and operations visibility.
Northline, Taskly, ChatFlow and the other portfolio projects are proof of capability, not evidence that a prospect has a particular problem.

## Workflow
1. Campaign and ICP setup: services, target markets/sectors, disqualifiers, commercial range, evidence requirements, approval mode and send caps.
2. Discovery: permitted free sources and user-supplied CSV/URLs; canonical domain deduplication and provenance.
3. First-party research: company context, operating model, customer journey, public workflows, software stack, operational friction and opportunities.
4. Evidence ledger: URL, short verbatim excerpt, fetched timestamp, source type, confidence class, claim type and notes.
5. Qualification: target fit, problem clarity, commercial relevance, decision-maker access, evidence quality and contactability. Unknown data never earns positive points.
6. Decision-maker research: founders/owners/CEOs/COOs and relevant operations/technology leaders. No guessed contacts or emails.
7. Drafting: distinct concise emails tied to verifiable evidence, relevant paid capability, and low-pressure intro CTA.
8. Approval/sending: individual or immutable batch approval; suppressions, jurisdiction checks, sender readiness, rate limits, pause/cancel, audit trail and at-most-once semantics.
9. Follow-up/pipeline: manual reply marking, next-action queue, meeting/proposal/won/lost tracking.
10. Analytics: discovery and qualification yield, evidence quality, approvals, sends, replies, meetings, proposals, wins, opt-outs, failures, cost and time.

## Safeguards
- Sending eligibility is separate from research eligibility.
- Unknown jurisdiction or recipient type is blocked by default. UK/EU outreach remains blocked until relevant legal review and recipient-type safeguards are recorded.
- Require sender identity, applicable postal/contact details, unsubscribe/opt-out and a durable suppression list.
- Check SPF/DKIM/DMARC, account and campaign limits; start conservatively. Never bypass provider limits or website terms/robots.
- Ambiguous send outcomes are `unknown`; never blindly retry. Batch approval binds to an immutable content snapshot; edits invalidate approval.
- No inbox-reading/reply sync, paid enrichment, subscriptions, new hosting, public multi-tenant SaaS or billing in this phase.

## Build sequence
A. Audit and preserve the existing VM1 work; fix semantic false positives and test quality gates.
B. Build the first usable prospecting workbench (campaigns, CSV/URL import, prospects, evidence, explainable scoring, contact status and drafts).
C. Add repeatable permitted discovery/research automation and cost accounting.
D. Add campaign-configurable individual/batch approvals and controlled sending only after all gates pass.
E. Add follow-up and pipeline analytics.

## First release acceptance
- Research and qualification can run without sending.
- Every material claim is inspectable and accurately classified.
- No fabricated contacts or unsupported operational claims.
- Weak/unknown prospects are not promoted by generic company size, geography or executive-name signals.
- Distinct, evidence-based drafts; no free-audit offers.
- Both approval modes are configurable and safeguards cannot be bypassed.
- Initial operation incurs no new paid infrastructure/API spend.
