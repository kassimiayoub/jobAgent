# JobAgent

**A local-first internship discovery and career assistant.**

JobAgent helps students and early-career developers find internships, understand how their experience matches a job description, prepare application materials, and stay organized throughout recruitment. Use one dashboard to review opportunities and prepare materials, then submit applications yourself.

## Features

| Feature | Description |
| --- | --- |
| Internship discovery | Search supported public employer job feeds and the Jooble API using configurable keywords and locations. |
| Opportunity analysis | Compare qualifications and responsibilities with your verified skills, education, projects and experience. |
| Candidate profile | Maintain a structured, reviewable profile with French and English wording. |
| CV Studio | Prepare and export tailored CVs, motivation letters and application email drafts. |
| Application tracker | Organize applications, statuses and follow-ups. |
| Gmail integration | Review recruitment-related messages and possible interview information. |
| Google Calendar | View interviews and prepare calendar events for confirmation. |
| Telegram | Receive private opportunity notifications, reminders and workflow updates. |
| Scheduled workflows | Run discovery, analysis and synchronization in the background while the local service is running. |

JobAgent keeps the applicant in control. You submit applications and send recruitment emails yourself.

## Technology stack

- **Frontend** — React, TypeScript, Vite
- **Backend** — Python 3.12, FastAPI
- **Database** — SQLite with Alembic migrations
- **Optional local AI** — Ollama with Qwen3 0.6B for low-memory machines
- **Integrations** — Documented public recruitment APIs, Jooble, Gmail API, Google Calendar API and Telegram Bot API
- **Deployment** — Fedora/Linux user service with systemd

Matching uses structured candidate evidence and deterministic rules. Ollama can assist with supported review workflows.

## Getting started

### 1. Prerequisites

The production service was developed for Fedora Linux. Other operating systems may require changes to the setup and service scripts.

Install Git, Node.js 24 with npm, uv and a modern web browser. Install Ollama if you want to try local AI.

```bash
git --version
node --version
npm --version
uv --version
uv python install 3.12
```

### 2. Clone the repository

```bash
git clone https://github.com/kassimiayoub/jobAgent.git
cd jobAgent
```

If your GitHub SSH access is configured, you can clone with `git@github.com:kassimiayoub/jobAgent.git`.

### 3. Set up and start JobAgent

From the repository root:

```bash
./scripts/jobagent setup
./scripts/jobagent start
./scripts/jobagent status
```

