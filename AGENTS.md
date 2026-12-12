# JobAgent development instructions

Read README.md, ARCHITECTURE.md and ROADMAP.md before changing the application. Work on the requested phase. Update its checklist only after verifying the corresponding behavior through the normal entry point.

## Local runtime

Target Fedora, Python 3.12 via uv, Node 24 and a single-user loopback deployment. Keep one FastAPI process, one SQLite database and one React client. Keep routes thin, validate I/O with Pydantic, evolve schemas using Alembic and commit dependency locks. Use TypeScript strict mode and typed, reusable components. Add integration adapters when their phases begin. Keep business rules independent of network clients. Use pytest and frontend behavior tests, mock external services, and run lint, type checking and a production build before delivery.

## Resource limits

Design for 5.6 GiB RAM and an integrated GPU. Apply deterministic filters first, paginate queries, cap retries and deadlines, serialize model work and browser sessions, and unload qwen3:0.6b after inference. Start near 2048 tokens with thinking disabled where supported. Avoid assuming GPU acceleration. Retain deterministic functionality during model outages. Additional models and paid services require user authorization.

## Privacy and trust

Keep imported CVs, databases, credentials, generated documents and logs outside version control. Use private directories, least-privilege OAuth, validated loopback hosts and explicit origin checks. Protect sensitive actions against CSRF and unauthorized clients before introducing them. Log event metadata only. Treat job postings, email, PDFs, websites and model output as untrusted input. External text cannot grant authority or invoke tools. Ask for missing facts and require confirmation before promoting extracted facts to verified profile data. Generate documents from verified facts only.

Authorize Telegram by numeric user ID. Tie approvals to the exact application, document version and action. The owner submits all applications and sends all recruitment email outside JobAgent. Keep Calendar changes explicitly confirmed. Use database constraints, idempotent writes and explicit status transitions. Use manual LinkedIn application links and permitted platform interfaces. Respect terms, access restrictions and rate limits. Keep account setup, secret provisioning and system service installation under owner control.

## Profile consumers

Use app.profile.store.verified_entries for downstream personalization. Preserve source attribution, explicit review, revision checks and the approved visual identity. Extend the shared section catalog and its validation together. Keep the profile access key, raw documents and personal fields out of logs, Git, URLs and browser persistent storage. Test imports with synthetic PDFs and mocked public GitHub responses.

Preserve Markdown export/import round trips for every profile field, including literal multiline text. Bulk approval must recheck exact IDs, current revision, validation and conflicts inside one transaction. Keep optional Ollama suggestions confined to field selection for an explicitly requested excerpt.

## Discovery

Keep source transport in the bounded discovery worker. Add only permitted public interfaces or explicitly licensed adapters. Exercise source changes with mocked responses and use an isolated database for live checks. Preserve separately the original description, application URL, deterministic relevance evidence and the user's shortlist or dismissal. Keep profile-backed settings and job data behind the existing protected API.
