# JobAgent user guide

See the [README](README.md) for the overview and first-time setup.

A private, local-first internship discovery, matching and application tracker for Fedora. JobAgent searches permitted sources, explains fit using verified profile evidence, and tracks applications you submit yourself. CV Studio remains available for optional manual drafting.

For daily local use, follow the [Fedora production setup](#fedora-production-service).

## Development startup

From the project root with Node 24, npm, uv and Python 3.12 installed:

```sh
./scripts/setup
./scripts/dev
```

Setup installs the locked dependencies. Development startup applies pending migrations and runs Vite and FastAPI on loopback. Stop both with Ctrl+C. The dashboard is at http://127.0.0.1:5173 and API documentation is at http://127.0.0.1:8000/docs. Check readiness at http://127.0.0.1:8000/api/health. Ports 5173 and 8000 must be available.

SQLite lives in data/ by default. Copy .env.example to .env to set a private data location. Treat .env as a trusted local shell file. Keep backups of the data directory with the services stopped. The development launcher is intended for a single local user.

## Professional profile

Open **My profile** in the sidebar. To unlock it, read the owner-only access key locally with `cat data/profile.key` from the project root. When using JOBAGENT_DATA_DIR, read profile.key there instead. Paste it into the password field. The browser keeps an HTTP-only session cookie. Use **Lock profile** when finished. This revokes the dashboard session across tabs and clears cached data in the locking tab. Close other tabs that still display private information. Restarting the backend requires unlocking again.

- **Enter verified information.** Choose a group, select **Add**, enter the fact and save. Use **Edit** or **Delete** beside an existing entry. Screening questions require an answer. Core completeness counts nine categories, including one technical skill, framework or programming language. Separate evidence counts show verified education, experience, project responsibilities and technical skills.
- **Import a CV.** Open **Import & review → Choose PDF**. Select a text-based PDF up to 5 MiB. The local Poppler `pdftotext` executable extracts selectable text. English and French headings, contact labels and technical lists guide local extraction. Unclassified facts need a field selection. Image-only or encrypted documents require a text-based export. The original PDF is saved locally and can be downloaded or removed under **Source PDFs**.
- **Import public GitHub data.** Enter a username or `owner/repository`, or paste its public GitHub URL. A username imports public profile fields and up to three recently updated owned repositories. Import additional repositories individually. Each repository proposal includes its description, reported languages, topics and recognized README technology mentions, and up to 6000 characters of README text when available. Only the public identifier is sent to GitHub. The integration uses anonymous requests.
- **Review proposals.** Choose **Review**, check the field, edit the text or repository metadata and select **Save as verified**. A singleton field with an existing value shows that value and requires **Confirm replacement**. Filter the queue by category or review status and search proposed and verified values. Select proposals to preview and confirm a bulk rejection. Suggested cleanup previews equivalent verified facts and clearly invalid fragments. Unreviewed items survive restarts and contribute nothing to completeness. Repository evidence stays in Projects. Record skills and personal contributions separately.
- **Remove data.** Removing a source PDF preserves its existing entries and proposals. **Delete entire profile** clears verified entries, pending proposals and stored PDFs together. Existing backups are independent copies.

### Maintain a PROFILE.md file

1. Open **My profile → Import & review → Import Markdown → Download PROFILE.md template**. Save your working copy outside the repository or in the ignored `data/` directory. The template has a heading for every profile field. Fill in the values you know and leave other fields blank. Repeat the Value field and its details for each additional entry.
2. Choose a UTF-8 `.md` or `.txt` file up to 2 MiB. The parser accepts section headings, entry subheadings, numbered or bulleted lists and labeled fields. It supports up to 6000 characters per field and 500 pending entries. The upload stages proposals and retains their source filename. The original Markdown file stays on your device.
3. Review entries individually or choose **Approve all ready proposals** and confirm the count. This operates across the entire pending queue. Equivalent facts against verified or pending entries and repetitions within the upload are skipped. Common bilingual labels and technology aliases are recognized. Partial evidence, competing proposals, changed verified values and incomplete entries need individual review. Review the previous value and its details before confirming a replacement.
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

### Reference CVs

Place owner-only PDFs in the workspace’s `reference-cvs/` directory. The French slot reads `cv_french.pdf`. The English slot accepts `cv-english.pdf` or `cv_english.pdf`. In **My profile → Import & review → Reference CVs**, open each comparison to see equivalent verified facts, partial evidence, potential conflicts, new facts and unclassified information. The comparison uses local text extraction. Use the profile’s existing import and review controls to add or correct a fact. Matching reads only verified entries. The local JobAgent suggestion records the project’s scope and technologies and opens for individual review before it can become candidate evidence.

## Internship discovery

Unlock **My profile**, then open **Internship discovery**. Enter one keyword and one location per line in the respective fields. The profile supplies initial French and English terms, preferred locations and a duration when recognizable. Morocco comes first, followed by France and remote when selected in the profile or saved search. Use **Save configuration** to name a reusable search, or **Use last search** to restore the latest run.

**Search now** processes every keyword and location combination for the selected sources. For each query and source, choose up to 100 matches. New configurations default to 20. SmartRecruiters uses offsets with up to 20 listings per page, and Lever uses skips with 50 per page. Equivalent SmartRecruiters keywords and Lever’s fixed board snapshots share requests across filters. An unfinished query retains its cursor and stored rows across pause or restart. Most provider queries are capped at eight pages. Jooble has a smaller budget. Search history shows a partial result when a provider or page budget limits coverage. The status beside each source shows its last outcome and remaining cooldown. Use the queue button to include a cooling source, or leave it selected if already included. The runner continues with eligible sources first. Jooble defers rate-limited requests until its UTC quota reset or the provider’s longer cooldown. Search history shows completed query counts, unique listings per source, zero results and errors. Cancelling preserves completed results. Restarting the backend interrupts the run and preserves stored cooldowns.

| Automated source | Scope |
|---|---|
| ALTEN, Inetum, Devoteam, SQLI, Coface, Scalian, TRIGO, Talan, Digital Virgo, Wavestone and Forvis Mazars via SmartRecruiters | Employer boards with country or city filters, including Morocco and France. [Posting API](https://developers.smartrecruiters.com/docs/posting-api) |
| Nuitée via Greenhouse | Employer board that includes Moroccan roles when listed. [Job Board API](https://docs.greenhouse.io/job-board.html) |
| Scaleway and Theodo Maroc via Lever | Scaleway covers France and roles explicitly tagged as remote. Theodo Maroc is scoped to Casablanca. [Postings API](https://github.com/lever/postings-api) |
| Screeningpass | French internship and apprenticeship search, subject to anonymous quotas. [Service documentation](https://www.screeningpass.ai/en-us/guides/job-search-api-mcp/) |
| Arbeitnow | First page of its European feed. [Public feed documentation](https://www.arbeitnow.com/blog/job-board-api) |
| Jooble Morocco | Optional official API with a country-specific key. [Setup and connection test](#jooble-morocco) |
| HelloWork | Optional JobSpy parser. Enable `JOBAGENT_HELLOWORK_LICENSED` only with permission covering automated access. Cards may omit descriptions. |

### Jooble Morocco

Jooble is optional and stays out of default searches. Check the grant accompanying your Morocco API key before installation. The public guide describes search, display and field extraction. It does not specify a retention period or grant for local analysis, scheduled storage and private Telegram delivery. Enable the provider only if your grant covers the uses you plan to enable and the workspace’s local retention. JobAgent currently keeps saved excerpts alongside the opportunity record. [Morocco API portal](https://ma.jooble.org/api/about) · [Connection guide and API terms notice](https://help.jooble.org/en/support/solutions/articles/60000922689-how-to-connect-to-the-jooble-rest-api)

From your own terminal, with production stopped and the current revision built, run `./scripts/jobagent jooble-install`. Confirm after checking your grant, then enter the key at the hidden prompt. The command saves it in the private workspace as `jooble.key` with mode 0600. Use the same command to replace it. Keep the key out of `.env`, command arguments, shell history and Git.

Start JobAgent, unlock your profile and open **Internship discovery → Configure search → Jooble Morocco → Test Jooble connection**. The test uses one request and stores no listings. Wait for the displayed cooldown, then select Jooble and run a Morocco search with one or two targeted terms such as `Stage PFE informatique` and `Software Engineer Intern`. Check the report and open any matching listing through its Jooble link. Save the configuration and select it in **AI Agent** to include Jooble in scheduled discovery.

`JOBAGENT_JOOBLE_DAILY_BUDGET` in `.env` sets the local daily budget from 1 to 100 and defaults to 60. Attempts, timeouts and connection tests count against the same allowance. SQLite accounting resets at midnight UTC and covers requests JobAgent makes in this workspace. A run makes at most eight requests and uses at most three 20-row pages per query. Selecting Morocco with Moroccan cities uses the country query. The worker also rotates through unfinished keyword queries before repeating pages. It does not fetch redirected employer pages. Jooble supplies listing excerpts and last-update timestamps. JobAgent leaves publication dates unknown, ranks those opportunities behind recent dated listings, and marks analysis as provisional. [REST API documentation](https://help.jooble.org/en/support/solutions/articles/60001448238-rest-api-documentation)

### Other boards and manual import

The [source registry](knowledge/DISCOVERY_SOURCES.md) records employer access decisions and live probe results.

JobSpy’s bundled scrapers include LinkedIn, Indeed, Glassdoor and Bayt. The MIT license covers the library. Each provider sets its own rules for automated access, so the dashboard exposes only the sources configured above. **Import a job URL** accepts a listing link and optional title, company, location or description. It saves those fields locally without fetching the page. A duplicate opens the existing record. [JobSpy repository](https://github.com/speedyapply/JobSpy)

| Source | Access decision |
|---|---|
| LinkedIn | Native alerts and manual import. The documented job-posting API serves partner posting workflows. [Native alerts](https://www.linkedin.com/help/linkedin/answer/a511279) · [Prohibited software policy](https://www.linkedin.com/help/linkedin/answer/a1341387) · [Posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview) |
| Indeed Morocco | Native alerts and manual import. The publisher integration requires approved access. [Alerts](https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts) · [Morocco terms](https://ma.indeed.com/legal?hl=en) · [Publisher documentation](https://docs.indeed.com/indeed-plus/publisher-js-plugin) |
| Glassdoor and Bayt | Manual links. Permission for the bundled JobSpy scrapers was not established. [Glassdoor terms](https://www.glassdoor.com/about/terms/) · [Bayt terms](https://www.bayt.com/en/pages/terms/) |
| ReKrute | Manual links. Candidate alerts and partner distribution do not establish access to a public listings API. [ReKrute terms](https://www.rekrute.com/fr/conditions-utilisation.html) |
| Stagiaires.ma, Emploi.ma, ANAPEC and MarocAnnonces | Manual links. No permitted public automated listings interface was verified. [Stagiaires.ma](https://www.stagiaires.ma/) · [Emploi.ma terms](https://www.emploi.ma/conditions-generales-utilisation) · [MarocAnnonces FAQ](https://www.marocannonces.com/faq.html) |
| Welcome to the Jungle | Manual links. Its terms restrict scraping and the documented Welcome Kit interface requires recruiter credentials. [Terms](https://www.welcometothejungle.com/en/pages/terms) · [Welcome Kit API](https://developers.welcomekit.co/) |
| Other Moroccan company career pages | Manual links unless the employer offers a documented public feed or explicitly permits automation. The combined employer feeds above cover only their listed companies. |

Discovery defaults to relevant and potential roles. Filter separately for uncertain, irrelevant, non-internship, incomplete, undated, fresh or stale listings, provider and analysis state. Open a position for the posting summary, technical and eligibility evidence, CV recommendations and letter talking points. Use the original application link and mark a listing unavailable if it has closed. Publication age and last observation in a provider feed are shown separately. A positive observation establishes that the listing appeared in the feed on that date. Limited searches cannot establish that an omitted listing has closed.

Use zero to disable a publication-age or duration filter. Jooble can retain relevant leads whose publication date or duration is unknown, with incomplete evidence shown separately. Remote requires source metadata, and result counts depend on the selected boards and their bounded result pages. Query sources receive search keywords and locations. Full profile records and screening answers stay local. Discovery uses no AI calls.


### Enrich an existing opportunity

Open the job and select **Enrich opportunity**. Enter the original public HTTPS employer URL and any verified requisition, publication date and duration. Paste the full employer description you are permitted to retain. Saving updates the same opportunity, keeps the provider’s original excerpt and exposes **Reanalyze opportunity**. Link possible duplicates in **Duplicate review** after checking both records. Linking keeps the history and decisions on both records and deduplicates subsequent notifications. Workday and other sources without an authorized adapter use this owner-driven workflow.

The application shows discovery time, publication date, provider update and last-seen time independently. Older imports with no recorded discovery timestamp display an unknown date. A stale assessment can be reviewed while the next enabled analysis run refreshes it. Metadata-only changes preserve the current assessment.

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

The expanded discovery workflow passed 52 backend tests and seven frontend tests, ESLint, TypeScript, the Vite production build and the Alembic schema check. The workspace migrated to `0004_discovery_presets`. A private pre-migration backup confirmed the existing application rows were preserved. SQLite integrity and foreign-key checks passed.

A disposable Chrome workspace verified a two-keyword, two-location Scaleway run, per-source counts, preset saving, manual import and shortlisting. Separate live probes found a Moroccan Stage PFE at Inetum and three French internship matches in the Scaleway response. ALTEN returned no listings for the sampled query, and none of Nuitée’s 47 returned listings matched the sampled filters. The tests simulate rate limits and confirm that search continues on another source before resuming the queued one. The Starlette HTTPX test-client deprecation warning remains.

## Phase 4 matching

Unlock the profile and select **Analyze** beside an internship, or open its details and select **Analyze job**. The table supports sorting by the most recent saved match score. **Analyze shortlisted jobs on this page** processes visible shortlisted rows sequentially. Both actions use the same deterministic assessment as scheduled analysis.

The job detail separates technical evidence, role relevance, eligibility and evidence coverage. Technical comparisons weigh explicit required groups at four and preferred groups at two. An alternative group can earn credit once. Role evidence scores personally scoped work, verified standalone skills, and team context or documented transfers separately. When both components have positive evidence, overall suitability weighs named technical evidence at 60% and role evidence at 40%. If a posting provides only broader competencies, it can receive role evidence and a recommendation while overall fit stays unscored. The coverage denominator counts extracted named, competency and eligibility criteria. Search geography is reported separately from eligibility. Missing evidence remains distinct from a verified schedule conflict, and eligibility is separate from ranking. Review the original requirements, evidence excerpts and preparation suggestions before applying.

An Ollama connection indicates model availability. Opportunity analysis uses deterministic parsing and verified profile comparisons. The local highlight benchmark did not show improved evidence selection, so job analysis does not call Ollama. The existing local model remains available for other supported features.

Results persist in SQLite. Analyze reuses the saved result when its inputs match. Relevant verified edits, listing changes or a rule version update mark earlier evidence stale. The previous assessment remains available in opportunity details. Academic and language results show whether the requirement is supported, needs confirmation or conflicts with verified information.


### Discovery and matching quality

New searches default to a 30-day publication window. Change **Maximum age in days** per search or set `JOBAGENT_DISCOVERY_DAYS` as the workspace default. Use 0 to include any age. Older saved listings remain accessible and are marked potentially stale. Overview counts recent, non-dismissed software opportunities separately from total discoveries, off-topic listings and jobs without a current match score. Missing publication dates are excluded from the recent count while the age window is enabled.

Matching scores describe coverage of comparable, verified evidence. Review supporting excerpts, unknowns and eligibility concerns alongside the score. Employer background and optional tools do not affect the score. Project ranking emphasizes verified individual work relevant to the role. Select **Analyze job** to refresh a listing after a matching update. Shortlisting remains an application decision. It has no effect on the analysis method.

## Phase 5 CV Studio

Unlock **My profile**, then open **CV Studio** or select **Generate CV** in an internship’s details. Choose a master document or an internship, English or French, and the standard or compact Engineering Resumes template. Select **Prepare draft** to review and reorder the selected verified entries. To change fact wording, edit the verified entry in My profile and prepare a fresh draft. Use **Reviewed English wording** and **Reviewed French wording** in My profile to store descriptions separately from the original verified facts. CV Studio flags missing reviewed descriptions and links to the corresponding entry in the selected language. Common language names and proficiency labels use fixed mappings. Institution, employer and technology names retain their verified spelling.

Tailored documents prioritize saved matching evidence or run the deterministic rules when a job has no saved analysis. Project and experience technologies stay in their original sections. Technical categories are deduplicated across skills, frameworks and programming entries. Review ambiguous spoken-language entries in My profile. CV Studio shows selection reasons and lets you reorder entries within sections. Selected CV text can flow onto another page. The one-column A4 templates use blue headings and allow longer content to flow across pages. The compact variant reduces vertical margins. [RenderCV 2.8](https://pypi.org/project/rendercv/2.8/)

Choose **Motivation letter** or **Application email** for an editable bilingual draft. Letters use supported role duties and ranked candidate evidence. Email drafts have a separate subject and shorter body. Existing application drafts and attachments stay version-bound. Use **Preview letter PDF** or **Download letter PDF** to render the saved text version as a professional A4 PDF. The text version remains available for editing in a new draft or download.

After generation, preview, compare, download or delete versions in **Document history**. Every saved version is independent. A verified profile or job change requires preparing a fresh draft. Generated files are stored in the private `documents/` folder under the workspace data directory. Include that folder with the SQLite database when making a workspace backup.

## Phase 6 application tracking

From an internship’s details, select **Prepare application**, then **Prepare package**. JobAgent creates one application per internship and reopens it on repeat requests. Preparation copies verified contact information, uses matching evidence to select relevant profile facts, and picks the latest available tailored documents in the package’s language. If a CV is missing, generate one from the application or choose a version from CV Studio. Initial cover letter and email text use verified facts. The editor lets you change those drafts and select exact document versions.

Review the listed requirements and add any screening questions from the application form. Clearly separated questions detected in the job description are prefilled from exact matches in the verified answer catalog. Questions without a verified answer remain empty. Select a verified answer from the catalog or provide your own answer. Save changes, then select **Request approval**. An applicant name, tailored CV and answers to all included questions are required for approval.

**Approve package** records the reviewed contents, original link and document versions. Use **Request changes** to reopen the package and clear its current approval. Use **Download recruiter PDFs** for a ZIP of the selected CV and motivation letter PDF with candidate and employer filenames. Use **Download private package** for the PDFs plus package metadata, notes, recent status history, any application email draft, and completed screening answers. Submit using the original application link. Select **Confirm manual submission** only once you have submitted. Use the table or Kanban view to track responses, technical tests, interviews and outcomes. Notes and status history are local. Downloaded ZIPs contain personal information and should be kept private.

Application Details shows readiness, unresolved job requirements, document previews, and suggested versions for the package language. In preparation, explicitly select and save suggested versions or generate a new letter PDF from the saved draft. Version and analysis warnings indicate input changes without replacing earlier attachments. A legacy text letter remains available in the private package. To include a letter in the recruiter ZIP, generate and select a PDF version, then review the package again.

Applications use manual handoff. Overview totals count confirmed submissions and recorded responses, including archived applications in the historical totals. The scheduled interview count reflects the current interview stage. The Inbox prepares local drafts for manual sending. The Interviews page shows the synchronized calendar agenda.

## Gmail setup and recruiter communication

1. In a Google Cloud project, enable the Gmail API. Configure Google Auth Platform branding, audience and data access. For a personal external app in testing, add your Gmail address as a test user. Create an OAuth client with application type **Desktop app** and download its JSON. [Google desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app)
2. From the project root, install the file in the private workspace. Substitute the actual download path and use your configured data directory if different.

   ```sh
   install -d -m 700 data/gmail
   install -m 600 ~/Downloads/YOUR-DESKTOP-CLIENT.json data/gmail/client.json
   ```

3. Start JobAgent, unlock **My profile**, then open **Settings & integrations**. Select **Connect read access**, follow **Continue to Google authorization** and return to JobAgent. The callback uses a temporary loopback port on the same computer. Reading requests `gmail.readonly`.
4. Open **Inbox → Synchronize now**. Continue while more pages remain. The initial scan covers inbox mail from the last 30 days. Later synchronizations use Gmail history. If Google expires a checkpoint, sync again for a fresh scan. Review the proposed classification and application link. Choosing **unrelated** discards the stored message text. Use the linked application to confirm a status change.
5. Select **Prepare reply** or choose an existing application and **Prepare email**. Review the recipients, subject, body and selected document versions, save the preview, copy the subject and message, and download the selected attachments. Send from your own mail client. Use the application tracker to record submission. If delivery is uncertain, inspect Gmail Sent before taking further action.

**Disconnect** removes the locally stored authorization and retains your local recruitment records. To remove a previously granted send scope, disconnect Gmail in JobAgent, remove the Gmail OAuth client’s access in your Google Account under third-party connections, then reconnect with **Connect read access**. Revoking a shared Google OAuth client may also require reconnecting Calendar. JobAgent reads message headers and Gmail's plain-text snippet. Truncated snippets can omit requirements or dates. Ollama suggestions are optional and local. Synchronization is available on demand or through the optional agent schedule. Gmail access is read-only. Review the [pre-account audit and configuration checklist](SECURITY_AUDIT.md#remaining-risks-and-owner-checklist) before connecting. [Gmail synchronization](https://developers.google.com/workspace/gmail/api/guides/sync)

## Google Calendar setup

Enable the Google Calendar API in Google Cloud and create a Desktop OAuth client. For an app in testing, add your account as a test user. Save the client JSON as `calendar/client.json` inside the private workspace with mode 0600.

```sh
install -d -m 700 data/calendar
install -m 600 ~/Downloads/YOUR-DESKTOP-CLIENT.json data/calendar/client.json
```

Unlock JobAgent and open **Settings & integrations → Google Calendar**. Connect, finish the consent flow in the browser and select an owned calendar. Calendar authorization is stored separately from Gmail. It requests read access to the calendar list and event access on owned calendars. The default timezone is Africa/Casablanca and can be changed in Settings. [Google Calendar scopes](https://developers.google.com/workspace/calendar/api/auth)

In **Interviews**, create a local plan manually or use recruiter message evidence. **Extract more from Gmail** uses your existing Gmail read access and reads bounded message content on demand. Review the proposed dates and timezone before saving. **Confirm Calendar event** publishes the exact plan revision and checks conflicts on the selected calendar. Editing a local plan stages the change for a new confirmation. Only events created by JobAgent can be changed or cancelled from the dashboard. Other interview events are read-only agenda entries. JobAgent sends no attendee invitations and keeps preparation notes local.

**Synchronize Calendar** reads the next 90 days, with a bounded scan. Google Calendar supplies the selected calendar’s reminders. A technical test deadline without an end time uses a one-minute marker. Live consent and real event operations await owner configuration. [Google Calendar event management](https://developers.google.com/workspace/calendar/api/guides/create-events)

## Telegram bot setup

1. Create a bot with **@BotFather**. Save its token in a local file, then install it into the private workspace. Use the configured workspace path if it differs from `data`.

   ```sh
   install -d -m 700 data/telegram
   install -m 600 /path/to/private-token-file data/telegram/token
   ```

2. Open a private conversation with your bot and send `/start`. In **Settings & integrations → Telegram bot**, save your numeric personal chat ID. Leave polling disabled until you have verified the ID. If needed, read the private chat ID from a Bot API `getUpdates` response before enabling JobAgent polling. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)
3. Select **Send test notification**. Then choose the notification categories and high-match threshold, enable polling and save. Use `/help` for the command list. JobAgent accepts commands only from the configured private chat and matching sender ID.

Telegram sends short job, application, recruiter, reminder and error summaries. Review links point to the loopback dashboard and require your local unlock. The bot needs a running backend. Upcoming interview reminders cover the next 24 hours, and repeated source events are deduplicated. Telegram rate limits and connection failures before dispatch are retried up to three attempts. If delivery is uncertain, JobAgent preserves that outcome and avoids replay. Real bot authorization, polling and delivery await owner configuration.

## Autonomous discovery and manual tracking

Unlock **My profile**, then open **AI Agent**. Automation starts disabled on new workspaces. Select saved searches, set the analysis and publication-age limits, and enable the task schedules you want. **Preview dry run** shows the plan using current local records. **Run now** executes the enabled discovery, analysis and opted-in integration steps. Progress, retries and rejection reasons remain visible in the search and execution histories.

The scheduler searches, filters, deduplicates and scores results. Analysis leaves the owner’s shortlist decisions intact. **Start agent** enables the saved mode. **Pause**, **Disable** and **Cancel current run** stop work at a checkpoint. Each saved search retains its five-minute automation budget and resumes unfinished work later.

Open **Applications** to track an internship. After submitting with your own documents, choose **Record external submission** and confirm. Existing generated packages use their version-bound approval workflow. Generate documents manually in **CV Studio** when useful.

Telegram uses the existing owner-only bot allowlist. Enable new internship alerts, strong match alerts or the optional previous-day digest with up to three opportunities and public application links when available. The bot can include a public employer application link and summarized overlap with the posting. Gmail remains read-only. Automatic alert extraction stays gated pending provider and Google API authorization.

## Fedora production service

From this checkout, with the development server stopped and Node, npm, uv and Python 3.12 installed:

```sh
./scripts/jobagent setup
./scripts/jobagent start
```

Open [the production dashboard](http://127.0.0.1:8000/) or select **JobAgent** from the Fedora application menu after starting the service. The launcher opens the default browser. Setup builds the frontend, migrates the workspace and installs the current user's unit, launcher and icon. Production uses one loopback FastAPI worker and serves the dashboard and WebSocket from the same origin. The development server remains available through `./scripts/dev` when production is stopped.

| Action | Command |
| --- | --- |
| Stop or restart | `./scripts/jobagent stop` or `./scripts/jobagent restart` |
| Status and recent logs | `./scripts/jobagent status` and `./scripts/jobagent logs` |
| Follow logs | `./scripts/jobagent logs -f` |
| CPU, memory and process counts | `./scripts/jobagent resources` |
| Enable or disable startup at login | `./scripts/jobagent enable` or `./scripts/jobagent disable` |
| Apply an updated local checkout | `./scripts/jobagent update` |
| Remove the user service and launcher | `./scripts/jobagent uninstall` |

Closing the browser leaves the service running. During suspend or power-off, scheduled work and notifications wait. Overdue schedules coalesce when the backend runs again. Without lingering, Fedora can stop the user manager when the last session ends. The service uses systemd's restart rate limit and hands shutdown to the workflow checkpoint logic before its stop timeout. Logs use Fedora's journal retention and unit rate limits. The latest 500 finished scheduler executions retain individual detail. Older counts are rolled up. Profile data, applications, approval history, documents and integration deduplication records are retained.

For an update, stop JobAgent and create a backup before changing the checkout. After selecting the new revision, run `./scripts/jobagent update` and start the service if it was stopped before updating. A failed update leaves a previously running service stopped. Updates fetch locked dependencies as needed and never pull or switch Git revisions. Uninstall preserves the checkout and workspace. To move the checkout, uninstall the old unit first, move the project and rerun setup.

To deploy this discovery checkpoint on an existing Fedora installation, run these commands from the project root after selecting the verified commit. The update builds the frontend and applies the migration under the workspace lock.

```sh
./scripts/jobagent stop
./scripts/jobagent backup create
./scripts/jobagent update
./scripts/jobagent start
./scripts/jobagent status
```

Open **Internship discovery** to add Scalian, TRIGO, Digital Virgo or Wavestone to existing saved searches. Fresh search defaults include them. Talan and Theodo Maroc are available to opt in. Keep the 30-day filter for routine searches and confirm saved schedules in **AI Agent**.


If port 8000 is occupied, stop the development server or identify the listener with `ss -ltnp 'sport = :8000'`. JobAgent leaves existing listeners alone. After fixing repeated startup failures, run `systemctl --user reset-failed jobagent.service` and start again. If the user bus is unavailable, run management commands from a logged-in Fedora session. The scheduler uses deterministic matching independently of the Ollama connection. The existing local model is `qwen3:0.6b`.

Owner setup remains required for [Gmail OAuth](#gmail-setup-and-recruiter-communication), [Google Calendar OAuth](#google-calendar-setup), and [Telegram](#telegram-bot-setup). Then choose [execution modes and schedules](#autonomous-discovery-and-manual-tracking) in AI Agent. Fresh workspaces start with automation disabled.

### Private backups and restore

Stop JobAgent and the development server before workspace maintenance. The workspace lock keeps the database and generated documents consistent during snapshot creation and restore. Use the configured workspace directory from `.env` and leave its permissions at 0700.

```sh
./scripts/jobagent stop
./scripts/jobagent backup create
./scripts/jobagent backup list
./scripts/jobagent backup validate BACKUP-NAME
./scripts/jobagent backup restore BACKUP-NAME
./scripts/jobagent start
```

Snapshots under `data/backups/` contain an SQLite online-backup copy, generated files and a checksum manifest. The database includes verified profile facts, source uploads, saved opportunities, packages, approvals, settings and retained scheduler history. Validation checks checksums, SQLite integrity, foreign keys and document references. Restore requires typing the snapshot name, verifies schema compatibility and saves a safety snapshot before replacement. If a restore is interrupted, validate and restore the original snapshot again or choose the safety snapshot. The backend stays blocked while recovery is pending. If the existing workspace fails validation, restore preserves its original files in a private `damaged-*` directory for recovery. Backups from older schemas require the matching checkout for restore, then a normal update. Keep selected snapshots on an encrypted local drive if you need protection from disk failure. Remove obsolete backup directories manually once newer copies have been validated.

The workspace backup excludes `profile.key`, Google client files and tokens under `gmail/` and `calendar/`, and `telegram/token`. To back them up, copy them separately to encrypted, owner-only local storage while the service is stopped, retaining 0700 directories and 0600 files. You can also reconnect accounts from Settings. Restore turns agent automation and Telegram polling off, and cancels pending scheduler and Telegram work. Reconcile Gmail Sent, Calendar and Telegram with any activity that took place after the snapshot before resuming automation or approving actions.

### LinkedIn, Indeed and Moroccan listings

Use **Import a job URL** for LinkedIn or Indeed results from your browser or email alerts. A classified alert in the read-only Inbox opens the form through **Import a job from this alert**. Paste the description and enter the publication date when the source shows one. JobAgent recognizes direct LinkedIn listing IDs and Indeed job keys. Reimport the link with a description to complete an empty lead. Incomplete leads stay outside scheduled matching. Importing a URL makes no request to the website.

LinkedIn's posting API is for approved partners and posting jobs. Indeed’s search plugin requires partner access. Its beta MCP search is documented for Claude connectors with Indeed sign-in. JobAgent has no authorized MCP client path. JobAgent uses the free manual handoff from native email alerts for these providers. Automatic Gmail alert ingestion remains pending confirmation of the applicable platform and Google Workspace access terms. [LinkedIn posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview) · [LinkedIn alerts](https://www.linkedin.com/help/linkedin/answer/a508396) · [Indeed search plugin](https://docs.indeed.com/indeed-plus/publisher-js-plugin) · [Indeed MCP](https://docs.indeed.com/mcp) · [Indeed alerts](https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts)

ReKrute, Emploi.ma and Stagiaires.ma can use the same manual import. This review did not establish a documented authorized search API for these sites. Use the existing named SmartRecruiters, Greenhouse and Lever employer feeds for configured employers. Search history records the completed queries and provider errors. A budget-limited search can resume from the dashboard or on the next scheduled search.

Gmail distinguishes listing alerts, alert setup confirmations, recruitment newsletters and candidate-specific interview requests. Inbox can suggest a correction for legacy broadcast messages. Use **Apply classification correction** to save it without deleting the message. LinkedIn and Indeed alerts can be reviewed locally and imported through Discovery when provider permission for automatic ingestion is unresolved. Scheduled Gmail synchronization processes up to two batches per run. Beginning 1 February 2027, the scheduler pauses direct Gmail and Calendar access pending a supported agent access path. The current owner-initiated Gmail and Calendar routes are unchanged. Google documents a single-account Personal mode OAuth path with an agent client, read-only scopes, and no billing on Standard Tier. The supported transports are Google’s official `gwscli` and Workspace MCP. Neither has been provisioned or verified with this app’s account. [Google Workspace agent access and quota guidance](https://developers.google.com/workspace/guides/quota-usage-tiers) · [Official CLI and Personal mode](https://developers.google.com/workspace/guides/workspace-cli)

## Production recruitment quality upgrade

- Open **Internship discovery** to see direct and related opportunities. Use the career-transition and all-listings filters for broader review and history. The listing detail shows publication, discovery, most recent provider sighting, Jooble update and availability check separately. When you have checked an original posting, use **More actions** to confirm it open or closed. Closed listings stay in history. Stale provider excerpts stay available for review and are omitted from active recommendations.
- In **My profile → Localization**, choose French or English, expand the relevant sections and compare the wording to the verified facts. Edit suggestions and confirm the entries you want to save. For the TRIGO case, start with JobAgent’s AI-assisted testing and workflow responsibilities and the verified personal contribution to DOCFLOW. Keep DOCFLOW’s team-level AI features attributed to the team. CV Studio groups selected facts by section and displays missing wording before you save a letter or email.
- In **Inbox**, **Reclassify unreviewed messages** applies the current local rules in batches. The sync summary reports scanned, classified, relevant, ignored and uncertain counts. Use a recognized direct native-alert link when the saved excerpt identifies the internship, employer and location. Other alerts continue through manual import. Review a saved email and download its checked attachment versions before sending it yourself.
- Severe document warnings require acknowledgement during exact package approval. The recruiter ZIP contains the chosen recruiter PDFs. The private ZIP also contains the application record and preparation material. Manual submission confirmation remains a separate action.

This update applies migrations `0021_listing_evidence` and `0022_mail_draft_versions`. On the existing Fedora installation, run the following from the selected checkout. Reuse the existing pre-update backup if it reflects the current stopped workspace.

```sh
cd ~/Desktop/jobAgent
./scripts/jobagent stop
./scripts/jobagent update
./scripts/jobagent start
./scripts/jobagent status
```

The update builds the dashboard and migrates under the workspace lock. See the [evaluation and acceptance checklist](RECRUITMENT_EVALUATION.md#production-quality-and-recruitment-intelligence) before enabling schedules.

## Review proposed French and English wording

Open **My profile → Localization → Localized wording review**. Choose French or English, expand a section and open an entry. Each entry shows its source, verified responsibilities or context, and any wording already approved. Proposed wording appears in an editable text area.

- **Save as draft** keeps your edits for a later session. **Approve this wording** applies the current text to the verified entry.
- To approve several entries, review the text in each, check **Include in approval**, then choose **Confirm and save reviewed wording**. Repeat in the other language.
- If the source evidence changed, compare it with the draft and save the draft again before approving. A replacement for wording already approved requires explicit confirmation.
- Prepare a fresh CV, motivation letter or application email after approval. CV Studio links missing wording to the relevant profile entry and language. Existing document and application versions remain available.

The profile groups technical skills while keeping the source entries available for inspection. Education cards and CVs recover recognizable institution and period fields from older verified entries. Spoken language proficiency appears when the underlying level has been confirmed.

An update to this workflow applies migration `0023_localized_drafts`. Deploy through the production workflow documented under [Fedora production service](#fedora-production-service).
