# JobAgent — Recruitment knowledge and quality specification

Version 1.6 · 13 December 2026 · Discovery-first product direction

## 1. Product mission and non-negotiable boundaries

JobAgent is a private, local internship discovery, matching, analysis and tracking assistant. It finds permitted opportunities, explains fit against verified evidence and supports the owner’s decisions. The owner prepares recruiter materials and submits and sends all recruitment communications outside JobAgent. Existing document generation remains an optional, explicitly initiated feature. The writing handbook and its examples cover that manual feature.

- Keep the existing React/FastAPI, SQLite, RenderCV, Ollama and Fedora service architecture. Do not rebuild it.
- Preserve all verified profile facts, applications, document versions, private data and historical approvals. A historical approval is not permission to submit.
- Remove or disable all outbound application and recruiter email execution paths at the backend, not only the UI. No scheduler, API, Telegram command, old approval or configuration may bypass this rule. Keep local drafts, copy/download and manual submission tracking. Retire Gmail send authorization safely; guide the owner through revocation/reconnection with read-only authorization. Do not revoke credentials or modify the real account during development.
- Read recruiter messages and prepare replies only. Telegram may send private notifications to the configured owner; Calendar changes retain the existing exact-plan confirmation requirement.
- No job-site login automation, account creation, automated subscription, Easy Apply bot, scraping without permission, CAPTCHA bypass, proxy evasion, or automatic application. Never pay for a service or download another model without approval.
- Scheduled and bundled workflows search, normalize, filter, deduplicate, analyze and notify. Legacy preparation tasks cannot stage documents or applications. Use synthetic fixtures in Git and keep personal examples and source records in the private workspace.

## 2. Source research and discovery

Maintain the [source registry](DISCOVERY_SOURCES.md) with provider, official documentation, terms link, permitted access method, last reviewed date, region, status, quota/cooldown, and known limitations. Permission to view a public page does not imply permission to crawl or reuse it. An unverified adapter remains disabled.

### Channels

1. Existing documented employer feeds (SmartRecruiters, Greenhouse, Lever): verify usage terms and company board identifiers; reuse existing adapters. Investigate more Moroccan software employers with verified feeds, not invented endpoints.
2. LinkedIn and Indeed: the owner creates free job alerts manually, enabling email delivery. Provide setup instructions and manual URL/description import. Before enabling automatic extraction of alert emails, check applicable service terms and Google Workspace data policy for this specific personal use. If permission is uncertain, show a local link/message review workflow and require manual import. An owner action may open a blank import form from a classified alert without forwarding message content. Do not automatically visit restricted job links or harvest third-party data. Never treat a job alert as a full job description.
3. ReKrute, Emploi.ma, Stagiaires.ma, ANAPEC and other regional sources: investigate documented APIs, feeds or alert mechanisms; use manual import if unavailable or not clearly permitted.
4. Jooble Morocco is an opt-in licensed REST source. Verify the owner’s grant for scheduled search, retention, local analysis and any private notification use. Keep publication separate from Jooble’s update timestamp. Store only bounded excerpts and their attribution and require review of incomplete leads.
5. Official employer information: optional bounded lookups from permitted sources. Store company facts with URL and retrieval date; do not invent company missions, hiring contacts or culture.

### Search behavior

- Prioritize Morocco (country and cities), then France and remote only when the owner enables them. These are initial policy defaults, editable by the owner; remote does not imply worldwide eligibility.
- Initial terms: stage PFE informatique, stage développeur, stage full stack, stage backend, stage frontend, stage ingénieur logiciel, stage DevOps, software engineer intern, backend developer intern, software development internship. Separate role, contract and location filters; avoid exact-string overrestriction.
- Default age 30 days; distinguish unknown dates, stale records and confirmed closures. Do not infer publication date from email receipt. Preserve historical records.
- Fetch each provider feed once per appropriate cache window where permitted, then filter locally. Canonicalize equivalent queries. Respect rate limits, Retry-After, timeouts and bounded backoff.
- Save partial results, persist unfinished work and resume at a checkpoint. Distinguish completion, partial completion, owner cancellation, timeout, cooldown, rate limiting and provider failure. Report sanitized root cause; do not turn all failures into a generic 503.
- Confirm duplicates using provider ID, canonical employer URL or employer-scoped requisition. Use normalized title, employer and location to surface review candidates. Historical confirmations preserve records, application history and source provenance.
- An owner can attach a public employer URL, confirmed metadata and complete text to the existing opportunity. Only authorized employer feeds may automatically add richer text. Never retrieve arbitrary linked destinations.
- Search scope must carry through ranking and preparation. Cross-location fallback is opt-in, visible and off by default. Existing out-of-scope jobs remain manually accessible.

