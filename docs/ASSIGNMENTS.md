# Editorial Assignments

## Purpose

Assignments make newsroom responsibility explicit and separate from the article's editorial approval state. A story may have one or more task records for reporting, editing, copy editing, fact-check, legal review or publication preparation.

## Permission and qualification

Creating and listing assignments for an article requires the normalized permission news.assign. The permission is granted by migration 0017_editorial_assignments to section editors, editors-in-chief and super administrators.

An assignment recipient must be an active user with the permission required for the selected work type:

| Assignment type | Required assignee permission |
|---|---|
| reporting | news.create |
| editing | news.review |
| copy_edit | news.edit_own |
| fact_check | news.fact_check |
| legal_review | news.legal_review |
| publication | news.publish |

The API rejects assigning fact-check or legal-review work to the story author. This complements the independent reviewer checks in the editorial workflow; completing an assignment does not itself approve or publish a story.

## Assignment state

Initial status is assigned. An assignee may move through:

- assigned → accepted or in_progress
- accepted → in_progress, blocked or completed
- in_progress → blocked or completed
- blocked → in_progress

Only an assignment manager may cancel a non-terminal assignment. Completed and cancelled assignments are terminal in this first implementation. Every creation and status transition writes a news_assignment_events row; events are read-only through the API. Audit events are also written for creation and status changes.

Priority values are low, normal, high and urgent. A due date, when supplied, must include a timezone offset, must be in the future and is stored in UTC.

An active duplicate for the same story, assignee and work type is rejected. Completed/cancelled historical work is retained, so a new assignment can be created later.

## API

- GET /api/assignments/capabilities — whether the current user has news.assign.
- GET /api/assignments/mine — private assignments for the authenticated assignee; optional status filter.
- GET /api/assignments/articles?query=... — manager-only story search.
- GET /api/assignments/staff?assignment_type=...&query=... — manager-only search of active users qualified for the work type.
- POST /api/news/{article_id}/assignments — create an assignment.
- GET /api/news/{article_id}/assignments — manager-only assignment list for a story.
- PATCH /api/assignments/{assignment_id} — assignee progress transition or manager cancellation.
- GET /api/assignments/{assignment_id}/events — event history for the assignee or an assignment manager.

The personal task board is available at /newsroom/assignments, linked from the newsroom workspace.

## Data and privacy

news_assignments stores the story, assignee, assigner, work type, status, priority, due date and note. news_assignment_events records creation and status changes with actor, previous/current state and note. Staff search is permission-gated and returns only active accounts that possess the required permission. Personal task list and event history are restricted to the assignee unless the viewer has news.assign.

Assignment notes are internal newsroom data and are not exposed through public article, search, archive, RSS or sitemap endpoints.

## Current limitations

- No manager-wide Kanban/calendar board, workload balancing, bulk assignment, reassign operation or due-date notifications.
- No separate team/section/organization scope; assignment managers currently share the initial global newsroom permission boundary.
- No file attachment or deliverable handoff on an assignment.
- An assignment is a coordination record, not proof that reporting, fact-checking, legal review or publication has passed its separate server-side workflow gate.
