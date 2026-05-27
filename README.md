# check_subscribed_journals

A small Python CLI that takes over your iCloud inbox **read-only**, scans
unread emails coming from academic journal alerts (ACS, Nature, Springer,
Wiley, ScienceDirect, Google Scholar, RSC, …), extracts each newly-published
paper from the email, and asks an **OpenAI-compatible LLM** whether the paper
matches your research interests (a list of tags + a short description). The
matched papers are printed as a Markdown digest.

> The tool **never marks your emails as read**. It uses a read-only IMAP
> session and `BODY.PEEK[]` fetches.

---

## Features

- iCloud IMAP integration (any IMAP server actually — iCloud is the default)
- Sender allowlist with per-publisher parsers + a generic LLM fallback
- LLM relevance classifier (strict JSON output, deterministic via `temperature=0`)
- Markdown digest grouped by journal / tag, with a "skipped" section
- Single config file (YAML) + secrets via `.env`
- Pluggable LLM endpoint: OpenAI, OpenRouter, Together, vLLM, Ollama, etc.

---

## Installation

Python 3.10+ is required.

```bash
git clone git@github.com:dingye18/check_subscribed_journals.git
cd check_subscribed_journals

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
pip install -e .
```

This installs the `check-journals` console command.

---

## One-time setup

### 1. Generate an iCloud app-specific password

iCloud Mail does **not** accept your normal Apple ID password over IMAP. You
need an app-specific password:

1. Sign in at <https://appleid.apple.com/>.
2. Go to **Sign-In and Security → App-Specific Passwords**.
3. Click **Generate Password**, label it e.g. `check-journals`.
4. Copy the 16-character value (format `xxxx-xxxx-xxxx-xxxx`).

### 2. Get an LLM API key

You need an OpenAI-compatible endpoint. Examples:

| Endpoint     | `base_url`                                | Notes                       |
|--------------|-------------------------------------------|-----------------------------|
| OpenAI       | `https://api.openai.com/v1`               | default                     |
| OpenRouter   | `https://openrouter.ai/api/v1`            | many models behind one key  |
| Together     | `https://api.together.xyz/v1`             |                             |
| Ollama       | `http://localhost:11434/v1`               | local, no real key needed   |
| vLLM         | `http://your-host:8000/v1`                | self-hosted                 |

### 3. Create your config files

```bash
cp config.example.yaml config.yaml
cp .env.example .env
```

Edit **`.env`** — secrets only:

```dotenv
ICLOUD_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
OPENAI_API_KEY=sk-...
# Optional overrides:
# OPENAI_BASE_URL=https://openrouter.ai/api/v1
# OPENAI_MODEL=gpt-4o-mini
```

Edit **`config.yaml`** — non-secret settings:

```yaml
imap:
  host: imap.mail.me.com         # iCloud IMAP host
  port: 993
  username: you@icloud.com       # your full iCloud address
  mailbox: INBOX
  since_days: 7                  # how far back to look

senders:
  allowlist:
    - { match: "@acs.org",                          parser: acs }
    - { match: "alerts@nature.com",                 parser: nature }
    - { match: "@springernature.com",               parser: springer }
    - { match: "@wiley.com",                        parser: wiley }
    - { match: "@sciencedirect.com",                parser: sciencedirect }
    - { match: "scholaralerts-noreply@google.com",  parser: google_scholar }
    - { match: "@rsc.org" }      # no parser key -> generic_llm fallback
  fallback_parser: generic_llm

interests:
  tags:
    - "single-atom catalysts"
    - "electrocatalytic CO2 reduction"
    - "operando X-ray absorption spectroscopy"
  description: >
    Heterogeneous electrocatalysis, atomically-dispersed metal sites,
    operando spectroscopy, and ML-driven materials screening.

llm:
  base_url: https://api.openai.com/v1
  model: gpt-4o-mini
  temperature: 0.0
  request_timeout_s: 60
  max_retries: 3
  score_threshold: 0.6           # min score to count as a match

output:
  group_by: journal              # journal | tag | none
  include_unmatched_summary: true
```

> **Tip — adding a new sender.** Add a new entry under `senders.allowlist`.
> If the publisher's layout is unfamiliar, omit the `parser` key and the
> `generic_llm` fallback will use the LLM to extract papers from the body.

---

## Usage

