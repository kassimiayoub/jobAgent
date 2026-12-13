# Discovery source coverage

Reviewed 13 December 2026. Automatic adapters use documented public listing interfaces or access explicitly permitted by the provider. Native alerts are a separate channel. Manual import stores a pasted link and description locally without fetching the site.

| Source | Available route | Evidence and limits |
| --- | --- | --- |
| LinkedIn | Native job alerts and manual import | The documented API posts jobs for authorized partners. LinkedIn prohibits automated scraping. No free sanctioned direct candidate search or RSS endpoint was established. [Alerts](https://www.linkedin.com/help/linkedin/answer/a511279) · [Posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview) · [Automated access restrictions](https://www.linkedin.com/help/linkedin/answer/a1341387) |
| Indeed | Native job alerts and manual import | The search publisher plugin is a partner integration. Automated direct search is disabled. [Alerts](https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts) · [Publisher plugin](https://docs.indeed.com/indeed-plus/publisher-js-plugin) · [Morocco terms](https://ma.indeed.com/legal?hl=en) |
| ReKrute, Emploi.ma, Stagiaires.ma, ANAPEC | Manual import | No documented permission for a free automated candidate listing API was established. [ReKrute terms](https://www.rekrute.com/fr/conditions-utilisation.html) · [Emploi.ma terms](https://www.emploi.ma/conditions-generales-utilisation) · [Stagiaires.ma](https://www.stagiaires.ma/) · [ANAPEC government listing](https://www.emploi-public.ma/fr/administration/anpec?status=all) |
| Inetum, ALTEN, Devoteam, SQLI, Coface, Scalian, TRIGO, Talan | Automatic SmartRecruiters | Employer Posting API queries use fixed verified tenants. The discovery-first release adds SQLI, Coface, Scalian, TRIGO and Talan. [Posting API](https://developers.smartrecruiters.com/docs/posting-api) · [SQLI board evidence](https://jobs.smartrecruiters.com/SQLI1/744000158292600-senior-it-talent-acquisition-) · [Coface listing](https://jobs.smartrecruiters.com/Coface/744000156352470) · [Talan board evidence](https://jobs.smartrecruiters.com/Talan/744000163422079-stage-supply-chain-logistique-h-f-) |
| Nuitée | Automatic Greenhouse | Public Job Board API. The worker reads one board response per run. [API documentation](https://developers.greenhouse.io/job-board.html) |
| Scaleway, Theodo Maroc | Automatic Lever | The worker reads one public response per board per run. The Theodo query filters to Casablanca. [API documentation](https://github.com/lever/postings-api) · [Theodo Casablanca board](https://jobs.lever.co/theodo?location=Casablanca) |
| Screeningpass, Arbeitnow | Existing automatic adapters | Bounded France and Europe results respectively. These adapters were outside the live probe below. [Screeningpass API](https://www.screeningpass.ai/en-us/guides/job-search-api-mcp/) · [Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api) |
| HelloWork | Permission-gated | The existing adapter requires licensed access. |
| Capgemini Engineering, Sofrecom Maroc, CGI, Orange Business | Official careers pages and manual import | No authorized automated listing interface was verified for these employers. [Capgemini Morocco](https://www.capgemini.com/ma-en/careers/join-us) · [Sofrecom](https://www.sofrecom.com/jobboard/travailler-chez-sofrecom/candidat.html) · [CGI Morocco](https://www.cgi.com/maroc/fr/carrieres) · [Orange Business Morocco](https://orange.jobs/fr/fr/orange-business/maroc) |
| Intelcia, BCP, IDEMIA | Official careers pages and manual import | No authorized automated listing interface was verified for these employers. [Intelcia](https://careers.intelcia.com/fr-ma/offres-emploi) · [BCP](https://www.groupebcp.com/fr/carri%C3%A8res) · [IDEMIA](https://careers.idemia.com/?locale=fr_FR) |

The owner has enabled native LinkedIn alerts. Indeed alerts are optional to set up later. JobAgent’s read-only Inbox identifies job alerts and opens the manual import form through **Import a job from this alert**. Paste the original public listing URL and description yourself. The handoff carries no message content. Automatic extraction into Discovery remains gated because the provider permissions for automated reuse of alert content have not been established. Gmail authorization alone does not establish that permission. The existing scheduled REST gate is preserved for 1 February 2027. The documented supported routes for applicable external agent access are Google Workspace MCP and `gwscli`. [Google Workspace user data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy) · [Google usage and quota guidance](https://developers.google.com/workspace/guides/quota-usage-tiers)

## Live evidence

JobAgent’s protected search API and the worker ran against public boards with a disposable SQLite workspace, generic internship terms and no candidate data. The probes disabled publication-age filtering to distinguish a responding source from a source with recent jobs. All queries below completed.

| Provider and query | Rows examined | Stored | Result |
| --- | ---: | ---: | --- |
| Coface · stage / Morocco | 1 | 1 | DataLab PFE internship in Casablanca, published 19 October 2026. The provider returned it on 12 December. Its age still exceeds the default 30-day window. |
| Inetum · stage / Morocco | 4 | 2 | Two unrelated roles filtered out. The two ingested results were older listings. |
| SQLI, ALTEN, Devoteam · stage / Morocco | 0 each | 0 | API responses contained no matches for this query. |
| Nuitée · stage / Morocco | 47 | 0 | Contract filters excluded all 47 records from the public board. |
| Scaleway · internship / France | 36 | 0 | 33 contract mismatches and three unrelated internships. |

The Coface analysis extracted three responsibilities and preferred Python, Docker, Kubernetes and SQL. The role remained stale under the normal 30-day policy. The query budget and result limits bound coverage. A zero-result response does not establish the absence of internships across a board.


### Follow-up Morocco probe

On 13 December, a disposable workspace searched with the normal 30-day limit. Scalian returned five rows and stored two software internships. TRIGO returned five, stored one relevant internship and two postings for relevance review, and excluded two unrelated roles. Talan returned zero and Theodo’s Casablanca board returned six listings without an internship match in this run.

| Relevant opportunity | Published | Employer listing |
| --- | --- | --- |
| Scalian embedded software PFE · Casablanca | 8 December 2026 | [Public posting](https://jobs.smartrecruiters.com/Scalian/744000165959126) |
| Scalian AI and compliance automation PFE · Casablanca | 8 December 2026 | [Public posting](https://jobs.smartrecruiters.com/Scalian/744000165961229) |
| TRIGO AI Engineer PFE · Tangier | 27 November 2026 | [Public posting](https://jobs.smartrecruiters.com/trigo/744000164003059) |

All three were observed in their provider feeds and analyzed locally. The Scalian automation posting names Python, LLMs and Jira under required skills. The embedded posting’s candidate profile names C++ and Linux, and the technical environment calls Python a plus. TRIGO describes AI engineering responsibilities and a final-year engineering profile without naming mandatory technologies. The remaining priority employers stay available for manual import through the official career pages above.

## Pagination and availability follow-up

The public SmartRecruiters company Posting API uses `offset` with pages of up to 20 listings in JobAgent. A live Casablanca/Morocco board check of Scalian returned 20 and 13 distinct listing IDs at offsets 0 and 20 with no overlap. Lever uses its documented `skip` parameter and pages of 50. JobAgent saves each complete page and its next cursor before the source cooldown. After eight pages, or at a smaller provider cap, the run reports incomplete coverage when the requested match count has not been reached. Screeningpass and licensed HelloWork remain capped at ten results per response. Nuitée and Arbeitnow retain their existing board and first-page boundaries. [SmartRecruiters Posting API](https://developers.smartrecruiters.com/docs/posting-api) · [Lever postings API](https://github.com/lever/postings-api)

Digital Virgo and Wavestone are new opt-in automatic sources. Their Moroccan SmartRecruiters tenants were verified. An isolated `stage / Morocco` run returned two Digital Virgo rows that exceeded the 30-day age window and zero Wavestone rows. Scalian returned two relevant roles and TRIGO returned one relevant role plus two review candidates. No additional fresh role was observed in this bounded check. [Digital Virgo Morocco board evidence](https://jobs.smartrecruiters.com/digitalvirgo/744000079985495) · [Wavestone Morocco board evidence](https://jobs.smartrecruiters.com/wavestone1/744000148730001)

## Native alert classification

JobAgent distinguishes alert setup confirmations from actual listing alerts. A confirmation never opens the import handoff. Listing alerts retain the owner-driven handoff to an empty import form. The five locally stored LinkedIn setup confirmations and two legacy LinkedIn career-advice messages are eligible for a suggested classification correction. The owner can apply each from Inbox without another Gmail sync or deleting message content.

LinkedIn publishes an authorized partner Posting API for publishing jobs and native candidate alerts. No documented free candidate-search API or permission to harvest job alerts for this deployment was verified. Indeed’s publisher search interface requires an authorized partner integration and its local terms restrict automated use. The Google Workspace user data policy governs Gmail access separately from permission to reuse the underlying listing content. For applicable external agent access, the existing scheduled REST gate remains in place from 1 February 2027 pending a supported MCP or `gwscli` route. Automatic alert-to-listing extraction remains disabled. [LinkedIn Posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview) · [LinkedIn user agreement](https://www.linkedin.com/legal/user-agreement) · [LinkedIn job alerts](https://www.linkedin.com/help/linkedin/answer/a511279) · [Indeed publisher plugin](https://docs.indeed.com/indeed-plus/publisher-js-plugin) · [Indeed Morocco terms](https://ma.indeed.com/legal?hl=en) · [Google Workspace user data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy) · [Google usage tiers and agent access](https://developers.google.com/workspace/guides/quota-usage-tiers)