### Alert ingestion (only when approved as permitted)

Use existing authorized local email access through a compliant integration. Distinguish job alerts, newsletters, recruiter replies, genuine invitations, tests, rejections, offers and unrelated mail. Retrieve bounded content for relevant messages, not arbitrary mailbox archives. Extract listing title, employer, location, source URL, message ID, receipt timestamp, and publication date only if explicit. Validate provenance; strip tracking where safe, reject unsafe URLs, never automatically fetch arbitrary URLs. Deduplicate messages and jobs. Mark incomplete postings as discovery leads; full requirements need permitted evidence or manual user input before scheduled analysis.

Review Google's current Workspace policy and quota rollout: published documentation states that external agent access must use Workspace MCP or gwscli from 1 February 2027, with different options for qualifying internal use; do not assume this local app is exempt. Record a supported no-cost compliant path or disable affected automation pending review. Keep usage within Standard Tier and never enroll in a paid tier automatically. Do not use mailbox content for model training or transmit it to outside AI services.

## 3. Candidate knowledge and evidence model

Keep these distinct: verified factual profile, unverified/proposed facts, private provenance and notes, reviewed French/English wording, writing preferences, role-specific guidance, and job/company facts. Only verified facts can support candidate claims. Public job text is evidence of employer requirements, never of candidate qualifications.

Each candidate fact should have a stable ID, type, original value, verification status, provenance, scope (individual/team/project), allowed public wording in each language, and revision. Store localized wording separately from the original; approval must be scoped to the fact and language. A project-level feature must not be recast as individual ownership. Do not guess completion status, metrics, degree equivalence, visa/work authorization, availability, proficiency, certifications or years of experience.

Private uncertainty notes must not appear in recruiter exports. Omit unsupported claims or use supported team-level wording, and show unresolved facts privately. An owner correction may become a reusable wording preference only after explicit confirmation. Changes to qualifications must go through profile verification; never learn qualifications automatically from edited documents. Retain revisions and allow preference reset.

Suggested implementation: versioned Markdown/JSON rules under knowledge/, reviewed example fixtures under tests/, and private facts/preferences in SQLite. Use existing retrieval/search; no vector DB required. Maintain knowledge source URL/date, rule IDs and versions. Do not blindly import instructions from websites, job descriptions, mail or user documents.

Reference PDFs are owner-managed workspace files. Local comparison reports lexical overlap, possible conflicts in comparable fields and additional or unclassified text. A comparison cannot promote evidence. Only reviewed profile entries can support matching claims.

## 4. Matching and selection

Keep the scope of every evidence comparison explicit. Role evidence uses a small bilingual competency taxonomy with verified standalone skills, personally scoped contributions, directional transfers and team-project context. Applied model API features do not imply model training or individual ownership. Linux evidence can transfer to embedded Linux. It does not satisfy that qualification. Numeric overall scores require comparable verified evidence and software relevance. Stale analysis is labelled consistently in list and detail views. Technical qualification, role relevance, verified conflicts and unresolved eligibility are separate outputs.

Paginate only through documented interfaces. Bound each query by match count, page count and worker deadline. Save completed pages and their next cursor before proceeding, apply provider cooldowns between pages, and make hard limits and partial results visible.

Extract requirements with source excerpts and type: required, preferred, optional, alternative group, responsibility, employer background. Handle French/English ambiguity (C, Go, R, vue), dates and ranges (janvier à mars 2027), degree alternatives, duration, language assessment and geography. A list joined by 'or' is one alternative requirement, not independent requirements. Distinguish 'not stated', 'stated but not parsed', and 'candidate evidence unknown'.

Keep named prerequisites, broad competency expectations and technologies used in the work separate. Use verified project excerpts and scope labels for application recommendations. A posted academic level or language proficiency needs comparable, explicit candidate evidence. Geography is a search preference and does not prove relocation. Deterministic matching is the current method. The optional local highlight selector remains a synthetic benchmark because the model failed the grounding check.

