# Versioned News Workflow: Fact-Check, Legal Review and Publication

## Purpose and boundary

This workflow prevents a recorded source URL or an editorial approval from being treated as proof that a story is accurate or legally cleared. It records independent, version-bound human fact-check and legal-review decisions before publication.

A review record is evidence that a reviewer recorded a decision and supporting references. It does not by itself prove a claim is true, authenticate a source, or constitute legal advice.

## Version and risk model

- Every material content edit creates a new \`NewsVersion\`.
- Fact-check and legal-review records reference both \`article_id\` and the exact \`version_number\` through a composite foreign key.
- A review for version 1 cannot approve version 2.
- An article has a risk level: \`routine\`, \`sensitive\`, or \`high\`.
- Only \`editor_in_chief\` or \`super_admin\` may set the risk level through the risk endpoint.
- Risk classification can change only while the article is an editable draft and before independent review records exist for the current version. Every change is audited.
- Sensitive and high-risk stories require an independent legal clearance for the current version. Routine stories do not require a legal review, but still require a verified fact-check.

## Required workflow

~~~text
Draft
  |
  | attach one or more source records
  | set risk level (editor-in-chief / super-admin)
  v
Submitted
  |
  | independent fact-check: verified
  |   revision_required / disputed blocks approval
  |
  | if risk = sensitive or high:
  |   independent legal review: cleared
  |   revision_required / hold blocks approval
  v
Editorial approval (section editor / editor-in-chief / super-admin)
  |
  | publisher must be a different identity from
  | author, editorial approver, fact-check reviewer
  | and (for sensitive/high stories) legal reviewer
  v
Published
~~~

Any new material edit creates a new version and returns the article to a draft state. The new version must receive its own source review, fact-check, legal review when required, and editorial approval.

## Roles and separation of duties

| Role | Main responsibility |
|---|---|
| reporter | Draft stories, record source attributions and submit |
| section_editor | Editorial review, revision request or rejection |
| fact_checker | Independently assess claims and record evidence/findings |
| legal_reviewer | Assess legal risk areas and record clearance, hold or revision |
| editor_in_chief | Set risk classification, editorial decisions and publication |
| super_admin | Administrative role; subject to the same author/reviewer/publisher identity-separation checks |

The current identity model assigns one role per user. Assign roles only through the trusted backend role CLI. Public registration cannot grant newsroom roles.

The API enforces:
- An author cannot fact-check, legally review, or approve their own story.
- A legal reviewer cannot be the author or the current-version fact-check reviewer.
- An editorial approver cannot be the author, fact-check reviewer, or (when required) legal reviewer.
- A publisher must differ from the author, editorial approver, fact-check reviewer and (when required) legal reviewer.
- The latest recorded decision for the current version controls each gate. A later \`disputed\`, \`revision_required\` or \`hold\` record supersedes an earlier positive decision.

## API endpoints

| Method | Path | Access / effect |
|---|---|---|
| GET | /api/news | Public; published items only |
| GET | /api/news/{slug} | Public; published detail only |
| POST | /api/news/drafts | reporter and editorial roles |
| PATCH | /api/news/{id} | Author or super_admin; creates a new version |
| POST | /api/news/{id}/sources | Author or super_admin; record source attribution |
| PATCH | /api/news/{id}/risk | editor_in_chief or super_admin; editable drafts only |
| POST | /api/news/{id}/submit | Author or super_admin; requires a source record |
| GET | /api/news/fact-check/queue | fact_checker, editor_in_chief, super_admin |
| POST | /api/news/{id}/fact-check | fact_checker, editor_in_chief, super_admin |
| GET | /api/news/legal-review/queue | legal_reviewer, editor_in_chief, super_admin |
| POST | /api/news/{id}/legal-review | legal_reviewer, editor_in_chief, super_admin |
| POST | /api/news/{id}/decision | section_editor, editor_in_chief, super_admin |
| POST | /api/news/{id}/publish | editor_in_chief, super_admin; all current-version gates must pass |
| GET | /api/news/{id}/editorial-detail | editorial roles; full version, source, fact-check and legal review dossier |

Fact-check requests require one or more evidence items containing a claim, source title, HTTP(S) URL and finding. The backend stores these as evidence references; it does not fetch arbitrary URLs or automatically validate their content. This avoids turning evidence submission into an implicit server-side URL fetch and SSRF surface.

Legal review requests include one or more reviewed risk areas (defamation, privacy, copyright, court order, election sensitivity, minors, national security or other) and a written rationale. The legal reviewer records \`cleared\`, \`revision_required\` or \`hold\`.

All risk changes, fact-check decisions, legal decisions, editorial decisions and publication events are written to the audit event store with version/decision metadata. Evidence contents and private editorial notes are not copied into audit metadata.

## Important limitations

- Fact-check evidence is human-entered and not cryptographically authenticated. The system does not fetch or archive source pages, assess corroboration quality automatically, or detect synthetic/manipulated media.
- Legal review is a workflow record, not legal advice or a guarantee of compliance.
- Risk classification is a manual assessment, not an automated risk-scoring engine.
- Workflow states and gates are currently fixed in code, not managed by a configurable workflow engine.
- Full immutable/append-only correction, retraction, scheduling, post-publication review and assignment management remain planned.
- Full multi-role RBAC and organization-specific separation-of-duty policies remain planned.

## Automated acceptance coverage

\`backend/tests/test_news_workflow.py\` covers:
- Public invisibility until publication.
- Source-record requirement before submission.
- Author self-review denial.
- Version-specific fact-check records.
- Fact-check requirement before editorial approval.
- Independent legal clearance for sensitive stories.
- Legal hold superseding an earlier clearance.
- Publisher/fact-checker/approver separation.
- Old-version fact-checks not unlocking a new version.
