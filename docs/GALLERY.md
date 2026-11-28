# Product screenshot gallery

Product screens use fictional internal data. The observability screens render recorded LangWatch API results. Click a screenshot to inspect it at full size.

[Project overview](../README.md) · [Agent trace receipts](judge/trace-receipts.json) · [Retrieval receipts](judge/retrieval-receipts.json)

## 01 · Compliance dashboard

Pending, approved and rejected count officer decisions. The sensitive-field count comes from the latest completed sample scan. Open a department to see the findings behind its totals.

[![Compliance dashboard](judge/screens/dashboard.png)](judge/screens/dashboard.png)

## 02 · Add a circular

One intake screen accepts an uploaded text PDF or an official PDF URL. The V2 exercise is selected here, not submitted. The issue date fixes which earlier documents are eligible for comparison.

[![Add a circular](judge/screens/source.png)](judge/screens/source.png)

## 03 · Register a regulator website

Save a supported official feed or listing. Pick manual fetch or a recurring interval; the first successful check establishes the baseline.

[![Register a regulator website](judge/screens/website.png)](judge/screens/website.png)

## 04 · Monitor publications

A successful RBI check and a failed SEBI check can coexist. A failed poll is not evidence that nothing changed. A newly discovered notice is a lead, not an approved obligation.

[![Monitor publications](judge/screens/monitor.png)](judge/screens/monitor.png)

## 05 · Department findings

Filter the RBI findings by review status. A finding leads back to the incoming clause, its internal baseline and its review record. SEBI and IRDAI use the same view.

[![Department findings](judge/screens/department.png)](judge/screens/department.png)

## 06 · Which policies are affected?

List policies shows the approved internal clauses cited by this department’s findings. It does not turn an incoming circular into an internal policy.

[![Which policies are affected?](judge/screens/policies.png)](judge/screens/policies.png)

## 07 · Account for every source unit

The host enumerates the source passages. The investigator must disposition each one; one clause may contain several distinct duties. Unmapped duties remain visible.

[![Account for every source unit](judge/screens/inventory.png)](judge/screens/inventory.png)

## 08 · Read the old and new wording

In the fictional supplier-access amendment, the deadline changes from seven days to 24 hours. Highlighting helps the officer inspect the exact wording and effective scope.

[![Read the old and new wording](judge/screens/amendment.png)](judge/screens/amendment.png)

## 09 · See the proposed action

The finding names a responsible owner, a deadline or trigger, and a recommended change. The agent proposes the action; it cannot change the handbook or sign off.

[![See the proposed action](judge/screens/action.png)](judge/screens/action.png)

## 10 · Reopen the evidence

This card-operations finding cites the incoming PDF passage, the approved policy and the control register. A verified quote establishes provenance, not legal correctness.

[![Reopen the evidence](judge/screens/citations.png)](judge/screens/citations.png)

## 11 · Approve, edit or reject

An officer can challenge the finding, change its proposed wording or reject it. A score is advisory, and a stale revision cannot silently replace a newer decision.

[![Approve, edit or reject](judge/screens/review.png)](judge/screens/review.png)

## 12 · Inspect preserved versions

Case snapshots retain the evidence and review state at each recorded version. Opening a saved version is read-only; it does not rewind the live case.

[![Inspect preserved versions](judge/screens/history.png)](judge/screens/history.png)

## 13 · Track the owner’s work

Approved actionable gaps become owner tickets; newly approved high-severity findings also qualify. Review approval and remediation completion are separate events.

[![Track the owner’s work](judge/screens/tickets.png)](judge/screens/tickets.png)

## 14 · Mailpit approval, before confirmation

A fictional SEBI department approver sees the finding and revision before confirming. This is a local demo mailbox, not verified personal identity or an external mail service.

[![Mailpit approval, before confirmation](judge/screens/mailpit.jpg)](judge/screens/mailpit.jpg)

## 15 · Ask an employee policy question

Can we store customer data in Mossquill Desk? The answer comes from an approved fictional handbook. The source link and expandable metrics let the employee check what supports it.

[![Ask an employee policy question](judge/screens/employee.png)](judge/screens/employee.png)

## 16 · Find potentially personal fields

The discovery agent inspects the sample claims schema, not its rows. Email, mobile and reference fields are flagged for review; the flags are not legal determinations.

[![Find potentially personal fields](judge/screens/discovery.png)](judge/screens/discovery.png)

## 17 · Three agents and one sign-off boundary

See where each agent can choose a tool, where the host enforces coverage, and why only an officer can approve a regulatory finding.

[![Three agents and one sign-off boundary](judge/screens/architecture.png)](judge/screens/architecture.png)

## 18 · Inspect a LangWatch trace

This read-only evidence view is rendered from LangWatch’s trace API, not a screenshot of its private admin console. It shows model calls, timings and processed versus skipped evaluations.

[![Inspect a LangWatch trace](judge/screens/langwatch.png)](judge/screens/langwatch.png)

## 19 · Inspect the retrieved passages and their scores

Read the actual top three chunks, compare them with reference labels, and distinguish search rank from confidence in an interpretation.

[![Inspect the retrieved passages and their scores](judge/screens/retrieval.png)](judge/screens/retrieval.png)
