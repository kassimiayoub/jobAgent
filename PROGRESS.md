# Project progress

Phase 6 application tracking is complete. Phases 1 and 2 provide the local dashboard and verified profile, including reviewable Markdown, PDF and GitHub imports.

- Discovery supports saved French and English searches, keyword/location combinations, bounded public employer feeds, cooldowns, per-source counts and manual URL import. See [README.md](README.md#internship-discovery) for source decisions and operating limits.
- The workspace schema is at `0007_applications`. The private pre-upgrade workspace backup is under `data/backups/`. The migration preserved existing records.
- Verification covered mocked providers and cooldown recovery, live public employer feeds and a disposable browser workspace. Run `./scripts/check` for the automated suite.
- Matching provides deterministic evidence coverage, optional shortlisted Ollama highlights, cached results, score sorting and live agent status. A real synthetic inference verified structured output and unloading.
- CV Studio renders verified English and French PDFs with RenderCV, prepares editable text drafts, and stores protected document versions. Synthetic PDFs passed extraction and one-page layout checks.
- Applications support preparation, exact-version approval, ZIP export, manual submission confirmation, status history and Overview statistics. The disposable browser workflow passed through confirmed submission.
- Phase 7 is pending. Use [ROADMAP.md](ROADMAP.md) and [AGENTS.md](AGENTS.md) when work resumes.
