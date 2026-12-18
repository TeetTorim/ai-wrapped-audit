# Audit your AI year

## 1. Set the boundary

Choose a year, cutoff, time zone and account/workspace. List the surfaces you used. Record access gaps, deleted records, other devices and any period that is only a sample. Snapshot data should say when it was taken.

## 2. Record evidence with each number

| Field | Example (synthetic) |
| --- | --- |
| Metric | Opened pull requests |
| Value and unit | 12 PRs |
| Period | Jan 1–Dec 31, 2026 UTC |
| Population | My account, repos visible to the authenticated search |
| Source and method | GitHub search, unique PR IDs |
| Excludes | Repos outside access, commits without PRs, deployments |

Use clear coverage text in every source block. Representative work samples explain what the measures do not.

## 3. Check each system's semantics

- **ChatGPT:** distinguish created chats from messages or active days. Export availability depends on your plan and permissions. Never derive tokens by multiplying chat counts. Use official analytics where eligible and preserve their actual date range.
- **Codex:** cumulative counters are not line items. Repeated snapshots and rate-limit events can re-emit the same total; resumed or forked sessions can inherit counters. Count distinct sessions and use in-period deltas only when the baseline is known. Exclude ambiguous/reset sequences from exact totals. Cached input is a subset of input, and reasoning can be a subset of output. Do not equate reported tokens with cost.
- **GitHub:** validate counts against non-overlapping date windows when needed. A merged PR is not proof of deployment or delivery to customers.
- **Lovable:** keep a year-to-date counter separate from a lifetime portfolio. Platform processing time is not necessarily user time saved.
- **Sites:** inventory what you own or can see; verify audience separately. A published address is not proof of public access.
- **Plugins and skills:** separate installed inventory, attempts, successful actions, user mentions and actual invocations. State if ranking reflects only a local sample; retries can dominate call counts.

## 4. Separate the story from the numbers

Describe a few choices that changed a result. Use one concrete example per claimed strength or learning point. Use tentative phrasing for interpretations. Avoid diagnoses and claims about sensitive or unseen traits. A portrait should be symbolic, not a reconstruction of somebody's likeness.

## 5. Before sharing

- Reconcile totals with their components and check the same date range and population for comparisons.
- Check every source, file and link for private names, keys, IDs, internal URLs and unredacted project context.
- Print or preview the report from an ordinary browser. If you publish a repository, double-check its full commit contents and use synthetic demo data only.
