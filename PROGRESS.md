# Project progress

Phase 3 discovery is complete. Phases 1 and 2 provide the local dashboard and verified profile, including reviewable Markdown, PDF and GitHub imports.

- Discovery supports saved French and English searches, keyword/location combinations, bounded public employer feeds, cooldowns, per-source counts and manual URL import. See [README.md](README.md#internship-discovery) for source decisions and operating limits.
- The workspace schema is at `0004_discovery_presets`. The private pre-upgrade workspace backup is under `data/backups/`. The migration preserved existing records.
- Verification covered mocked providers and cooldown recovery, live public employer feeds and a disposable browser workspace. Run `./scripts/check` for the automated suite.
- Phase 4 is pending. Use [ROADMAP.md](ROADMAP.md) and [AGENTS.md](AGENTS.md) when work resumes.
