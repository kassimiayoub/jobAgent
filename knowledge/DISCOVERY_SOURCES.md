# Discovery source coverage

Reviewed 12 December 2026. Automatic adapters use documented public listing interfaces or access explicitly permitted by the provider. Native alerts are a separate channel. Manual import stores a pasted link and description locally without fetching the site.

| Source | Available route | Evidence and limits |
| --- | --- | --- |
| LinkedIn | Native job alerts and manual import | The documented API posts jobs for authorized partners. LinkedIn prohibits automated scraping. No free sanctioned direct candidate search or RSS endpoint was established. [Alerts](https://www.linkedin.com/help/linkedin/answer/a511279) · [Posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview) · [Automated access restrictions](https://www.linkedin.com/help/linkedin/answer/a1341387) |
| Indeed | Native job alerts and manual import | The search publisher plugin is a partner integration. Automated direct search is disabled. [Alerts](https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts) · [Publisher plugin](https://docs.indeed.com/indeed-plus/publisher-js-plugin) · [Morocco terms](https://ma.indeed.com/legal?hl=en) |
| ReKrute, Emploi.ma, Stagiaires.ma, ANAPEC | Manual import | No documented permission for a free automated candidate listing API was established. [ReKrute terms](https://www.rekrute.com/fr/conditions-utilisation.html) · [Emploi.ma terms](https://www.emploi.ma/conditions-generales-utilisation) · [Stagiaires.ma](https://www.stagiaires.ma/) · [ANAPEC government listing](https://www.emploi-public.ma/fr/administration/anpec?status=all) |
| Inetum, ALTEN, Devoteam, SQLI, Coface | Automatic SmartRecruiters | Employer Posting API queries use fixed verified tenants. SQLI and Coface were added in this checkpoint. [Posting API](https://developers.smartrecruiters.com/docs/posting-api) · [SQLI board evidence](https://jobs.smartrecruiters.com/SQLI1/744000158292600-senior-it-talent-acquisition-) · [Coface listing](https://jobs.smartrecruiters.com/Coface/744000156352470) |
| Nuitée | Automatic Greenhouse | Public Job Board API. The worker reads one board response per run. [API documentation](https://developers.greenhouse.io/job-board.html) |
| Scaleway | Automatic Lever | Public postings API. The worker reads one board response per run. [API documentation](https://github.com/lever/postings-api) |
| Screeningpass, Arbeitnow | Existing automatic adapters | Bounded France and Europe results respectively. These adapters were outside the live probe below. [Screeningpass API](https://www.screeningpass.ai/en-us/guides/job-search-api-mcp/) · [Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api) |
| HelloWork | Permission-gated | The existing adapter requires licensed access. |
| Capgemini Engineering, Sofrecom Maroc, CGI, Orange Business | Official careers pages and manual import | No authorized automated listing interface was verified for these employers. [Capgemini Morocco](https://www.capgemini.com/ma-en/careers/join-us) · [Sofrecom](https://www.sofrecom.com/jobboard/travailler-chez-sofrecom/candidat.html) · [CGI Morocco](https://www.cgi.com/maroc/fr/carrieres) · [Orange Business Morocco](https://orange.jobs/fr/fr/orange-business/maroc) |
| Intelcia, BCP, IDEMIA | Official careers pages and manual import | No authorized automated listing interface was verified for these employers. [Intelcia](https://careers.intelcia.com/fr-ma/offres-emploi) · [BCP](https://www.groupebcp.com/fr/carri%C3%A8res) · [IDEMIA](https://careers.idemia.com/?locale=fr_FR) |

Enable native LinkedIn and Indeed alerts in the respective account. JobAgent’s read-only Inbox already identifies job alerts. Open the message or listing yourself, then use **Import a job URL**. Automatic extraction into Discovery remains gated because the provider permissions for automated reuse of alert content have not been established. Gmail authorization alone does not establish that permission. The existing scheduled REST gate is preserved for 1 February 2027. The documented supported routes for applicable external agent access are Google Workspace MCP and `gwscli`. [Google Workspace user data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy) · [Google usage and quota guidance](https://developers.google.com/workspace/guides/quota-usage-tiers)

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
