# Global Digest

A personal news page that Claude researches and writes every 5 days, with
5–7 stories (about 10 minutes of reading), plus a Refresh button for when
you want a new one right away.

```
GitHub Actions (wakes up every morning)
   │
   ├─ main.py checks: is the last digest 5+ days old? (or did you press Refresh?)
   │     no  → stop, nothing is spent
   │     yes ↓
   ├─ src/generate.py → Claude API with web search + web fetch
   │                    → Claude researches and returns the stories as JSON
   ├─ src/render.py   → fills templates/page.html.j2 with the stories
   └─ publishes docs/ to GitHub Pages → https://YOUR-USERNAME.github.io/news-digest/
```

## What's in each file

| File | What it does | Edit it when you want to… |
|---|---|---|
| `src/settings.py` | Model, schedule (5 days), cost caps | change cost, cadence or model |
| `src/prompt.py` | The digest instructions (your skill, adapted) | change stories, tone, sections |
| `src/generate.py` | Calls the Claude API, reads back the JSON | learn how the API call works |
| `src/render.py` + `templates/page.html.j2` | Builds the web page | restyle the page |
| `main.py` | Runs everything; decides whether a refresh is due | — |
| `.github/workflows/digest.yml` | The schedule and the Refresh button | change the time of day |
| `sample/sample_digest.json` | Placeholder data to preview the page for free | — |

**Suggested reading order:** `settings.py` → `prompt.py` → `main.py` →
`generate.py` → `render.py` → the template → the workflow.

---

## Setup

### 1. Get an Anthropic API key (about 15 minutes)

1. Go to **console.anthropic.com** and sign up. This is separate from your Claude subscription.
2. **Billing:** add a small amount of credit ($10 is plenty to start).
3. **Limits:** set a **monthly spend limit** (e.g. $15) so costs can never surprise you.
4. Check that **web search** is allowed for your organization in the Console settings. The API returns an error if it's switched off.
5. **API Keys → Create key.** Copy it somewhere safe. You only see it once.

Treat the key like a password. Never paste it into code or commit it to GitHub.

### 2. Try it on your laptop (Windows, PowerShell, uv)

```powershell
cd news-digest
uv venv                                  # once: creates .venv
uv pip install -r requirements.txt       # rerun whenever requirements.txt changes
notepad .env                             # add one line: ANTHROPIC_API_KEY=sk-ant-...

uv run python main.py --sample           # free: builds the page from placeholder data
start docs\index.html

uv run python main.py --force            # a real digest: takes 3–6 minutes
```

The real run prints the tokens and searches used for each API call. Check
the cost in the Console afterwards to see what one digest costs.

### 3. Put it on GitHub

1. On github.com, create a new **public** repository named `news-digest`, with no README.
   (Free GitHub Pages needs a public repo. The code and the digest are visible, but your API key never is.)
2. Push the code (first check that `git status` does not list `.env`):
   ```powershell
   git init
   git add .
   git commit -m "First version"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/news-digest.git
   git push -u origin main
   ```
3. **Store the key as a secret:** repo **Settings → Secrets and variables → Actions → New repository secret**.
   Name: `ANTHROPIC_API_KEY`. Value: your key.
4. **Turn on Pages:** **Settings → Pages → Source: GitHub Actions**.

### 4. First run

**Actions** tab → **Update digest** → **Run workflow**. After about 5 minutes, your page is live at
`https://YOUR-USERNAME.github.io/news-digest/`. Bookmark it.

---

## Using it

- **Automatic:** every morning at 6am ET (7am in summer), it checks the date and only makes a new digest when the last one is 5+ days old. Each digest covers those 5 days. GitHub can start scheduled runs up to about an hour late.
- **Refresh now:** the button on the page opens GitHub's **Run workflow** screen. Press the green button and reload the page after about 5 minutes. Only you can trigger it, because it needs your GitHub login. The GitHub mobile app works too: repo → Actions → Update digest → Run workflow. A refresh restarts the 5-day clock.
- **If a run fails,** the previous page stays up and GitHub emails you. Click the failed run in the Actions tab to read the error.

## Cost

Each run uses at most 12 searches (about $0.01 each), 10 article reads
(up to 8,000 tokens each), and the tokens Claude reads and writes. The first
real run cost $1.02, mostly input tokens from the fetched articles. At one
digest every 5 days that's about $6 a month; each manual refresh adds about
$1. Days with no update cost nothing. To spend less, lower `MAX_WEB_FETCHES`
or `MAX_FETCH_TOKENS` in `src/settings.py`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Could not resolve authentication method` (laptop) | The key wasn't found: check `.env` exists (not `.env.txt`) and the line starts with `ANTHROPIC_API_KEY=` |
| `authentication_error` | The secret's name must be exactly `ANTHROPIC_API_KEY`, or the key was revoked |
| Web search error | Turn on web search in the Anthropic Console settings |
| `No <digest_json> block` | Claude didn't follow the format; press Refresh again. If it keeps happening, raise `MAX_OUTPUT_TOKENS` |
| `Expected about 5-7 stories` | Same as above: a bad run is rejected rather than published |
| Page 404s | Settings → Pages → Source must be **GitHub Actions**, and one run must have succeeded |
| Scheduled runs stopped | GitHub pauses schedules on inactive repos after 60 days; a press of Run workflow restarts them |
