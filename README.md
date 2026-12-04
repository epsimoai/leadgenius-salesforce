# leadgenius-salesforce
> AI Agent Skill — Export leads from LeadGenius and import them into Salesforce with custom AI fields

This repository holds the `leadgenius-salesforce` agent skill (in [`skills/leadgenius-salesforce/`](skills/leadgenius-salesforce/SKILL.md)). It is maintained by Epsimo AI. Formerly named `salesforce-leadgenius`.

## Install the agent skill

```bash
npx skills add epsimoai/leadgenius-salesforce
```

The `skills` CLI needs Node.js 22.20 or later. The skill's import script needs Python 3 with the `requests` and `python-dotenv` packages:

```bash
pip3 install requests python-dotenv
```

### Claude Code

Install it as a plugin from the [Epsimo AI marketplace](https://github.com/epsimoai/marketplace). In a Claude Code session:

```
/plugin marketplace add epsimoai/marketplace
/plugin install leadgenius-salesforce@epsimoai
```

From a terminal, the same steps are `claude plugin marketplace add epsimoai/marketplace` and `claude plugin install leadgenius-salesforce@epsimoai`. The plugin's skill runs as `/leadgenius-salesforce:leadgenius-salesforce`.

Or install it as a personal skill in `~/.claude/skills/leadgenius-salesforce/` (drop `-g` for the project folder `.claude/skills/leadgenius-salesforce/`):

```bash
npx skills add epsimoai/leadgenius-salesforce -a claude-code -g
```

### Claude.ai and Claude Desktop

Build a ZIP that contains the skill folder, not loose files:

```bash
git clone https://github.com/epsimoai/leadgenius-salesforce
cd leadgenius-salesforce/skills && zip -r leadgenius-salesforce.zip leadgenius-salesforce
```

In Claude, open Customize > Skills and upload `leadgenius-salesforce.zip`. Skills need "Code execution and file creation" turned on in Settings > Capabilities. For the skill to call the Salesforce API, also allow network egress (on Team and Enterprise plans, an owner controls the allowed domains).

### Kiro

```bash
npx skills add epsimoai/leadgenius-salesforce -a kiro-cli
```

This installs into `.kiro/skills/leadgenius-salesforce/` (with `-g`, `~/.kiro/skills/leadgenius-salesforce/`). In the Kiro IDE you can instead open the Agent Steering & Skills panel, choose + > Import a skill > Import skill from a repository URL, and paste `https://github.com/epsimoai/leadgenius-salesforce/tree/main/skills/leadgenius-salesforce`.

### Cursor

```bash
npx skills add epsimoai/leadgenius-salesforce -a cursor
```

This installs into `.agents/skills/leadgenius-salesforce/` (with `-g`, `~/.cursor/skills/leadgenius-salesforce/`). Invoke it with `/` in Agent chat.

### OpenAI Codex

```bash
npx skills add epsimoai/leadgenius-salesforce -a codex
```

This installs into `.agents/skills/leadgenius-salesforce/` (with `-g`, `~/.agents/skills/leadgenius-salesforce/`). In Codex you can also ask `$skill-installer` to install `https://github.com/epsimoai/leadgenius-salesforce/tree/main/skills/leadgenius-salesforce`. Invoke it with `$leadgenius-salesforce` or `/skills`.

### Any agent that supports Agent Skills

Run `npx skills add epsimoai/leadgenius-salesforce` and pick your agent, or copy the `skills/leadgenius-salesforce/` folder into the agent's skills folder. See the [skills CLI agent list](https://github.com/vercel-labs/skills/blob/main/docs/agents.md) for supported agents and their paths.

### Credentials

The skill imports a CSV that you export from the [LeadGenius app](https://app.leadgenius.app), so it reads no LeadGenius environment variable. Create a LeadGenius account at https://app.leadgenius.app; if you need a LeadGenius API key for other tools, open Settings → API in the LeadGenius app, then create or copy your API key.

The import script reads these Salesforce variables from a `.env` file:

| Variable | Status | Where to get it |
| --- | --- | --- |
| `SALESFORCE_CONSUMER_KEY` | Required | Salesforce Setup → App Manager → your Connected App → Manage Consumer Details |
| `SALESFORCE_CONSUMER_SECRET` | Required | Same page as the Consumer Key |
| `SALESFORCE_USERNAME` | Required | Your admin-level Salesforce user |
| `SALESFORCE_PASSWORD` | Required | Your Salesforce password |
| `SALESFORCE_SECURITY_TOKEN` | Required | Salesforce avatar → Settings → My Personal Information → Reset My Security Token (sent by email) |
| `SALESFORCE_INSTANCE_URL` | Optional | Listed in `.env.example`; the script does not read it |

You need an active Salesforce org: Developer, sandbox or production. Keep keys out of chats, prompts and commits.

### Sample prompt

> Import leads.csv from my LeadGenius export into Salesforce under the campaign "Q1 Campaign", creating the LG_ custom fields if they are missing.

[LeadGenius homepage](https://app.leadgenius.app)

## What This Skill Does
This skill provides a complete, battle-tested workflow for importing [LeadGenius](https://app.leadgenius.app) leads into a Salesforce org, including:
- 🔐 **Connected App setup** — Step-by-step Salesforce OAuth2 configuration
- 📐 **17 custom fields** — AI Score, Qualification, Justification, Next Action, Cold Email, LinkedIn Connect, Seniority, Departments, and more — all prefixed with `LG_`
- 🔓 **Field-Level Security (FLS)** — Automated SOAP deploy to make custom fields accessible via the API
- 📥 **CSV import** — Full field mapping from LeadGenius's 120-column CSV to Salesforce standard + custom fields
- 🤖 **One-click script** — `lg_to_sf.py` handles everything: auth, field creation, FLS, import, verification
- 📋 **List View** — Manual setup guide to surface AI insights in Salesforce
## Quick Start
```bash
# 1. Install dependencies
pip3 install requests python-dotenv
# 2. Configure .env with Salesforce credentials
cp skills/leadgenius-salesforce/.env.example .env   # Edit with your Connected App & user credentials
# 3. Import leads
python3 skills/leadgenius-salesforce/scripts/lg_to_sf.py --csv leads.csv --campaign "My Campaign"
```
## Field Mapping Summary
| LeadGenius Column | Salesforce Field | Type |
|---|---|---|
| First Name, Last Name, Email… | Standard Lead fields | — |
| Ai Score Value | `LG_AI_Score__c` | Number |
| Ai Qualification | `LG_Qualification__c` | Text |
| Ai Score Justification | `LG_Justification__c` | LongTextArea |
| Ai Next Action | `LG_Next_Action__c` | LongTextArea |
| Ai Cold Email | `LG_Cold_Email__c` | LongTextArea |
| Linkedin Url | `LG_LinkedIn_URL__c` | URL |
| Seniority | `LG_Seniority__c` | Text |
| Lead Id | `LG_Lead_ID__c` | Text (External ID) |
| + 8 more | See SKILL.md | — |
## Key Lessons Learned
1. **Always deploy FLS after creating fields** — fields exist but are invisible without it
2. **Omit the State field** for French data — region names fail Salesforce validation
3. **Password + Security Token** must be concatenated with no separator
4. **List Views cannot be created via API** in some org types — manual setup required
## Documentation
See **[SKILL.md](skills/leadgenius-salesforce/SKILL.md)** for the complete guide with code snippets, troubleshooting, and the automated import script.
## License
MIT. See [LICENSE](LICENSE).
