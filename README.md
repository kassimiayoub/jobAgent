# JobAgent

A local-first internship workspace for Fedora. The dashboard provides internship discovery, workspace activity and a verified professional profile with reviewed Markdown, CV and GitHub imports. Future modules have navigable empty states. No personal account setup is needed.

## Start

From the project root with Node 24, npm, uv and Python 3.12 installed:

```sh
./scripts/setup
./scripts/dev
```

Setup installs the locked dependencies. Development startup applies pending migrations and runs Vite and FastAPI on loopback. Stop both with Ctrl+C. The dashboard is at http://127.0.0.1:5173 and API documentation is at http://127.0.0.1:8000/docs. Check readiness at http://127.0.0.1:8000/api/health. Ports 5173 and 8000 must be available.

SQLite lives in data/ by default. Copy .env.example to .env to set a private data location. Treat .env as a trusted local shell file. Keep backups of the data directory with the services stopped. The development launcher is intended for a single local user.

## Professional profile

Open **My profile** in the sidebar. To unlock it, read the owner-only access key locally with `cat data/profile.key` from the project root. When using JOBAGENT_DATA_DIR, read profile.key there instead. Paste it into the password field. The browser keeps an HTTP-only session cookie. Use **Lock profile** when finished. Restarting the backend requires unlocking again.

- **Enter verified information.** Choose a group, select **Add**, enter the fact and save. Use **Edit** or **Delete** beside an existing entry. Screening questions require an answer. Completeness counts nine core categories, including one technical skill, framework or programming language. Optional credentials and work history are welcome at any time.
- **Import a CV.** Open **Import & review → Choose PDF**. Select a text-based PDF up to 5 MiB. The local Poppler `pdftotext` executable extracts selectable text. Common English and French headings suggest fields. Unrecognized lines require a field selection. Image-only or encrypted documents require a text-based export. The original PDF is saved locally and can be downloaded or removed under **Source PDFs**.
- **Import public GitHub data.** Enter a username or `owner/repository`, or paste its public GitHub URL. A username imports public profile fields and up to three recently updated owned repositories. Import additional repositories individually. Each repository proposal includes its description, reported languages, topics and recognized README technology mentions, and up to 6000 characters of README text when available. Only the public identifier is sent to GitHub. The integration uses anonymous requests.
- **Review proposals.** Choose **Review**, check the field, edit the text or repository metadata and select **Save as verified**. A singleton field with an existing value shows that value and requires **Confirm replacement**. **Reject** discards a proposal. Unreviewed items survive restarts and contribute nothing to completeness. Repository evidence stays in Projects. Record skills and personal contributions separately.
- **Remove data.** Removing a source PDF preserves its existing entries and proposals. **Delete entire profile** clears verified entries, pending proposals and stored PDFs together. Existing backups are independent copies.

### Maintain a PROFILE.md file

1. Open **My profile → Import & review → Import Markdown → Download PROFILE.md template**. Save your working copy outside the repository or in the ignored `data/` directory. The template has a heading for every profile field. Fill in the values you know and leave other fields blank. Repeat the Value field and its details for each additional entry.
2. Choose a UTF-8 `.md` or `.txt` file up to 2 MiB. The parser accepts section headings, entry subheadings, numbered or bulleted lists and labeled fields. It supports up to 6000 characters per field and 500 pending entries. The upload stages proposals and retains their source filename. The original Markdown file stays on your device.
3. Review entries individually or choose **Approve all ready proposals** and confirm the count. This operates across the entire pending queue. Exact matches against verified or pending entries and repetitions within the upload are skipped. Competing proposals, changed verified values and incomplete entries need individual review. Review the previous value and its details before confirming a replacement.
4. For an unclassified excerpt, **Suggest field with Ollama** can suggest a destination in the editor. You can also select a field manually. The local model sees only the selected excerpt and returns a field name. Saving still requires your confirmation.
5. Choose **Verified profile → Export profile as Markdown** to download current verified facts. Exported field values use indented literal text so nested lists, README headings and multiline answers survive reimport. Edit your copy and import it again to review changes. Removing a line from the file leaves the stored entry intact. Use the dashboard's delete action for removals.

A structured project entry can use this layout:

```markdown
## Projects
### Example project
- Description: A synthetic project for demonstrating the file format.
- Academic or personal: Academic
#### Implemented features
- CSV import
- Search and filtering
#### Responsibilities
- Implemented input validation
#### Technologies
- Python
- SQLite
```

### Profile API and local storage

The protected API is under `/api/profile`. Swagger's **Authorize** accepts the local key through the `X-JobAgent-Key` header. The dashboard uses the Vite proxy and a same-origin session. The API requires the current profile revision on edits, confirmations, rejections and deletions. A conflict prompts a fresh review. Imported binary data lives inside SQLite in the ignored data directory. The PDF parser uses private temporary storage, a 256 MiB address-space limit, a 256 KiB text-output limit, a CPU limit and a 10-second wall timeout. One import runs at a time. Both `pdftotext` and `prlimit` were present on the verified Fedora installation.

## Internship discovery

