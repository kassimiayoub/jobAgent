# Architecture

The Vite dashboard uses React Router for deep links and TanStack Query for the health snapshot. A same-origin Vite proxy forwards /api to one loopback FastAPI worker. A WebSocket reports committed activity changes. SQLite persists service startup events and the database revision. Alembic runs before the API starts. New domain tables and indexes arrive with the workflow that owns them. Health requires a readable migrated schema.

## Boundaries

The foundation owns HTTP/WebSocket transport, database lifecycle and workspace navigation. Future profile, discovery, matching, documents, applications and communication services share the database. Introduce repositories at domain boundaries and keep protocol-specific details inside adapters. One local scheduler claims persistent work, records deadlines and retries, and recovers interrupted tasks. Keep external side effects behind explicit approvals and idempotency checks. Uncertain delivery outcomes require reconciliation before retry.

## Upstream decisions

- JobSpy exposes source-specific scrapers behind scrape_jobs and returns pandas data. Its current project metadata lists MIT, Python 3.10+, requests, Beautiful Soup, pandas, Pydantic and curl_cffi. Python 3.12 fits that range. Load the library only for configured, permitted sources and normalize a bounded batch. Verify the actual release and provider terms before enabling a source. [Project and usage](https://github.com/speedyapply/JobSpy) · [Manifest](https://github.com/speedyapply/JobSpy/blob/main/pyproject.toml)
- Auto Job Applier uses Chrome, a local configuration panel and separate personal, question, search and run settings. Its pre-submit review and stored screening answers inform our approval workflow. JobAgent prepares LinkedIn applications for manual submission. No browser driver or upstream code is required for this design. [Workflow and configuration](https://github.com/GodsScion/Auto_job_applier_linkedIn) · [MIT license](https://github.com/GodsScion/Auto_job_applier_linkedIn/blob/main/LICENSE)
- RenderCV 2.8 project metadata requires Python 3.12+, uses Pydantic/YAML and Jinja, and supplies Typst, fonts and a CLI via the full extra. Phase 5 will render a verified bilingual fixture with the engineeringresumes theme and check PDF text extraction before adoption. [RenderCV](https://github.com/rendercv/rendercv) · [Dependencies and MIT license](https://github.com/rendercv/rendercv/blob/main/pyproject.toml)
- shadcn/ui distributes editable React and Tailwind components under MIT. Use local card primitives and the sidebar, header and content organization from dashboard-01. Sample dashboard records have no place in the workspace. [Dashboard block](https://ui.shadcn.com/blocks/dashboard) · [Project and license](https://github.com/shadcn-ui/ui)

## Professional profile and memory

A singleton master_profile row owns the edit revision. Each profile_item has a section, value, validated section-specific fields, provenance and verification state. The shared field catalog drives the dashboard editor and backend validation. The profile store exposes verified_entries(session) for future matching, document and application services. These consumers must read verified entries exclusively. The dashboard snapshot additionally includes proposals and completeness. Source PDF content is deferred during list queries.

Imports stage material atomically. PDF conversion runs in a bounded subprocess and GitHub requests run sequentially against fixed api.github.com endpoints with bounded response sizes and deadlines. The service treats README and CV content as inert text. GitHub repository language metadata is scoped to the repository. Confirmation, replacement, deletion and revision updates share one SQLite transaction. BEGIN IMMEDIATE serializes competing writes. Duplicate confirmations and stale edits fail before changing data.

Every profile route requires an owner key or an authenticated dashboard session. The key file is created locally with mode 0600. Browser sessions use a secret rotated on workspace lock and service restart in a strict same-site HTTP-only cookie scoped to the profile API plus a custom request header. The existing host, origin and cross-site request protections apply before profile access. Sensitive responses use no-store. Activity records contain generic event labels. The application assumes a trusted operating-system account and a loopback-only server.

### Markdown exchange

A bounded Python parser maps headings and fields through the shared profile catalog. Project features, responsibilities and technology descriptions use existing JSON fields. This extension requires no database migration. The authenticated export reads only verified entries and emits literal blocks for their values. Imported files are processed in memory.

Review status is computed from the current data. Matching uses section identity for singleton fields, normalized titles for repeatable entries, optional URLs for projects and repositories, and institution, employer or issuer context for corresponding credentials and roles. Changed titles without a shared identity may appear as new entries. Duplicates in the incoming Markdown file are skipped. An explicit bulk approval supplies exact proposal IDs and the reviewed revision. The store revalidates the full selection under the write lock and promotes all selected entries atomically. Individual replacement stays revision-bound.

Optional classification sends a single unclassified excerpt to the existing loopback Ollama chat endpoint with a field-name schema, no tools, a deadline and a single concurrent inference. Its result affects the editor selection only. The default path parses and reviews files entirely in Python and React. [Ollama chat API](https://docs.ollama.com/api/chat)

## Internship discovery

Discovery shares the owner-only profile API boundary under /api/profile/discovery. Configuration reads verified_entries and stores each run's effective settings in a new search-history table. One active run per database is enforced with a partial unique index. A short-lived Python worker loads python-jobspy 1.5.0 on demand. The public API adapters implement its Scraper contract, ScraperInput and JobPost models. The permission-gated HelloWork adapter uses its native query and card parsing code through a fixed, non-rotating transport. The standard multi-site scrape_jobs fan-out is unnecessary for this single-source worker. [JobSpy repository](https://github.com/speedyapply/JobSpy)

Runs store validated keyword and location arrays along with the original scalar fields for compatibility. Named presets and source cooldown timestamps are persisted in SQLite. The run builds a queue of keyword, location and source combinations. It services available sources first and sleeps when all pending units are cooling. Fixed feeds share one bounded response across their combinations. One worker runs at a time with a 55-second deadline. Each source has a one-minute minimum cooldown, extended by Retry-After. A rate-limited query is eligible for one retry. Cancelling stops the worker or the cooldown wait. Restarting interrupts queued runs. Activity messages contain source and outcome metadata without search text.

SQLite stores the source description and normalized display text. Canonical application URLs, source identifiers and cross-source title/company/location matching reduce duplicates. Exact provider identities, canonical employer links and employer-scoped requisitions can update one opportunity while retaining original source attribution. Title, employer and location similarity surface a review candidate. A stored review links notification identity without moving records, applications or decisions. Manual URL import uses the same deduplication path and performs no outbound request. Query counters commit alongside the jobs, including per-source unique match increments. The paginated results omit descriptions until a detail is opened.

Jooble uses a dedicated short-lived HTTPS worker with a 20-second wall deadline. The owner installs the regional key in an owner-only file. The worker sends it solely in the fixed Morocco API request path and emits sanitized provider results. SQLite reserves each request and a cooldown before network I/O. Manual connection tests and scheduled searches share the UTC ledger. Rate-limited pages keep their cursors. Jooble observations retain their original source label, listing link and update timestamp separately from publication and availability. Snippet assessments use local deterministic rules and exclude overall match scores.

Owner enrichment stores the supplied public HTTPS link without requesting it. Confirmed employer text updates effective evidence while keeping the provider original. Separate nullable timestamps store publication, discovery, Jooble update and last observation. No automatic Workday retrieval or Jooble redirect following is configured.

## Matching

The matching API uses the protected discovery namespace. It reads only matching-related sections through verified_entries and evaluates normalized posting text locally. A provider interface isolates Ollama from scoring. The profile suggestion and matching paths share one inference lock. Ollama uses loopback HTTP, a 2048-token context, strict JSON validation, at most two chat attempts within 32 seconds, and keep_alive zero. Accepted model output consists solely of validated indices into the supplied requirement list.

The discovered job stores a nullable score, an input signature and deferred JSON for the current and previous assessment. Database triggers mark semantic posting and verified evidence changes stale and bring eligible scheduled analysis forward. Link, timestamp and shortlist updates preserve the assessment. An immediate transaction rechecks the input signature before saving. Dashboard and scheduler use the same assessment path, with percentage indicators unavailable for provider excerpts.

## Document generation

The protected documents API reads verified profile entries and uses the matching rules or saved analysis to suggest a selection. Each draft carries a hash of its inputs. The API validates selected record IDs and rechecks the hash under a SQLite write transaction before assigning a version. Document selection preserves the matching engine’s contribution order and uses only verified skills. Reviewed bilingual description fields are stored alongside the original facts. Deterministic letters use recognized job duties and selected candidate evidence, and email subject and body are parsed separately when opening the Gmail composer.

A single bounded worker runs RenderCV 2.8 and the bundled Typst compiler. The worker passes fixed options and placeholders through RenderCV, then inserts verified text as escaped Typst string literals in the generated layout. It uses bundled fonts and a local copy of the Engineering Resumes layout without icon imports. Render inputs and intermediate outputs live in a private temporary directory. Completed files use opaque UUID filenames and owner-only permissions. Preview and download use the existing authenticated API and browser blob URLs. The database records document versions and tombstones for deleted files. Letter PDFs are rendered on demand from immutable saved text using the same worker limit. The existing application package and approval digest continue to reference the original saved document bytes. [RenderCV upstream](https://github.com/rendercv/rendercv)

## Application tracking

The tracker uses the protected profile API and one application row per discovery job. A revision check and SQLite immediate transaction serialize package edits and status transitions. An approval records the manual application action, the package contents and cryptographic hashes of the exact document versions. Requesting changes invalidates the current approval and preserves the approval event. Manual submission confirmation compares the package against that approval. Current attachments and versions referenced by historical approvals are protected from deletion. New letters store an immutable PDF alongside the versioned text. New application approvals include the PDF hash, and legacy approval envelopes retain their original structure. Recruiter exports and Gmail use those same stored PDF bytes. The private export separates application metadata and drafts from recruiter PDFs. Document source revisions drive freshness labels without affecting existing approvals.

## Gmail

The protected profile API serves the Inbox and outbox. The desktop OAuth adapter uses Google's authentication libraries, a short-lived IPv4 loopback callback, state verification and S256 PKCE. Authorization codes terminate at the callback. Tokens and the desktop client file stay under the private workspace directory. A mutex serializes token access and atomic replacement. The Gmail REST adapter accepts service-defined paths at a fixed HTTPS origin.

Each mailbox has its own transactionally advanced history checkpoint. Sync requests process up to ten message details sequentially, retain bounded recruitment snippets and deduplicate by account and Gmail message ID. English and French rules propose classifications. Company, sender domain and role evidence suggest an application only when the candidate is unique. The local model may select from predefined suggestions on request. Classification review and application status transitions are separate user actions.

Local drafts keep account, recipients, subject, body and versioned attachment checksums for owner review. Historical outbox records remain readable. Gmail OAuth requests read-only scope and the adapter accepts only GET. The owner copies the draft, downloads attachments and sends in a separate mail client.

### Discovery and matching quality

Discovery assigns positive priority to listings with software-role evidence, zero to listings needing review and negative priority to off-topic titles. Publication age is calculated separately from role relevance and the owner's decision. The matching parser keeps original excerpts from bilingual candidate and duties sections. Contribution and implementation fields provide stronger project evidence than technology lists. An analysis version participates in the cache signature, and migration `0009_matching_quality` refreshes discovery priorities and clears derived scores and analyses so existing jobs can be analyzed again.

## Calendar and Telegram

Calendar uses a separate Desktop OAuth token store and the official Google Calendar client. Local plans carry a revision. A Confirm request binds that revision and the reviewed account/calendar destination to the exact event change and checks conflicts in the target calendar. A stable event ID, private ownership marker and ETags protect against duplicate inserts and concurrent changes. Gmail scheduling evidence is extracted only for reviewed local planning. Preparation notes stay local.

Telegram is an opt-in asynchronous long-poll task in the existing FastAPI process. A protected token file supplies credentials. Private chat and sender IDs must both match the configured owner. The command allowlist provides read-only summaries. A persisted offset and delivery table deduplicate event notifications and command replies. The sender records dispatch before calling Telegram and treats interrupted delivery as uncertain. The polling loop dispatches integration notifications and delegates collection to enabled agent schedules in scheduled modes.

## Agent orchestration

One asynchronous executor in the FastAPI lifespan owns a workspace file lock. SQLite stores the owner policy, per-task clocks and execution journal. An event wakes the executor for owner commands or the next deadline. Claims and control changes use immediate transactions. A second backend cannot recover or execute another process’s active work. Queued work survives restart. Interrupted runs retain counts and scheduled work becomes eligible again. Missed intervals coalesce and independent integrations retain their own access permissions.

An allowlist calls discovery, matching, recruiter inbox synchronization, Calendar reads and Telegram collection. The scheduler has no document preparation path. Legacy preparation policies are ignored and queued legacy tasks end as skipped. Manual CV Studio and application package controls retain their version and approval checks. A separate revision-bound action records applications the owner already submitted with external materials.

Discovery keeps the last successful provider observation on the job row and preserves explicit owner-reported unavailability. No missing result in a bounded query constitutes closure. Reference comparisons use fixed owner-only paths and the bounded Poppler parser. They do not write to the profile or contact a remote service.

## Fedora production runtime

The production entry point reserves IPv4 loopback port 8000 before starting one FastAPI worker. It serves the compiled asset directory and returns the SPA index for known React routes. The existing protected API and WebSocket share the production origin. Development continues to use Vite. The owner-installed systemd user unit runs the backend directly, bounds retries and grants a stop window for in-flight work.

The workspace lock covers the backend lifespan, offline migration and backup operations. Backup holds it while using SQLite's backup API and copying immutable document files. Restore validates the snapshot, creates a safety backup and stages replacements. An on-disk recovery marker blocks backend startup until database and document verification completes. OAuth files and the local unlock key live outside snapshots. Scheduler run details are retained for 500 completed runs with older counts carried forward in an aggregate. The approval and external delivery ledgers are independent of scheduler retention.
