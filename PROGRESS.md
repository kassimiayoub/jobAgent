# Project progress

Quality Batch 2 is complete. Phase 7 Gmail integration is implemented and tested with synthetic mailboxes. Phases 1 and 2 provide the local dashboard and verified profile, including reviewable Markdown, PDF and GitHub imports.

- Discovery supports saved French and English searches, keyword/location combinations, bounded public employer feeds, cooldowns, per-source counts and manual URL import. See [README.md](README.md#internship-discovery) for source decisions and operating limits.
- The workspace schema is at `0010_document_quality`. The private pre-upgrade workspace backup is under `data/backups/`. The migration preserved existing records.
- Verification covered mocked providers and cooldown recovery, live public employer feeds and a disposable browser workspace. Run `./scripts/check` for the automated suite.
- Matching provides deterministic evidence coverage, optional shortlisted Ollama highlights, cached results, score sorting and live agent status. A real synthetic inference verified structured output and unloading.
- CV Studio renders verified English and French PDFs with RenderCV, prepares editable text drafts, and stores protected document versions. Synthetic PDFs passed extraction and one-page layout checks.
- Applications support preparation, exact-version approval, ZIP export, manual submission confirmation, status history and Overview statistics. The disposable browser workflow passed through confirmed submission.
- Gmail supports scoped desktop OAuth, incremental inbox sync, reviewable recruiter classifications, application links, editable drafts and exact-message send approvals. See the Gmail setup section in README.md. Live consent and delivery await owner configuration.
- Manual browser testing verified the disconnected configuration in both Inbox and Settings & integrations. Synthetic tests cover token refresh, account isolation, attachment changes, stale approvals and uncertain sends.
- Quality Batch 1 updated discovery relevance and freshness, grounded French and English requirements in excerpts, improved project ranking and invalidated earlier analyses. A read-only check of stored posting 7 found JavaScript, HTML and CSS as relevant candidate skills, recognized the 2027 start and ranked ft_transcendence and DOCFLOW first. Database verification confirmed that only derived discovery and matching fields changed.
- Quality Batch 2 moved five unambiguous programming entries in place and preserved their sources. CV Studio ranks verified contributions, groups skills, supports separately reviewed bilingual descriptions, and renders saved motivation letters as A4 PDFs. Representative PDFs passed text, page-count and visual layout checks. Existing applications and document versions were preserved.
- Phase 8 is pending. Use [ROADMAP.md](ROADMAP.md) and [AGENTS.md](AGENTS.md) when work resumes.