Unlock **My profile**, then open **Internship discovery**. Check the search keyword, location, contract and publication window before selecting **Search now**. The initial form uses verified internship preferences, preferred locations and a recognizable duration. The keyword list includes French and English software internships and Stage PFE. Verified skills are available for filtering. **Use last search** restores the previous configuration.

Select one or more permitted sources. A search makes a bounded pass through each source in sequence. History shows the current source, progress, new and existing opportunities, filtered counts and individual errors. **Cancel search** stops the current worker. Results from previously completed sources remain saved. A restarted backend marks unfinished searches interrupted.

| Source | Coverage and access |
|---|---|
| Devoteam via SmartRecruiters | Public employer postings. Queries support keywords and country or city filters, including Morocco and France. The adapter reads the original description and application link for up to the requested number of listings. [Posting API](https://developers.smartrecruiters.com/docs/posting-api) |
| Screeningpass | Anonymous French internship and apprenticeship searches, including final-year and duration filters. Availability and anonymous offer quotas are provider-controlled. [Service documentation](https://www.screeningpass.ai/en-us/guides/job-search-api-mcp/) |
| Arbeitnow | One page of the public European feed per search. Keywords and locations are filtered locally. European coverage varies by day. [Public feed documentation](https://www.arbeitnow.com/blog/job-board-api) |
| HelloWork | Optional native JobSpy search-card parser. Enable JOBAGENT_HELLOWORK_LICENSED only if the operator has permission covering this automated access. The adapter reads one search page; cards may omit descriptions. |

The results table supports title/company and location filters, status, sorting and pagination. Open a position to read the source description and follow its application link. **Shortlist**, **Dismiss** and **Restore** persist local decisions. Overview counts discovered jobs and non-dismissed jobs with positive deterministic priority. Priority adds two points each for software and final-year terms and up to five for verified skill mentions. This phase makes no AI calls.

Use zero for any publication age or duration. A strict date or duration filter excludes listings without sufficient evidence. A location of Remote requires explicit remote metadata. The result limit caps accepted listings per source; bounded source pages can return fewer. Search terms and requested location may be sent to the selected provider. Full profile records and screening answers stay local. Provider names indicate listing provenance. Automated tests and live verification use separate temporary databases.

## Verify

Run ./scripts/check for backend tests, frontend tests, ESLint, strict TypeScript checking and a production build. The tests use temporary SQLite databases. See ARCHITECTURE.md for dependency decisions, ROADMAP.md for acceptance criteria and AGENTS.md for engineering constraints.

## Phase 1 verification on Fedora 44

Verified on Python 3.12.16, uv 0.13.13, Node 24.19.0 and npm 11.17.0. The lock files include FastAPI 0.166.0, SQLAlchemy 2.0.59, Alembic 1.20.1, React 19.3.1, Vite 7.3.8 and Tailwind 4.3.5.

Three backend tests cover migrations, readiness, restart persistence, cursor pagination, host/origin checks and WebSocket activity. Two frontend tests cover the live status display, service failure and module navigation. ESLint, TypeScript and the Vite production build passed. A separate headless Chrome run rendered a persisted startup event and the connected status. A socket client received an activity notification through the Vite proxy.

A single warmed development snapshot showed approximately 65 MiB RSS for Uvicorn and 135 MiB for the Vite process. These are process readings, excluding the browser, helper processes and any future inference. Model and document-generation peaks require separate measurement in their respective phases. Starlette currently emits a test-client deprecation warning for HTTPX. The npm install also reports an end-of-support warning for ESLint 9. Review the lint and test toolchain during the next dependency update.

## Phase 2 verification

On Fedora, 20 backend and four frontend tests passed, along with ESLint, strict TypeScript checking and a production build. Headless Chrome exercised profile unlock, manual creation and editing, synthetic PDF upload, proposal editing, replacement and rejection, mocked GitHub repository review, persistence across a process restart, full profile deletion and locking. This browser run used a disposable database. The migrated development workspace reported revision 0002_profile. Direct Swagger navigation succeeded, and cross-site HTTP requests and direct Vite filesystem access to the private key and SQLite file returned 403.

The Markdown extension passed 35 backend tests, five frontend tests, lint, TypeScript and the production build. A disposable Chrome workspace verified template download, import, bulk approval, verified export and conflict resolution after editing and reimporting the exported file. A synthetic local Ollama request returned a field suggestion. The live database remains at revision 0002_profile.

## Phase 3 verification

On the pinned Python 3.12 environment, 46 backend and six frontend tests passed. ESLint, strict TypeScript, the Vite production build and Alembic's schema comparison passed. The migrated workspace reports revision 0003_discovery. The pre-migration backup and upgraded database had identical rows in all four pre-existing application tables; SQLite integrity and foreign-key checks passed.

An isolated Chrome session searched Devoteam's public postings, stored one live French internship, viewed its details, shortlisted it and verified the Overview total. That temporary database was discarded. Screeningpass timed out during its live probe; its adapter was tested with a mocked API contract. The licensed HelloWork parser was exercised with a synthetic card. The existing Starlette HTTPX test-client deprecation warning remains.
