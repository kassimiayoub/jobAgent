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