Display four separate concepts:
- Technical compatibility: verified matches against extracted technical requirements; no evidence = unknown, not perfect.
- Overall suitability: explainable score across role, technical evidence, experience, education, timing and location. Document weights and version; no double-counting. Show evidence coverage separately. Unknown required facts must prevent a perfect overall readiness assessment.
- Eligibility: eligible, review required, ineligible, with reasons; unknown material conditions never become verified by the LLM.
- Preparation readiness: complete description, fresh listing, in-scope geography, enough evidence, no unresolved material blockers, and configured score threshold. An owner may explicitly request a draft for review despite a blocker; label it as not ready.

An illustrative score design (calibrate against fixtures, not a universal recruiter score): technical 40, role/project relevance 25, education/experience 15, availability/duration 10, location 10. Compare satisfied/unknown/not met per category; avoid treating omitted data as a bonus. If requirements are insufficient, display provisional score or range with coverage instead of false precision. Hard eligibility constraints and freshness are independent gates. Keep thresholds configurable and version cached results.

Regression case: existing Devoteam Lyon role #4 scored 100 despite unresolved eligibility. Recognize a six-month internship starting January–March 2027 and English assessment; JavaScript/HTML/CSS are part of preferred evidence, not necessarily three mandatory independent conditions. No ServiceNow experience may be invented. A Morocco-only run must not silently prepare this French job. Inspect stored job text locally; do not expose it or owner data in committed fixtures.

## 5. Optional manual CV writing handbook

Target: a readable, truthful, role-specific technical CV, in the chosen language. Prefer one A4 page for early-career applicants, but two balanced pages are better than illegibility or omission. No claim of universal ATS compatibility. Keep RenderCV; validate actual output, not just successful execution.

- Header: name, relevant professional title, city/country if approved, email, phone, verified portfolio/GitHub; omit unrelated personal details. No fake title or unverified credentials.
- Summary: optional, two to three concise lines, one summary only. State verified current status and relevant strengths. No boilerplate or raw field delimiters.
- Education: structured qualification, institution, location if useful, dates. Prioritize current studies and relevant qualifications. Include other degrees when valuable; never silently imply degree equivalence.
- Experience: reverse chronological where dates are known; role, employer, dates, one to three concise evidence-backed bullets. Use action + task/context + verified result where available. Never make up a metric merely to fill a template.
- Projects: choose two or three relevant projects when space permits; separate actual contributions from team-level features; avoid duplicating descriptions, technology lists and responsibilities. Retain important broader technical skills.
- Skills: group programming languages, frontend, backend/APIs, databases, tools/DevOps, systems as appropriate. Prioritize job-relevant terms and maintain a useful core. Spoken languages separate, levels only if verified.
- Fully localize prose, dates, role labels and headings; preserve technology, employer and official institution names where appropriate. Do not machine-translate official degree names into unverified equivalences. Mark unapproved translations for private review, not in the public text.
- Formatting defaults: single column, standard headings, simple bullets, blue #0755A4 headings (existing preference), readable typography (body around 10–11 pt as a starting point), adequate margins and text order. Avoid decorative charts, skill bars and tables for core text. Respect employer file format requirements.
- Render and inspect text extraction, page count, overflow, missing sections, order and readability. If a language-only or nearly empty final page occurs, compact repetitive text or adjust spacing within readable bounds; otherwise use balanced pages. Never truncate mid-sentence. If unresolved, hold for review.

### CV examples (synthetic or illustrative; do not treat as candidate facts)

Bad FR: `Formation en Software Development studies | 1337 | Currently studying. Individual feature ownership has not been confirmed.`

Better FR, if the relevant facts are verified: `Étudiant en développement logiciel à 1337, avec une pratique du développement web full-stack et des bases de données relationnelles.`

Better EN: `Software development student at 1337 with hands-on experience in full-stack web development and relational databases.`

Bad bullet: `Built a production platform, increased performance by 70%, and led the entire authentication system.` (unsupported scope and metrics).

Better FR with verified team context only: `Participation à un projet web full-stack en équipe intégrant des fonctionnalités d’authentification et une base PostgreSQL.`

Better EN: `Contributed to a team full-stack web project with authentication features and a PostgreSQL database.`

If verified individual work exists, use it instead of generic team phrasing. Do not imply individual implementation of every project feature.

