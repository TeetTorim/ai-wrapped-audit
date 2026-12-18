# AI Wrapped & Usage Audit

[Eestikeelne kiirjuhend](README.et.md) · [Audit guide](AUDIT.md) · [Agent skill](SKILL.md)

Turn a year of AI work into a story you can flip through, and an audit you can actually check.

**Local first.** No account, API key, server, paid model or external front-end dependency is required. The sample is synthetic. The viewer does not send files over the network. The optional CLI reads only the inputs you name. This is an independent project, not an official product of Spotify, OpenAI, GitHub or Lovable.

## Start here (no terminal)

1. Download this repository via **Code → Download ZIP**, then extract it.
2. Open **`index.html`** in a browser. Try the fictional demo first.
3. Copy **`examples/wrapped.example.json`** outside the repo, replace sample figures with your own and load the file in the viewer. Delete sources you cannot verify or give them an explicit coverage note. Never use zero to mean unknown.
4. Use Next/Previous or arrow keys. Use the browser's **Print → Save as PDF** for a portable copy. Review the report before sharing. Not every private report should become a public PDF.

## Build the evidence

| Source | What you can add | What it cannot prove |
| --- | --- | --- |
| ChatGPT / Work | Conversation creation dates from an authorized export, where your plan allows it | Token usage, model ranking, time spent or unseen chats |
| Codex | Local usage records you can access; exact coverage and token-counter method are essential | Whole-account or invoiced tokens; historical gaps |
| GitHub | PRs opened or merged under a specific account, creation dates, repos | Deployment, hours worked or manual coding contribution |
| Lovable | Your own dashboard, export or annual snapshot, with period and exact metric labels | Account-wide usage if only a subset is visible; time saved |
| Sites, plugins, skills | Owned site inventory, tool-call counts when available, explicit skill references | Published ≠ public; installed ≠ used; mentioned ≠ invoked |

For GitHub, use an authenticated search such as `is:pr author:YOUR_LOGIN created:2026-01-01..2026-12-31`. Record what was visible, deduplicate PRs by ID if you split the search, and keep opened PRs separate from mergers and deployments. For Lovable, use your own dashboard and copy only aggregates. Sites, plugins and skill data can likewise be added as manual source blocks. Missing data should stay missing.

### Optional command line (Python 3.10+)

Run these only on exports or folders that you are allowed to read. Replace every sample path and save your output **outside the checkout**. The report viewer is currently in Estonian; the input labels and report text can be in any language.

```sh
python3 collect.py chatgpt --year 2026 --through 2026-12-18 /path/to/chatgpt-export.zip > /path/to/chatgpt-summary.json
python3 collect.py codex --year 2026 --through 2026-12-18 /path/to/sessions /path/to/archived_sessions > /path/to/codex-summary.json
python3 combine.py --year 2026 --title "My AI year" /path/to/chatgpt-summary.json /path/to/codex-summary.json > /path/to/my-wrapped.json
```

Open `my-wrapped.json` in the viewer. Add sources such as `github-summary.json` or `lovable-summary.json` as additional arguments. The CLI uses UTC and `--through` is an inclusive date. ChatGPT ZIP support looks for exported conversations JSON, not other ZIP contents. Codex counts documented local events; its token total only covers eligible response-level usage, not all session counters or account usage. Codex `.jsonl.zst` archives can be streamed locally if `zstd` is already available on PATH; otherwise the collector reports the skipped archives. It never installs dependencies. Watch for all omitted-data notes.

The viewer can open a whole report or a single source block. You can paste blocks from multiple runs into the `sources` array. Use the included example for the format. A source must carry `label`, `period`, `coverage`, and `metrics` (an array of objects with `label` and a string or number `value`). Optional fields are `series` and `notes`. The report also accepts a `profile` object: `headline`, `summary`, and lists named `strengths`, `learning`, and `next`.

## Run the audit

Use [the audit guide](AUDIT.md) to classify your coverage and avoid false totals. The [optional profile prompt](PROFILE-PROMPT.md) turns **reviewed aggregates and anonymized examples** into a work-style profile. The viewer itself does not call an AI model or infer a personality.

## Privacy and publishing

- Keep exports, raw logs, work examples and generated reports outside the Git checkout. Never put credentials or customer information in example files, commits, issues or PRs.
- If you choose to send aggregates to an AI service, that is a separate action. Check the recipient, share only what you intend to disclose, and do not upload raw histories by default.
- Source exports and formats change. If a reader doesn't recognize a format, use a measured manual aggregate with a clear coverage note rather than guessing.

## Development

Run `python3 -m unittest discover -s tests -v` and `node tests/viewer-smoke.cjs`. The static viewer also works when opened directly from disk. Contributions should include a synthetic fixture and a note on measurement scope. No real logs in issues.

Design inspiration: [claude-wrapped](https://github.com/nateherkai/claude-wrapped) and the year-in-review format. This implementation was written separately; it does not install or run the original project's scanner.
