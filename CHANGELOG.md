# Changelog

## 3.1.0

- Reusable GitHub Action (`action.yml`) and a GitHub Pages demo workflow.
- Semantic-version suggestion from the classified changes, shown in the
  Markdown draft, the review board, and the JSON output.
- `--path` filter for monorepos (repeatable).
- Issue templates, security policy, and roadmap.

## 3.0.0

- Interactive HTML review board: filter changes, inspect the commit behind
  each item, approve items, and export the approved notes as Markdown.
- Offline classification of Conventional Commits, with dependency and CI
  maintenance grouped separately from release changes.
- Optional Grok review (`--grok`): classifies only the changes the offline
  rules leave in **Needs review** and suggests user-facing highlights whose
  citations are verified against the selected commit range.
- Reports in English, Spanish, and Portuguese (`--lang en|es|pt`).
- Machine-readable JSON output (`--format json`) for automation and CI.
- Installable package with a `releasebrief` console command.
- Public pilot on the Requests history, documented in the README, including
  a live Grok run that reclassified 7 of 8 unclassified commits.
