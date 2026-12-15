# Recruitment upgrade evaluation

The owner submits every application and sends every recruitment email outside JobAgent. The Gmail transport accepts reads only. Drafts, exact application package history, original links and downloads remain available locally. The existing Telegram transport and explicit Calendar confirmation remain separate from recruitment delivery.

## Engineering evidence

| Checkpoint | Commit | Evidence |
| --- | --- | --- |
| Manual delivery | `11d8093` | Mock OAuth requests read-only scope. An approved historical draft cannot call the removed send route. The adapter rejects write methods. |
| Knowledge and memory | `abbbc95` | Role guidance and verified evidence are retrieved in the document flow. Versioned style preferences are editable and resettable. Reviewed localized wording uses the existing per-fact profile controls. |
| Document quality baseline | `f4ad8e3` | Six synthetic roles exercise both languages. Real output tests check selectable PDF text, private-note exclusion and pagination. The validator flags unreviewed descriptions and suspicious layout. |
| Matching | `be27cfa` | A read-only evaluation of Devoteam #4 finds the January–March 2027 window. Overall suitability stays below 100. A Morocco-only fixture excludes the French listing without explicit fallback. |
| Discovery | `ceda57c` | A resumed search skips completed query units. LinkedIn listing IDs and Indeed job keys deduplicate direct manual imports. Incomplete leads remain outside automated preparation. |
| Communication | `497dd92` | Job alerts and newsletters are separated from interview intent. Scheduled Gmail continuation has a two-batch cap. The Google Workspace access date is enforced for the scheduler. |
| Autonomous review | `2806cc9` | Pause retains resumable searches. Application readiness shows open questions. Scheduler and notification tests use synthetic fixtures. |

The stored discovery regression was a budget cancellation after 21 of 24 query units. Across those units the adapters reported 314 rows, 312 filtered rows and two existing listings. The zero-new-result count and the unfinished queries describe different outcomes. Search history now preserves both.

Final verification passed **105 backend tests, 16 frontend tests, ESLint, TypeScript and the production build**. SQLite integrity and foreign-key checks passed. Before-and-after fingerprints matched across 23 production tables and six document files. The existing Starlette TestClient deprecation warning remains.

## Synthetic documents for review

| Sample | Pages and checks |
| --- | --- |
| [French CV](output/recruitment-samples/cv-fr.pdf) | One A4 page. Text extraction verified education, verified skills and spoken-language headings. |
| [English stress CV](output/recruitment-samples/cv-en-long-fixture.pdf) | Two A4 pages. The long verified fixture retained its final sentence. |
| [French motivation letter](output/recruitment-samples/letter-fr.pdf) | One A4 page. Text extraction verified employer and role-duty wording. |
| [English draft email](output/recruitment-samples/email-en.txt) | Subject, role and verified skills checked in the test suite. |
| [English motivation letter](output/recruitment-samples/letter-en.pdf) | Synthetic API role and verified team-project wording. |
| [French draft email](output/recruitment-samples/email-fr.txt) | Synthetic backend role and verified skills. |

These locally generated files contain synthetic facts and are ignored by Git. Tests cover structure and selected facts. Naturalness, specificity and visual quality still need the owner's editorial rubric. Incomplete reviewed wording stays a private review issue. Deterministic checks cannot establish that arbitrary text supplied by the owner is semantically accurate or fully localized.

The isolated backend and render subprocess sampled **107 MiB idle and 191 MiB peak RSS**, with a **1.41-second** synthetic CV render. This includes the local test harness and excludes the browser and Ollama. The existing qwen3:0.6b model returned an invalid index in one synthetic structured-selection probe. Document generation remains deterministic. A repeated model benchmark with memory, timing and a human-scored writing comparison remains open.

## Remaining work