```bash
# 1) Smoke test: read 1 matching email, skip LLM judging.
check-journals -c config.yaml --dry-run --limit 1 -v

# 2) Full run, last 3 days, also write to a file.
check-journals -c config.yaml --since 3 -o digest.md

# 3) Run as a module (no console script).
python -m check_journals -c config.yaml
```

### CLI options

| Flag              | Description                                                       |
|-------------------|-------------------------------------------------------------------|
| `-c, --config`    | **Required.** Path to your YAML config file.                      |
| `--env`           | Path to `.env` (default `./.env`).                                |
| `--since N`       | Override `imap.since_days`.                                       |
| `--limit N`       | Process at most N matching emails (useful for testing).           |
| `-o, --output`    | Also write the Markdown digest to this file.                      |
| `--dry-run`       | Skip LLM relevance judging — emit every extracted paper.          |
| `-v, --verbose`   | Verbose logging on stderr.                                        |

The digest itself is printed to **stdout**; logs go to **stderr**, so you can
redirect freely:

```bash
check-journals -c config.yaml > digest.md 2> run.log
```

---

## Example output

```markdown
# Journal Digest — 2026-05-26

_Scanned **5** matching email(s); extracted **38** paper(s); **3** matched your interests._

## ACS Catalysis
- **Atomically Dispersed Cu Sites for Selective CO2-to-Ethanol** — A. Author, B. Author
    - DOI: `10.1021/acscatal.6b00000` | [link](https://pubs.acs.org/doi/10.1021/acscatal.6b00000)
    - Why: Single-atom Cu electrocatalyst for CO2 reduction; matches both core tags. (score 0.92, tags: single-atom catalysts, electrocatalytic CO2 reduction)

## Nature Catalysis
- **Operando XAS reveals dynamic sites in Fe-N-C electrocatalysts** — C. Author, D. Author
    - DOI: `10.1038/s41929-026-00000-0` | [link](https://www.nature.com/articles/s41929-026-00000-0)
    - Why: Operando XAS on SAC-like Fe sites — direct hit on three tags. (score 0.88, tags: single-atom catalysts, operando X-ray absorption spectroscopy)

---

<details>
<summary>Skipped (35 unmatched paper(s))</summary>
- Some unrelated paper — Author X (score 0.12) — Topic outside the listed interests.
…
</details>
```

---

## How it works

```
iCloud IMAP (read-only)
   │
   │  UNSEEN SINCE <N days>      (BODY.PEEK[] — never sets \Seen)
   ▼
Sender allowlist match  ──►  Per-publisher parser (BeautifulSoup/lxml)
                                       │ on empty / error
                                       ▼
                             Generic LLM extractor
                                       │
                                       ▼
                          Paper { title, authors, journal,
                                  doi, url, snippet, … }
                                       │
                                       ▼
                          LLM relevance classifier
                              ► Verdict { match, score,
                                          reason, matched_tags }
                                       │
                                       ▼
                              Markdown digest renderer
```

Key files:

- `check_journals/imap_client.py` – read-only iCloud IMAP, `BODY.PEEK[]`
- `check_journals/parsers/` – per-sender parsers + `generic_llm.py` fallback
- `check_journals/paper_extractor.py` – parser routing + dedup
- `check_journals/relevance_filter.py` – LLM judge with strict-JSON prompt
- `check_journals/digest.py` – Markdown rendering
- `check_journals/cli.py` – CLI orchestration

---

## Troubleshooting

- **`IMAP login failed`** — Make sure `ICLOUD_APP_PASSWORD` is an
  *app-specific* password (not your Apple ID password) and that two-factor
  authentication is enabled on your Apple ID.
- **`OPENAI_API_KEY env var is required`** — The key must be set in `.env`
  or your shell environment; it is intentionally not read from YAML.
- **Empty digest but you have unread alerts** — Increase `--since`, double
  check sender substrings in `senders.allowlist`, or run with `-v` to see
  which emails were scanned.
- **Generic-parser hallucination** — The fallback parser uses the LLM with
  `temperature=0` and a strict JSON schema, but extraction quality depends
  on the model. Prefer adding a real per-sender parser when possible.

---

## Privacy and safety

- All processing is local **except** the LLM calls, which send the paper
  metadata (title, authors, journal, snippet) to whichever endpoint you
  configure. No raw email body is sent for relevance scoring; only the
  generic-extractor fallback sends the email plain text.
- Secrets are read from `.env` / environment variables only and never logged.
- The IMAP session is read-only; the inbox is not modified.

---

## License

See [LICENSE](LICENSE).