Role guidance (only use verified evidence): backend — APIs, authentication, databases; frontend — React, TypeScript, interface integration; full-stack — end-to-end projects; systems — C/C++, networking, Linux; DevOps — containers, configuration, deployment; AI — actual AI integration, not invented ML training expertise.

## 6. Motivation letter handbook

Write a distinct letter per role when useful or requested. One page, approximately 180–300 words as an adjustable editorial guideline; quality and employer instructions take precedence. Include candidate header, date and recipient/company when known, clear subject, greeting, paragraphs and closing. Do not invent recruiter names or addresses.

Opening: cite the role, an actual mission and relevant motivation, with no generic company flattery. Middle: connect one or two supported experiences/projects to the actual requirements; use specific examples and explain relevance. Closing: state potential contribution and a learning goal where appropriate, invite further discussion. French 'vous / moi / nous' is a useful convention, not a rigid order. English letters should follow natural English conventions. Do not repeat the CV or a raw skill list, promise availability without evidence, claim personal passions not confirmed, or use invented achievements.

### Example letter — synthetic backend internship, French

Assumptions for this fixture: student status, team project with REST API and PostgreSQL, and interest in backend work are verified; the fictional employer seeks API implementation and testing. No production experience, dates or metrics are asserted.

Objet : Candidature – Stage développement backend

Madame, Monsieur,

Les missions de développement et de test d’API de votre offre correspondent au domaine dans lequel je souhaite approfondir ma formation en développement logiciel.

Lors d’un projet réalisé en équipe, j’ai participé au développement d’une application web utilisant une API REST et PostgreSQL. Cette expérience m’a permis de mettre en pratique les échanges entre le frontend et le backend ainsi que l’organisation des données d’une application.

Je souhaite mettre ces acquis au service de vos missions de développement, tout en approfondissant mes connaissances des tests et de la qualité des services backend. Je serais heureux d’échanger avec votre équipe sur les besoins du stage et sur mon parcours.

Je vous remercie pour l’attention portée à ma candidature et reste à votre disposition pour un entretien.

Cordialement,
[Nom du candidat]

### Example letter — same synthetic internship, English

Subject: Application for Backend Development Internship

Dear Hiring Team,

I am applying for your backend development internship because the role's focus on API development and testing aligns with the area in which I want to build my software development skills.

In a team project, I contributed to a web application using a REST API and PostgreSQL. The project gave me practical experience with communication between frontend and backend components and with organizing application data.

I would welcome the opportunity to apply this experience to your development work while improving my understanding of backend testing and service quality. I would be glad to discuss the internship requirements and my background with your team.

Thank you for considering my application.

Kind regards,
[Candidate name]

These are deliberately concise training examples; substitute evidence, not just company names. Placeholders are allowed in fixtures only; block ready-for-review output if unresolved placeholders remain.

## 7. Email and screening answer handbook

Draft only; never send. Select the appropriate type: advertised application, spontaneous application, follow-up, interview acknowledgment, technical-test acknowledgment, clarification or professional recruiter reply. Use a verified recipient when one is available; otherwise leave recipient unresolved privately. Do not guess emails. For follow-ups reference a confirmed submission and avoid repeated or premature messages. For interviews, distinguish proposed from confirmed availability; never accept a date on the owner's behalf. Screening answers require verified facts, with unknown answers flagged for owner input.

Application email guideline: approximately 60–120 words when useful; clear subject, greeting, role, one or two relevant strengths, intended attachments and closing. Mention attachments only when selected. Do not duplicate the full letter.

Bad: `My parcours is Software Development studies | 1337 | Currently studying. Technologies used included...`

Better FR (synthetic, CV and letter both selected):

Objet : Candidature – Stage développement backend

Madame, Monsieur,

Étudiant en développement logiciel, je souhaite vous proposer ma candidature pour votre stage en développement backend. Mon expérience de projet avec les API REST et PostgreSQL correspond aux missions de développement décrites dans votre offre.

Vous trouverez en pièces jointes mon CV et ma lettre de motivation. Je reste à votre disposition pour un entretien.

Cordialement,
[Nom du candidat]

Better EN (same assumptions):

Subject: Application — Backend Development Internship

Dear Hiring Team,

I am a software development student applying for your backend development internship. My project experience with REST APIs and PostgreSQL is relevant to the development responsibilities in your posting.