- Assignment-specific French and English text still depends on reviewed profile wording. More natural role-specific titles and richer letter personalization need further editorial work. The local Inbox supports spontaneous inquiries for a selected employer and follow-up drafts after a recorded manual submission.
- Direct LinkedIn and Indeed search remains unavailable to this installation through the documented partner paths. Manual import accepts direct listing URLs and pasted descriptions. Automatic Gmail alert extraction and provider-specific synchronization dashboards remain pending permission verification. Regional boards without a verified permitted integration use manual import. [LinkedIn posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview) · [Indeed publisher integration](https://docs.indeed.com/indeed-plus/publisher-js-plugin)
- Scheduled Google REST access is gated from 1 February 2027 pending a supported access path. No internal-use exception was assumed. [Google Workspace quota and agent access guidance](https://developers.google.com/workspace/guides/quota-usage-tiers)
- Production migrations and restart remain pending. The production service stayed stopped. Migrations ran only in synthetic workspaces, and no real integration actions were exercised.

## Focused writing quality checkpoint

The earlier handbook influenced which skills were listed. The previous generator did most of its writing from fixed prompts and sentence fragments. The revised planner uses the handbook’s role titles, ordered responsibility topics, skill priorities and document limits during generation. It ranks project and experience contributions against the posting, selects reviewed wording in the requested language, and stores candidate fact IDs, responsibility excerpts and their connections with the protected document record. For example, the backend letter brings request validation and integration tests forward. The DevOps letter uses the verified Docker and release documentation examples. The letters use the company name and responsibilities from the stored posting. Neutral wording covers cases without verified personal motivation.

CVs have a role heading, a coherent profile, action-oriented contributions, broader verified skills and separately attributed project or work technologies. The renderer keeps selectable text, the blue heading palette and A4 page size. The letter adds a candidate header, date, employer, subject and paragraph spacing. Email drafts name only the attachments selected in CV Studio or intended in the staged package. Written and rendered quality checks produce separate blockers and writing suggestions. Edited prose carries an evidence review blocker because the generator cannot certify its claims. Missing localized wording and weak letter evidence can block readiness. The one-page retry tightens spacing while retaining typography and content. Exact duplicate sentences and bullets can be removed with a review suggestion. Distinct facts in lengthy content remain available for review.

### Review packages

| Synthetic role | French | English |
| --- | --- | --- |
| Backend development internship | [CV](output/recruitment-quality/review-packages/backend-fr/cv.pdf) · [Letter](output/recruitment-quality/review-packages/backend-fr/letter.pdf) · [Email](output/recruitment-quality/review-packages/backend-fr/email.txt) | [CV](output/recruitment-quality/review-packages/backend-en/cv.pdf) · [Letter](output/recruitment-quality/review-packages/backend-en/letter.pdf) · [Email](output/recruitment-quality/review-packages/backend-en/email.txt) |
| DevOps internship | [CV](output/recruitment-quality/review-packages/devops-fr/cv.pdf) · [Letter](output/recruitment-quality/review-packages/devops-fr/letter.pdf) · [Email](output/recruitment-quality/review-packages/devops-fr/email.txt) | [CV](output/recruitment-quality/review-packages/devops-en/cv.pdf) · [Letter](output/recruitment-quality/review-packages/devops-en/letter.pdf) · [Email](output/recruitment-quality/review-packages/devops-en/email.txt) |

All eight synthetic PDFs are selectable one-page A4 documents. Adjacent review reports retain the evidence references and check results. The separate [English renderer stress sample](output/recruitment-quality/review-packages/stress-en-lossless/cv.pdf) intentionally keeps repeated text across two pages and retains the final sentence. In CV Studio, the duplicate-summary fixture compacts to one page. A different fixture retains distinct facts and triggers review for excessive summary length. These checks cover mechanical quality. The owner’s editorial assessment is pending.

A private Devoteam #4 comparison is in the ignored `data/recruitment-review-devoteam-4/` directory. It contains both languages, with two one-page PDFs and an email per language. Existing profile access authorized a disposable snapshot copied from a read-only SQLite connection. The original database, application versions, documents and credentials were outside the generation target. The CV and letter reports in both languages flag missing reviewed evidence or wording. No production migration or restart was performed.

### Local qwen3:0.6b benchmark

Four synthetic cover-letter tasks compared the deterministic planner with a constrained Qwen rewrite against the same evidence and job duties. Each Qwen call used a two-field schema, a 2,048-token context, a 140-token output cap, thinking disabled and immediate unload. Wall time includes loading. Peak memory is the maximum sampled Ollama service cgroup usage, including the inference worker and cache. It excludes JobAgent. The deterministic column measures drafting only. [Synthetic benchmark output](output/recruitment-quality/qwen-comparison.jsonl)

| Task | Deterministic | Qwen wall | Ollama peak | Editorial check of Qwen |
| --- | ---: | ---: | ---: | --- |
| Backend FR | 6.37 ms | 6.319 s | 913.1 MiB | Dropped the candidate contribution and asserted reliability in general terms. |
| Backend EN | 1.99 ms | 5.913 s | 1,058.5 MiB | Retained the API contribution and connected it to the role, with repetitive wording and an unverified outcome. |
| DevOps FR | 1.42 ms | 5.156 s | 1,129.8 MiB | Fluent and grounded. Restated the input in one sentence without the requested link to the job. |
| DevOps EN | 1.76 ms | 5.624 s | 1,124.5 MiB | Linked to the posting by conflating test automation with deployment and release documentation. |

All four responses were schema-valid and selected the correct evidence ID. All stayed broadly in the requested language. Grounding and personalization failed independently of JSON validity, and the earlier invalid-index result still applies to its index-based probe. Runtime writing therefore stays deterministic. Reviewed bilingual sentence banks and deterministic selection are the lightweight alternative for this hardware. A future owner-approved quantized 1–2B local model could be evaluated against the same cases, with grounded rewriting and memory limits as the acceptance criteria. This checkpoint used the installed model.

### Discovery diagnostics

New runs record the first exclusion per examined row and count duplicates separately, with per-provider totals in search history. Counts distinguish contract, geography, age, missing dates or locations, duration, role or keyword mismatch, skill filters and incomplete provider records that reach normalization. The 312 historical filtered rows remain unclassified because their original rejection reasons were never stored. Upstream parser omissions remain outside normalization counts. Verification used mocked providers.

### Regression verification

The complete run passed **107 backend and 16 frontend tests, ESLint, strict TypeScript and the production build**. Targeted document tests cover owner-edited claims, wrong-language prose, attachment intent, distinct contributions, excessive summaries and lossless PDF rendering. The Starlette TestClient deprecation warning remains. The responsibility matcher depends on recognizable headings and topic wording. Semantic accuracy, language register and document suitability still need owner review.

## Advanced opportunity intelligence

| Read-only production observation | Revised behavior |
| --- | --- |
| The latest Jooble run examined 60 listings across three pages. The stored configuration used no publication-age filter and a 50-match limit. It accepted 23 distinct listings and recorded 37 rejections. | The requested match limit caps acceptance. The documented page envelope and JobAgent’s own per-query and per-run budgets bound retrieval. History reports filtered, duplicate, relevant, potential and incomplete counts and explains deferred or capped coverage. |
| The 23 stored Jooble listings had unknown publication dates. The previous rules gave 3 positive and 20 uncertain relevance values. | The same records replayed as 3 relevant, 7 potential, 6 needing information, 6 irrelevant and 1 non-internship. The default view keeps the 10 useful leads. Historical records remain reviewable. Publication dates remain unknown where unconfirmed, including when Jooble supplies an update timestamp without a timezone. |
| #28 had a 275-character excerpt and no retained assessment in the stopped workspace. | The owner can enrich the same record with a public employer link, requisition and full text. The old excerpt produced no identified technical requirements or duties. The owner’s supplied duty summary yielded six responsibilities and five relevant verified projects. It did not establish which technologies are mandatory. The verified skill entries include C, Git and Makefiles. Python, FPGA, RTL, VHDL and QuestaSim were not established as verified skills. Excerpt-only assessments show no percentage meters. |
| #17 and #42 have the same meaningful title and city, and their employer labels normalize to the same name. | They appear for owner duplicate review because the existing Jooble record does not establish the direct employer’s requisition. Confirming the link preserves both records and deduplicates subsequent notices. |
| A previously viewed assessment later appeared pending. The snapshot shows no cached result for #28. | The old trigger could erase a result when listing fields were written, the decision changed, or matching profile facts were edited. The historical write cannot be determined from the available records. Real evidence changes now make the previous assessment stale and queue an eligible scheduled refresh. Provider timestamps and shortlisting preserve current assessments. |

The read-only production snapshot was checked locally. The source probes did not use the production key or OAuth tokens. Forvis Mazars completed one bounded live discovery run in a disposable workspace. It examined three Casablanca results, excluded two irrelevant roles and one stale listing, and added zero opportunities. The command’s peak RSS measurement was 127,256 KiB for 7.21 seconds elapsed. Local model inference was not required for the probe. [Access findings](knowledge/DISCOVERY_SOURCES.md)

## Final opportunity analysis quality

The production database was inspected through an immutable, read-only connection with the backend stopped. The checksum was checked before and after evaluation. The table shows the saved assessment and a local replay from the same posted and verified evidence. Numbers are overall, named technical, role and evidence coverage, respectively.

| Job | Saved | Revised | Why |
| --- | --- | --- | --- |
| #21 · Scalian Embedded Software Engineer | 57 / 50 / 67 / 50 | 55 / 57 / 53 / 38 | C++ and object-oriented programming support stated expectations. Embedded Linux remains a gap with Linux as transferable evidence. Python is preferred. Technical environment and testing tools are visible separately. Final-year engineering or Master’s status needs confirmation. |
| #23 · TRIGO AI Engineer | — / — / 100 / 50 | — / — / 40 / 50 | Programming foundations are a stated and supported broad competency. Agents, LLM applications and automation describe the work. The employer names no technology prerequisite. JobAgent and DOCFLOW offer related evidence with AI-assisted and team scope, respectively. |
| #25 · Scalian AI Quality & Compliance Automation | 40 / 14 / 80 / 33 | 24 / 20 / 29 / 25 | Python and Jira are mandatory named gaps. Generative AI and LLM knowledge, software quality and architecture are broad expectations. Power Automate, MCP and Git appear in the work or environment. C++ is preferred. |
| #28 · Secure-IC / Cadence Embedded Systems Verification | 52 / 33 / 80 / 64 | 39 / 27 / 56 / 24 | The primary French description yields 12 concrete responsibilities and a secure SoC verification summary. Linux and Makefiles are directly comparable. C transfers to embedded C. Python, Bash and hardware verification alternatives need confirmation. Git is visible in the work, and YAML is an example format. Six months is supported. Academic level and French and English proficiency need confirmation. |

The previous parser could match the word “missions” inside a heading, retain a number or heading fragment as a responsibility, skip Cadence’s technical expectations and take company text as the summary. Named technology matching previously collapsed formal prerequisites, context and broad competency into the same presentation. It also treated a related degree or language entry as positive evidence without reliably checking current academic level or proficiency. The revised parser is heuristic and focuses on marked bilingual sections, known heading variants and explicit alternate qualifications. For explicitly repeated bilingual sections it uses the substantive primary posting. Translation discrepancies and unstated thresholds still need owner review.

The current verified profile includes scope-separated DOCFLOW, JobAgent, ft_transcendence, ft_irc, minishell, so_long, Inception, React practice, the two professional internships and education records. DOCFLOW’s Gemini-backed features remain project-level evidence. JobAgent evidence covers requirements, AI-assisted implementation oversight, integrations and testing. Ranked examples identify verified contributions and mark coursework or learning evidence accordingly. The stored profile did not contain verified entries for libft, ft_printf, get_next_line, push_swap or Born2beroot during this replay.

### Local model benchmark

All four stored jobs were in the discovered state. The previous matching route inferred highlights only for shortlisted full postings with matching evidence. Ollama connectivity alone did not trigger inference for these jobs.

The installed qwen3:0.6b was queried over loopback with four synthetic highlight-selection cases. The existing adapter used a 2,048-token context, thinking disabled, structured output, at most two attempts and immediate unload. The cases covered a Python test role, French applied AI, workflow automation and French embedded systems. A lightweight lexical baseline selected the intended evidence in four cases. The model selected unrelated items in the first three cases and returned an out-of-range index in the fourth. Format and index validation accepted three responses. Grounded exact selection was zero of four. Wall times were 3.488, 4.527, 2.734 and 5.950 seconds. The benchmark script can be rerun with the existing model. [Synthetic benchmark](scripts/benchmark-matching.py)

Matching now uses deterministic extraction, evidence comparisons and recommendations for manual and scheduled runs. The app’s local model connection check is still available. The read-only four-job comparison took 1.05 seconds with process peak RSS of 67,424 KiB, including startup and database access. This measures the comparison process, without model inference.

## Production quality and recruitment intelligence

The stopped December 15 workspace was opened through an immutable, read-only SQLite connection. Both migrations ran on a disposable snapshot. The migration comparison preserved all 49 jobs, 3 applications, 14 application events, 8 generated-document records, 93 profile rows and 9 Gmail records. SQLite integrity and foreign-key checks passed on the snapshot. The live database checksum matched before and after the work.

### Stored-case comparison

Counts below are distinct technologies offered by the CV planner, including explicitly attributed project context. They are neither skill scores nor inferred proficiency. French and English gave the same counts on the stored inputs.

| Stored opportunity | Previous → revised CV technology count | Observed change and remaining evidence |
| --- | --- | --- |
| #21 Scalian Embedded | 50 → 3 | Systems contributions move ahead of general workflow work. The posting still requires follow-up on Embedded Linux and current academic eligibility. |
| #23 TRIGO AI Engineer | 48 → 0 | JobAgent and DOCFLOW remain the first projects to review. The planner recognizes integration of AI applications, automation and new functionality. The letter no longer falls back to a SQL and C inventory. The real profile still needs reviewed French and English wording for their distinct contributions. |
| #25 Scalian AI Automation | 50 → 3 | Automation, AI application work and testing surface as separate responsibilities. JobAgent remains relevant with scoped, AI-assisted wording. The stored evidence still leaves Python and Jira gaps. |
| #28 Secure-IC / Cadence | 49 → 5 | Systems and testing evidence get priority. Publication and availability remain unverified even with the owner-enriched full posting. Hardware verification tools, academic eligibility and language levels still require evidence. |
| #49 Rollee | Excluded from active recommendations | The stored record was already marked unavailable after production testing. The original excerpt contains neither the closure notice nor the employer name. The migration retains closure, unknown publication and the September 16 provider update, and moves the malformed employer label into source provenance. The official employer can be entered through enrichment after review. A mock replay confirms that a stale unverified excerpt stays out of alerts and that fresh Jooble sightings cannot reopen it. |

The stored profile has zero reviewed French or English descriptions for projects, experience, education and the profile summary. The former writer therefore had no localized contribution prose and substituted broad skill lists. The revised workspace shows the exact facts to review and marks weak letters incomplete. For JobAgent, retain the distinction between setting requirements, overseeing AI-assisted implementation, integrating services and testing. For DOCFLOW, specify the candidate’s own verified work separately from the team’s Gemini-backed functionality. Review academic status and localized schooling context before adding it. No wording was promoted to the real profile.

### Documents and communication

The applied-AI synthetic examples use personally scoped document-upload tests and workflow requirements, with AI assistance and team scope stated where relevant. The letters connect those contributions to the posting and identify evaluation of AI-assisted workflows as a learning objective. The emails use one contribution and keep attachment wording conditional. Both languages preserve names, institution dates and technical terms. The synthetic documents establish editorial and rendering behavior with supplied reviewed facts. They do not establish the candidate’s suitability for TRIGO.

| Synthetic sample | French | English |
| --- | --- | --- |
| Applied AI CV | [One-page CV](output/recruitment-production-quality/applied-ai-fr/cv.pdf) | [One-page CV](output/recruitment-production-quality/applied-ai-en/cv.pdf) |
| Applied AI letter | [Motivation letter](output/recruitment-production-quality/applied-ai-fr/letter.pdf) | [Motivation letter](output/recruitment-production-quality/applied-ai-en/letter.pdf) |
| Applied AI email | [Draft](output/recruitment-production-quality/applied-ai-fr/email.txt) | [Draft](output/recruitment-production-quality/applied-ai-en/email.txt) |

Replaying stored mail returned six alert setup confirmations, two career newsletters and one promotion. The prior rules already recognized the two newsletters on a fresh replay. Their stored classifications remained legacy interview labels until review. The new reclassification action preserves owner-reviewed messages and application links and changes local records only. The sample mailbox had no extractable listing. Synthetic tests imported an explicitly attributed listing from a stored native alert without opening its URL. Native excerpts frequently omit a direct link or an employer. Those cases continue through manual import.

### Scheduler and operational verification

The recorded Jooble search was paused after five requests. Its five query reports each retained page one and the same next-page cursor. The scheduler previously held its executor through successive minute cooldowns until a five-minute slice ended. The new scheduler yields when gates close, preserves all page and quota data and schedules another eligible slice. An isolated mock run crossed midnight UTC with a one-request daily budget, resumed page two and retained one job despite a repeated row. Gmail, Calendar and notification tasks ran while Jooble waited. Another regression restarts the backend with an interrupted checkpoint and resumes the same search and cursor. The daily ledger remains authoritative. Terminal per-query and per-search coverage caps surface as partial results and are bounded by the existing provider limits.

Telegram checks current listing and interview status again at dispatch. The test queues an interview reminder, cancels the event locally and verifies that the message never reaches the mock bot. Attachment validation and approval tests use actual synthetic files and exact saved revisions. Existing approval and submission actions stay separate. No real Telegram message, Gmail write, Calendar change or application submission was used for verification.

Relevance and document matching are deterministic. The local wording assistant suggests translations only for recognized complete statements and requires explicit review. No inference, additional model or paid service was introduced. Open status is time-bounded even on authorized employer-board observations. Dynamic external pages, insufficient excerpts and apparent closure without an explicit notice still require owner review.

### Manual acceptance after deployment

1. In Discovery, open #49 and check its closed state, unknown publication, provider update and preserved employer label. Confirm that it is absent from active recommendations and Telegram’s authorized `/jobs` results.
2. Review both languages for the selected JobAgent and DOCFLOW contributions. Prepare fresh #23 CVs, letters and email drafts, and inspect what each attributes to the candidate and team.
3. Reclassify the unreviewed Inbox batch. Check that the two advice messages are newsletters and setup confirmations do not offer an importable listing. Keep actual recruiter invitations and their application associations.
4. On a configured saved search, observe a queued Jooble page and its continuation without resetting the daily ledger. Check that other task clocks advance. Pause and resume from the dashboard.
5. Review the selected package files and its warnings. Approve the exact package, request changes and verify that the previous approval is historical. Compare recruiter-only and private ZIPs. Record manual submission only after the external application was sent by the owner.

### Final checks and resource use

The final run passed **191 backend tests and 19 frontend tests**, plus ESLint, strict TypeScript, the production build and the local security regression suite. Alembic reported no schema drift on the migrated copy. The existing Starlette TestClient deprecation warning remains. The French and English applied-AI CVs and letters were inspected as both rendered pages and extracted text. All twelve standard synthetic PDFs across applied AI, backend and DevOps were one-page A4 documents with selectable text. The separate renderer stress sample retained its ending across pages. Headless Chrome opened the localization queue, rendered the CV editor at 390, 768 and 1440 pixels without horizontal overflow, and reordered selected projects with the keyboard in a disposable loopback workspace.

A local run generated the six bilingual review bundles and stress sample in **19.92 seconds**, with **115,592 KiB peak RSS** reported by GNU time for the process or its children. The isolated FastAPI server used **104,832 KiB idle RSS**. These measurements cover synthetic rendering and a temporary server. They do not measure production with live integrations, Chromium or model inference.

## Candidate knowledge and bilingual production replay

Three causes explained the sparse TRIGO documents. The earlier localization view stored approvals but had no persistent draft queue. The structured CV omitted institution and period values embedded in legacy verified education entries. Skill selection required named technologies or narrow literal overlap, so a posting with broad programming criteria could select no technical skills.

The production queue contains 12 French and 12 English drafts for nine projects, both internships and the professional summary. The API returned the same pending counts after restart. Headless Chrome displayed both editable queues, grouped skill sources and recovered education. It checked the profile at 390, 768 and 1440 pixels without horizontal overflow. The staging operation retained the original profile facts and left approval to the owner.

The replay used the four stored postings and a disposable copy of the candidate profile. It approved the proposed wording on that copy to exercise the usual CV Studio routes and generated a CV, letter and email per language and role. The documents had selectable text. The 16 PDFs were one-page A4 files with no blocking document-quality warnings. The French TRIGO CV’s vertical text span increased from 43% in the prior saved CV to 85% in the replay. The English replay spanned 79%. The rendered page geometry and extracted content were reviewed separately.

| Posting | Document evidence | Assessment and review |
| --- | --- | --- |
| #23 TRIGO | JobAgent requirements and workflow testing with AI assistance, plus DOCFLOW’s team-level functionality. The CV lists API integration, TypeScript, JavaScript and Git. | Overall and technical match stay unscored. The posting lists broad competencies. The drafts make no claim of independent model training or ownership of team AI features. |
| #25 Scalian AI Automation | JobAgent workflow evaluation and a verified testing example. | Overall 24. Python, Jira and the relevant AI qualification gaps remain visible. |
| #21 Scalian Embedded | IRC command implementation and programming foundations. | Overall 55. Linux experience, Embedded Linux and academic eligibility remain separate. |
| #28 Secure-IC / Cadence | IRC commands and Unix coursework support software-side reasoning. The letter identifies interface verification as a learning objective. | Overall 39. Hardware verification, academic eligibility and language levels still require confirmation. |

The imported CV and French and English reference CVs were inspected locally. Verified institutions and recorded periods were reused. Degree equivalence, graduation timing, individual feature ownership on team projects and language proficiency still require owner confirmation where the verified profile lacks them. Scope distinctions come from the original facts and the reviewed wording. The renderer and application planner use approved wording exclusively.

The validated production backup is `backup-20261215T200553Z-d52de71e`. Migration `0023_localized_drafts` added the draft table. The post-deployment check matched 93 original profile rows, one imported CV, 49 opportunities, three applications, 14 application events, nine generated document records and their file bytes, nine recruiter messages, and interview records against the backup. SQLite integrity and foreign-key checks passed. Replaying eight bundles used about 114 MiB peak process-or-child RSS over 34 seconds. The production systemd service reported about 84 MiB shortly after restart.

The project checks cover 193 backend tests, 20 frontend tests, ESLint, strict TypeScript, the production build and an isolated Alembic schema comparison. The existing TestClient deprecation warning remains.

Run the owner review in **My profile → Localization → Localized wording review**. Save any interim edits as drafts, then approve an individual entry or check **Include in approval** for each reviewed entry and approve the selection. Repeat for the other language. After approval, prepare fresh TRIGO versions in CV Studio. The replay artifacts are private test material and the real application package retains its saved versions.