Setup installs locked dependencies, builds the frontend, prepares the local workspace and installs the user service. The production dashboard and API share the same local address. [Open the dashboard at 127.0.0.1:8000](http://127.0.0.1:8000/)

### 4. Configure Ollama (optional)

With Ollama installed and running:

```bash
ollama pull qwen3:0.6b
ollama list
```

Open **AI Agent** to check that local inference is connected. Review model suggestions before using them. Candidate qualifications require your approval.

## First-time configuration

### 1. Create your candidate profile

Open **My profile**. To unlock it, read the access key locally from `data/profile.key` or from the configured workspace directory. Add your own:

- Contact information and professional summary
- Education and professional experiences
- Programming languages, frameworks and technical skills
- Projects, technologies and your individual contributions
- Languages, preferences and internship availability

Review imported facts before approving them. For team projects, identify your personal work and the functionality built by the team. Mark coursework and AI-assisted development accurately. Use **Localization** to review and approve the French and English wording used in application documents. [Profile imports, Markdown and source CVs](USER_GUIDE.md#professional-profile) · [Localization review](USER_GUIDE.md#review-proposed-french-and-english-wording)

### 2. Set up internship discovery

Open **Internship discovery → Configure search**. Adapt this example for a software development internship in Morocco.

| Setting | Example |
| --- | --- |
| Keywords, one per line | `Stage PFE informatique`, `Stage développeur backend`, `Software Engineer Intern` |
| Locations | Morocco |
| Contract | Internship |
| Maximum publication age | 30 days |
| Duration | 0 for any duration |
| Required skill | Leave empty for broader discovery |
| Match limit per query and source | 20 |

Choose supported sources, then select **Search now** or save the configuration for scheduled searches. A second saved search with `Stage` and `Internship` can help cover employer feeds. Supported feeds include selected SmartRecruiters, Greenhouse and Lever employer boards. [Current source coverage](USER_GUIDE.md#internship-discovery)

#### Jooble (optional)

Request your own authorized API key. With JobAgent stopped, use `./scripts/jobagent jooble-install` to enter the key at the hidden prompt. Then start JobAgent and use **Jooble Morocco — official REST API → Test Jooble connection**.

Keep Jooble in a separate saved search to manage request consumption. The dashboard shows usage, limits and cooldowns. Searches can resume from their saved positions. [Jooble](https://ma.jooble.org/api/about) · [Jooble setup and request limits](USER_GUIDE.md#jooble-morocco)

#### LinkedIn, Indeed and other sources

Configure native job alerts on LinkedIn or Indeed, review the original listing, then use **Import a job URL** or the available manual import form. Respect provider access restrictions and request limits. [Supported access methods](USER_GUIDE.md#other-boards-and-manual-import)

### 3. Analyze an internship

Open an opportunity in **Internship discovery** and select **Analyze job**. The analysis shows responsibilities, required and preferred qualifications, matching skills, transferable experience, relevant projects, evidence gaps and eligibility. It can also suggest CV content, letter talking points and interview preparation.

Treat the score as a comparison with verified evidence. **Insufficient evidence** means more information is needed. **Needs refresh** means the previous analysis should be updated. [How opportunity matching works](USER_GUIDE.md#phase-4-matching)

### 4. Review and apply

1. Check the original listing and confirm it is still open.
2. Review the recommended evidence and adjust your CV or prepare a draft in **CV Studio**.
3. Review the claims, document language and contact details.
4. Export the documents or prepare your own.
5. Apply manually on the employer’s authorized application page.
6. Track your progress in **Applications**.

See the [CV Studio](USER_GUIDE.md#phase-5-cv-studio) and [application tracking](USER_GUIDE.md#phase-6-application-tracking) sections of the user guide.

## Optional integrations

These integrations use your own accounts and credentials. Internship discovery and matching work independently of Gmail, Calendar and Telegram.

### Gmail

1. In Google Cloud, enable the Gmail API, configure OAuth consent and add your account as a test user if needed.
2. Create a **Desktop app** OAuth client and download its JSON.
3. From the repository root, install the credentials into the private workspace. Replace the example filename and use your configured workspace directory if it differs from `data`.

   ```bash
   install -d -m 700 data/gmail
   install -m 600 "$HOME/Downloads/YOUR-GMAIL-CLIENT.json" data/gmail/client.json
   ```

4. Unlock **My profile**, open **Settings & integrations → Gmail**, select **Connect read access** and complete authorization.
5. Open **Inbox** and synchronize.

Review message classifications and consult original messages when confirming interview times or requirements. [Gmail setup and recruiter communication](USER_GUIDE.md#gmail-setup-and-recruiter-communication)

### Google Calendar

In Google Cloud, enable the Google Calendar API and create a **Desktop app** OAuth client. Add your account as a test user if needed. Install the downloaded JSON into the private workspace.

```bash
install -d -m 700 data/calendar
install -m 600 "$HOME/Downloads/YOUR-CALENDAR-CLIENT.json" data/calendar/client.json
```

Open **Settings & integrations → Google Calendar**, connect your account and select an owned calendar. Set your timezone and review interview plans under **Interviews**. Confirm events explicitly before publishing. Events created outside JobAgent appear as read-only agenda entries. [Calendar setup and confirmation workflow](USER_GUIDE.md#google-calendar-setup)

### Telegram

1. Create a private-use bot and save its token in a private local file outside the repository. [BotFather](https://t.me/BotFather)
2. Install the token into your private workspace.

   ```bash
   install -d -m 700 data/telegram
   install -m 600 /path/to/private-token-file data/telegram/token
   ```

3. Open the bot’s private chat and send `/start`. Obtain your numeric private chat ID using the Telegram Bot API’s `getUpdates` method before enabling polling. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)
4. In **Settings & integrations → Telegram bot**, save the ID and select **Send test notification**.
5. Choose notification categories, enable polling and save.

| Command | Purpose |
| --- | --- |
| `/status` | View service status and workload |
| `/jobs` | Review recent internship opportunities |
| `/applications` | Review application progress |
| `/interviews` | Access the interview agenda |
| `/help` | List available bot commands |

The bot accepts commands from the configured private chat. Dashboard links use the local address and require access to the computer running JobAgent. [Telegram setup and delivery behavior](USER_GUIDE.md#telegram-bot-setup)

## Schedule automatic discovery

Open **AI Agent** and review **Automation settings**. These settings are a starting point.

| Setting | Value |
| --- | --- |
| Execution mode | Assisted |
| Minimum match score | 50–60 |
| Maximum publication age | 30 days |
| Opportunities per analysis run | 10 |
| Discovery interval | 360 minutes |
| Opportunity analysis | 60 minutes |
| Gmail synchronization | 30 minutes, if connected |
| Calendar synchronization | 60 minutes, if connected |
| Interview reminders | 30 minutes |
| Telegram notifications | 15 minutes, if connected |

Choose saved searches, set your timezone, save, then select **Start agent**. **Idle** is normal between scheduled tasks. For **Partial** or **Paused** discovery, expand **Search history** to check quota, cooldown or pagination. The computer must be awake and the backend running for scheduled work. [Scheduling and manual tracking](USER_GUIDE.md#autonomous-discovery-and-manual-tracking)

## Service management

Run commands from the repository root.

| Command | Action |
| --- | --- |
| `./scripts/jobagent setup` | Install dependencies and configure the service |
| `./scripts/jobagent start` | Start JobAgent |
| `./scripts/jobagent stop` | Stop JobAgent |
| `./scripts/jobagent restart` | Restart JobAgent |
| `./scripts/jobagent status` | Inspect service status |
| `./scripts/jobagent logs` | Inspect service logs |
| `./scripts/jobagent resources` | Inspect resource consumption |
| `./scripts/jobagent enable` | Enable startup for the user’s systemd session |
| `./scripts/jobagent disable` | Disable automatic startup |

### Updating and backups

Stop the service and create a private backup before updating.

```bash
./scripts/jobagent stop
./scripts/jobagent backup create
git pull --ff-only
./scripts/jobagent update
./scripts/jobagent start
./scripts/jobagent status
```

Use `./scripts/jobagent backup list` to list snapshots and `./scripts/jobagent backup validate BACKUP_NAME` to verify a snapshot. A restore replaces workspace data. [Backup and restore instructions](USER_GUIDE.md#private-backups-and-restore)

### Development

```bash
./scripts/jobagent stop
./scripts/dev
```

Open the address printed by the development server, normally [localhost:5173](http://localhost:5173/). Run `./scripts/check` from the repository root. [Development setup](USER_GUIDE.md#development-startup) · [Architecture](ARCHITECTURE.md)

## Privacy and security

- Keep the dashboard on loopback and keep the workspace under your control.
- Keep API keys, OAuth client files, authorization tokens and bot tokens private.
- Keep candidate profiles, private CVs, databases, recruiter messages, application packages and backups out of Git.
- Discovery, Google and Telegram integrations communicate with their external providers. Check terms and respect request limits.
- Review AI-assisted suggestions before using them.

See the [security audit](SECURITY_AUDIT.md) for setup and review details.

## Limitations

- Job feeds cover selected employers and platforms. Listings may omit publication dates, complete descriptions or current availability.
- Cross-source duplicates can require manual review.
- Matching depends on verified profile details and the original job description.
- Small local models still require human review. The profile records qualifications you verify.
- Google, Telegram and Jooble require separate accounts or credentials and may enforce limits.
- Fedora is the primary tested deployment environment. Background workflows require a running local service.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Dashboard cannot connect | Run `./scripts/jobagent status` and inspect service logs. |
| Port 5173 is already in use | Stop the other development server or use the production dashboard on port 8000. |
| Discovery is partial or paused | Expand **Search history** and check cooldown, pagination and quota information. |
| No new opportunities | Check provider coverage, dates, keywords, filters and previously stored listings. |
| Matching evidence is missing | Review your profile and the original description, then rerun analysis. |
| Gmail or Calendar cannot connect | Check API enablement, Desktop OAuth credentials, consent and test-user settings. |
| Telegram notifications are missing | Check the chat ID, token, polling and enabled notification categories. |
| Local inference is disconnected | Check that Ollama is running and the configured model is available. |

## Contributing

Issues and improvements are welcome. Include the operating system, reproduction steps and sanitized error messages. Keep real credentials, profile data and recruitment communications private. The [user guide](USER_GUIDE.md), [roadmap](ROADMAP.md) and [recruitment evaluation](RECRUITMENT_EVALUATION.md) cover the implementation and verification in more detail.

## License

See the repository’s license file if one is provided. Public visibility alone does not grant permission to redistribute or modify the software.
