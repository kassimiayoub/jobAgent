# Delivery roadmap

Check items after the corresponding acceptance test passes. Account integrations require separate owner setup.

| Phase | Tasks | Completion criteria |
|---|---|---|
| 1 · Foundation | [x] Lock dependencies, document architecture and upstream decisions. [x] Build dashboard routes, local API, migration and launcher. [x] Run tests, lint, build and live communication checks. | From a clean database the launcher migrates, serves both processes, and the dashboard shows real health and activity. |
| 2 · Profile | [x] Master profile, preferences, verified answers and CRUD. [x] PDF and GitHub import with provenance. [x] Missing-information prompts and review. [x] Markdown/text import, downloadable template, duplicate and conflict checks, batch approval and verified Markdown export. | Imports remain proposals until confirmed. Verified edits survive restart. |
| 3 · Discovery | [x] JobSpy adapter and permitted sources. [x] Configurable multilingual keywords, Morocco/France/remote, location, age, type, duration and skill filters. [x] Normalize, deduplicate and paginate. [x] Add permitted employer feeds, manual URL import, saved searches, per-source results and cooldown queueing. | Keyword and location pairs run separately. Cooling sources resume after their deadline while available sources continue. Job replay preserves the original description, link and local decision. |
| 4 · Intelligence | [x] Deterministic eligibility concerns and evidence-based scoring. [x] Local provider, validated highlights and persisted analysis. [x] Shortlist controls, bounded retry and fallback. | Only shortlisted jobs reach AI. Invalid JSON and outages preserve advisory rule-based results. |
| 5 · Documents | [x] RenderCV master and tailored EN/FR PDFs. [x] Editable letters and application email drafts. [x] Studio preview, selection edits, downloads, version comparison and confirmed deletion. | Generated PDF text is readable and traceable to verified facts. Earlier versions remain accessible. |
| 6 · Applications | [ ] Screening answers and document selection. [ ] State transitions and history. [ ] Version-bound approvals, table and Kanban. | Replayed approval cannot submit twice. LinkedIn hands off to a manual link. |
| 7 · Gmail | [ ] Scoped OAuth and protected tokens. [ ] Sync, classify and associate recruiter mail. [ ] Draft and approve replies. | Mock mailbox replay is idempotent. Only approved replies can be sent. |
| 8 · Calendar | [ ] Extract interview fields and timezones. [ ] Check conflicts and request confirmation. [ ] Create events, calendar/list views and reminders. | Replayed confirmation produces one event. Ambiguous times require clarification. |
| 9 · Orchestration | [ ] Authorized Telegram polling, commands and versioned callbacks. [ ] Notifications, reminders and daily summary. [ ] Persistent scheduling, retries, pause/resume/cancel. | Restart recovers queued work and rejects stale or unauthorized actions. |
| 10 · Deployment | [ ] End-to-end and security review. [ ] Profile memory and recovery on Fedora. [ ] User systemd service, backup and restore instructions. | Owner can restart, restore and operate locally without Codex. |