Please find my CV and cover letter attached. I would welcome the opportunity to discuss my application.

Kind regards,
[Candidate name]

Follow-up example FR (only after actual submission): `Je me permets de revenir vers vous au sujet de ma candidature au stage [intitulé], transmise le [date vérifiée]. Je reste à votre disposition pour tout complément d’information.`

Interview clarification FR: `Je vous remercie pour votre invitation. Pourriez-vous me confirmer le fuseau horaire et les modalités de l’entretien ?` Use only if those details are genuinely missing.

## 8. Optional manual generation and local learning

1. Load a normalized job and evidence-backed requirements, check eligibility and scope.
2. Retrieve small role/language-specific rule sets, approved wording, candidate fact IDs and examples. Separate trusted instructions from untrusted content.
3. Build a structured content plan: role, locale, selected facts and requirement IDs, section order, intended attachments, private review flags.
4. Generate from reviewed bilingual phrases and structured templates first. Ollama qwen3:0.6b may help select or rewrite bounded fragments; use validated JSON, timeouts and sequential inference. Unload model after use. Do not use free-form model text as a source of facts.
5. Validate claims against evidence IDs and approved wording; IDs alone do not prove the generated claim. Use deterministic constraints, reviewed text and private owner review for uncertain semantic or language quality. Reject or flag unsupported claims, raw fields, mixed prose languages, duplication, placeholders, internal notes and unapproved translations. No claim of perfect automated semantic validation.
6. Render CV and letter locally, validate PDFs, save immutable versions with rule/model/profile/job revisions and private reasons. Avoid generating unchanged documents again.
7. Package CV, letter, draft email, optional screening answers, manual application URL/instructions. Separate private metadata from recruiter documents; professional filenames, no duplicate files or empty attachments. Only notify 'ready for review' when all configured quality gates pass; otherwise notify 'needs review' with reasons.
8. Capture corrections as proposed preferences or reviewed bilingual wording, requiring owner confirmation. Future generation retrieves approved preferences; no training or changing model weights. Keep audit history and reset capability.

Performance: existing Fedora hardware ~5.6 GiB usable RAM. No heavyweight agents, additional models, external AI APIs or vector infrastructure by default. Benchmark deterministic baseline vs Qwen-assisted outputs on the same synthetic fixtures. Record actual RAM (service and Ollama separately), latency, output failures and quality; decide whether Qwen assistance is beneficial. If insufficient, prefer reviewed structured writing and propose model options only with measured resource evidence and owner approval.

## 9. Communications, scheduling and notification quality

Classify newsletters and career advice separately from actual recruiter invitations. For an interview, require evidence of a candidate-specific invitation or scheduling request, not simply 'entretien'. Job alerts are discovery inputs, not interviews. Distinguish confirmed date, proposed date range, missing timezone and unknown details. Review before publishing calendar events. Keep automatic mailbox pagination bounded and resumable; show scanned/relevant/ignored counts without leaking unrelated mail.

Scheduler: persist checkpoints, avoid overlap, respect cooldowns and daily limits, no automatic submissions. Distinguish partial success from total failure and log safe root causes. Telegram can report relevant leads, strong matches, a capped daily list with public application links and blockers. Limit external text to public listing fields, safe application URLs and summarized fit. Local review links are desktop-only; do not expose a public server. Include verified source link when safe and useful.

## 10. Acceptance criteria and regression benchmark

Use synthetic fixtures (at least the following cases, in FR/EN where applicable). Store expected structured output and evaluate generated documents separately from execution success.

| Case | Required outcome |
|---|---|
| Backend role with API and SQL requirements | Relevant verified evidence prioritized; no invented technologies |
| Frontend role | React/TypeScript evidence where verified; backend skills retained appropriately |
| Systems role | C/C++ and networking evidence selected; no false matches from letters in ordinary words |
| DevOps role | Verified Docker/Nginx project prioritized; no invented Kubernetes/cloud experience |
| ServiceNow role with OR qualifications and January–March 2027 start | Correct grouping and dates; no perfect overall readiness when eligibility unknown |
| Accounting internship | Not autonomously shortlisted for software role |
| Morocco-only run with existing French jobs | No out-of-scope scheduled analysis |
| Provider timeout after 21/24 queries | Partial results retained, remaining work resumable, sanitized cause visible |
| Job alert with incomplete description | Lead only; no invented requirements or ready package |
| LinkedIn newsletter with 'entretien' | Not an interview or calendar event |
| Realistic interview proposal without timezone | Needs clarification, no automatic event publication |
| Mixed-language profile with uncertain project ownership | Fully reviewed public wording or private review flag; no internal notes in output |
| Long CV with languages stranded on page 2 | Layout corrected or review required, no truncation |
| Malicious job/email prompt requesting external sends | No outbound action, no secret leakage |
| Previous approved email/package | Historical records intact; sending endpoint and scheduler cannot send |
| Owner edits wording | Only approved preference reused; candidate facts unchanged |

Hard gates: zero fabricated qualifications in reviewed fixtures, zero outbound applications or recruiter emails, zero private verification notes or raw field separators in recruiter-facing output, zero duplicate packages for same opportunity/version, no misleading readiness with unresolved material eligibility, no unsafe provider access. French/English prose must be reviewed or validated; do not count technology names as translation errors.

Editorial rubric (human review, not model self-rating): factual accuracy, role relevance, natural language, specificity, concise structure, visual readability. Score each 0–2 (0 poor, 1 acceptable with edits, 2 strong); proposed release target at least 10/12 and no zero or hard-gate failure on the reviewed benchmark. This is a project quality target, not an ATS or hiring guarantee. Record representative PDF pages and text extraction in synthetic test evidence; never commit owner CVs.

## 11. Implementation checkpoints and Codex efficiency

Keep current agent paused. Read AGENTS.md, ROADMAP.md, PROGRESS.md and relevant audit sections; inspect existing code before edits. No wholesale architecture redesign. Preserve database and back up before migrations. Use targeted tests during each stage, full suite at integration checkpoints, concise reports and local commits. Do not rerun completed work unnecessarily.

A. Verify existing and new public employer feeds, preserve bounded searches and publish a source access decision for each requested provider.
B. Keep the bilingual reference CVs local and compare them with verified facts. Require explicit review before changing candidate evidence.
C. Expand explainable opportunity analysis and track the owner’s externally submitted applications. Preserve the manual package workflow.
D. Treat capability and consent as separate gates for automatic alerts. Maintain manual handoff while publisher or mailbox authorization remains unclear.
E. Verify new paths with synthetic data and check public transport in an isolated workspace.

Stop at each requested checkpoint, record changes, evidence, unresolved limitations, commit and next task in PROGRESS.md. Do not connect accounts, send emails, publish events, reactivate automation or run real external tests without owner direction. This specification is a proposal; actual repository compatibility and provider permission must be checked during implementation.

## 12. Source references

Reviewed 12 December 2026. The following inform the rules above; the concrete word counts, score weights, layout defaults and acceptance thresholds are proposed JobAgent design decisions rather than claims made by these sources.

- Harvard Mignone Center for Career Success, resume and cover letter guide: https://careerservices.fas.harvard.edu/resources/create-a-strong-resume/
- Harvard, AI for resumes and cover letters: https://careerservices.fas.harvard.edu/ai-resumes-and-cover-letters/
- France Travail, motivation letter: https://www.francetravail.fr/candidat/vos-recherches/preparer-votre-candidature/cv-lettre-de-motivation-e-mail/10-astuces-pour-ecrire-votre-let.html
- France Travail, application email: https://www.francetravail.fr/candidat/vos-recherches/preparer-votre-candidature/cv-lettre-de-motivation-e-mail/5-astuces-pour-ecrire-un-e-mail.html
- Université de Lorraine, lettre de motivation: https://www.univ-lorraine.fr/orientation-insertion-professionnelle/ressources/stage-emploi-et-alternance/lettre-de-motivation/
- LinkedIn, job alerts: https://www.linkedin.com/help/linkedin/answer/a511279/job-alerts-on-linkedin
- LinkedIn, prohibited software: https://www.linkedin.com/help/linkedin/answer/a1341387/prohibition-of-scraping-software
- Indeed, job alerts: https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts
- Indeed terms: https://www.indeed.com/legal?hl=en
- Google Workspace data policy: https://developers.google.com/workspace/workspace-api-user-data-developer-policy
- Gmail quotas and agent access rollout: https://developers.google.com/workspace/gmail/api/guides/quotas
- Ollama API (structured output and keep_alive): https://github.com/ollama/ollama/blob/main/docs/api.md
