# ReleaseBrief

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![Tests](https://img.shields.io/badge/tests-15%20passing-brightgreen)

![The ReleaseBrief review board with fictional demo data: filter changes, inspect each commit, approve items, and download the approved Markdown notes.](docs/review-board.svg)

ReleaseBrief turns Git history into a release review board. Filter changes, inspect the commit behind each item, and export the items you approve as Markdown. Each entry carries a commit ID so a maintainer can check the source. ReleaseBrief groups changes by type and flags breaking changes detected from commit conventions. When the range contains both routine dependency updates and other changes, the board opens on **Release changes**. Routine updates are available under **All changes** and **Dependency and CI updates**.

## Quick start

Use Python 3.10 or newer. Git is required when reading a repository. The demo runs offline with Python alone and requires no API key or third-party packages.

Install it as a command:

```sh
pip install .
releasebrief --demo
```

Or run it straight from a checkout, with no installation:

```sh
python releasebrief.py --demo
```

See [EXAMPLE.md](EXAMPLE.md) for a sample Markdown draft. Generate the review board with fictional example data, then open `review.html` in a browser.

```sh
python releasebrief.py --demo --format html --output review.html
```

[report.html](report.html) is the source template used to generate each standalone review board.

To write notes for a local repository, pass its path and a tag, branch, or commit that marks the last release. Add `--format html` and use an `.html` output filename for a review board.

```sh
python releasebrief.py --repo PATH --since v1.0.0 --output release-notes.md
```

For automation and CI pipelines, `--format json` prints the same draft as
machine-readable JSON: commit IDs, subjects, groups, breaking-change flags,
group counts, and any Grok highlights with their cited sources.

```sh
releasebrief --repo PATH --since v1.0.0 --format json --output release.json
```

When `--since` is a version tag such as `v1.0.0`, the draft also suggests
the next semantic version: breaking changes bump the major version (the
minor version while the project is on 0.x), features bump the minor version,
and fixes bump the patch version. Use `--from-version` to state the current
version explicitly. In a monorepo, repeat `--path` to include only commits
that touched those folders:

```sh
releasebrief --repo PATH --since v1.0.0 --path packages/api --path packages/web
```

Omit `--output` to print the draft. Omit `--since` to use up to 30 of the latest non-merge commits. With `--since`, ReleaseBrief reads the non-merge commits after the starting ref through `HEAD` and stops with an error if the range contains more than 100. Choose a newer starting point to draft a smaller release.

## GitHub Action

Use ReleaseBrief in CI to draft notes when a release tag is pushed. The
checkout needs full history so the previous tag is reachable:

```yaml
name: Release notes
on:
  push:
    tags: ["v*"]
jobs:
  notes:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
      - uses: bryan27926/releasebrief@main
        with:
          since: v1.0.0
          format: markdown
          output: release-notes.md
      - uses: actions/upload-artifact@v4
        with:
          name: release-notes
          path: release-notes.md
```

Inputs: `since`, `path`, `lang` (`en`, `es`, or `pt`), `format`
(`markdown`, `html`, or `json`), `output`, and `grok` (`true` also needs
`XAI_API_KEY` in the step environment). A demo board workflow
(`.github/workflows/pages.yml`) publishes the fictional demo to GitHub Pages
on every push to `main` once Pages is enabled for the repository.

## Offline classification

The offline rules recognize Conventional Commits and group common dependency maintenance subjects under **Dependency and CI updates**. Examples include named dependency groups, explicit version bumps, dependency scopes such as `chore(deps)` and `build(deps-dev)`, and subjects that explicitly update a workflow to the latest dependencies. Ambiguous subjects go to **Needs review**.

## Optional Grok review

Set `XAI_API_KEY` in your shell and add `--grok` to use the Grok Responses API. API usage may incur charges.

```sh
python releasebrief.py --repo PATH --since v1.0.0 --grok
```

This mode asks Grok to classify only changes the offline rules leave in **Needs review**. Suggested categories are labeled in the draft and the review board. Ambiguous items stay in **Needs review**. Grok can also suggest release highlights, and ReleaseBrief verifies that each highlight cites commit IDs from the selected range. In the board, select a citation to open the matching commit evidence. Review the suggestions against the source before publishing.

The request sends only commit subjects, IDs, classifications, and breaking-change flags from the selected history. Check the subjects for sensitive information before opting in. ReleaseBrief determines breaking-change flags from Git history.

The default model is `grok-4.7`. With valid credentials, run the command above to confirm that the model is available to your account. If the API reports that it is unavailable, set `XAI_MODEL` in your shell to a model your Grok account can access and rerun the command. Automated tests use simulated API responses so CI needs no credentials. A live run with Grok 4.7 was also completed and is documented under "Public repository pilot" below: it reclassified 7 of the 8 commits the offline rules left unclassified.

## Public repository pilot

The offline pilot compared both versions of ReleaseBrief on the same 30 non-merge commits after [Requests commit `cd90742`](https://github.com/psf/requests/commit/cd90742ed94d901759e26766197d0ce7c7bd9c8e) through [commit `76dfda3`](https://github.com/psf/requests/commit/76dfda3dbbe33933fa68700320ad889a3b97aa6a).

| Group | Previous offline rules | Current offline rules |
| --- | ---: | ---: |
| Dependency and CI updates | 0 | 22 |
| Needs review | 30 | 8 |

For example, the current rules recognize the latest group bump as dependency maintenance and leave an unstructured change like a fix to a contribution-guide link for human review. To reproduce the current review board, run the following commands from the ReleaseBrief directory. Git fetches the history without checking out the Requests files, and ReleaseBrief processes it offline.

```sh
git init requests-history
git -C requests-history fetch --depth=40 --no-tags https://github.com/psf/requests.git 76dfda3dbbe33933fa68700320ad889a3b97aa6a
git -C requests-history update-ref --no-deref HEAD FETCH_HEAD
python releasebrief.py --repo requests-history --since cd90742ed94d901759e26766197d0ce7c7bd9c8e --format html --output requests-review.html
```

## Live Grok run on Requests

The same 30 Requests commits were run with `--grok --lang es`. The request used model `grok-4.7` through the xAI Responses API and finished in about 17 seconds.

| Group | Offline rules | With `--grok` |
| --- | ---: | ---: |
| Dependency and CI updates | 22 | 22 |
| Fixes | 0 | 1 |
| Documentation | 0 | 2 |
| Maintenance | 0 | 4 |
| Needs review | 8 | 1 |

Grok reclassified 7 of the 8 unclassified commits: one fix ([`6f205ff`](https://github.com/psf/requests/commit/6f205ff422bccd5e4c4fc0b64c5f3e7df5181db6), `_encode_files` detection), two documentation changes ([`d38495c`](https://github.com/psf/requests/commit/d38495c90653496c3c81f31e8f9bef162b400b44) and [`c4367f2`](https://github.com/psf/requests/commit/c4367f231b5dc54f23f2983828562ce3a7555a8a), AI Policy), and four maintenance changes (`74c56d5`, `661970d`, `1190afd`, `e50e594`). It left [`6f66281`](https://github.com/psf/requests/commit/6f66281a1d6326b1b9c4ac09ca30de0fc4e6ef43) (hasattr checks) for human review. Each suggested group is marked in the report so a maintainer can accept or change it.

Grok's user-facing draft contained a single highlight, the `_encode_files` fix, citing `6f205ff`. It added no claims beyond the commit subjects, and every citation came from the selected range.

## Suggested pilot

Pick a small project with a tagged release and draft notes for the changes since that tag. Check each bullet against its commit, confirm the breaking changes with a maintainer, and compare the offline draft with the Grok draft if you have API access. Record one concrete improvement for the next release.

## Inicio rápido en español

Para generar el panel de revisión en español con datos ficticios, ejecuta `python releasebrief.py --demo --lang es --format html --output revision.html` y abre `revision.html` en el navegador. Para probar con tu propio historial, sustituye `--demo` por `--repo RUTA --since ETIQUETA`, usando la ruta del repositorio y la etiqueta de la versión anterior. La interfaz y los títulos del informe siguen el idioma elegido. Los mensajes de commit conservan su idioma original.

## Início rápido em português

Para gerar o painel de revisão em português com dados fictícios, execute
`releasebrief --demo --lang pt --format html --output revisao.html` e abra
`revisao.html` no navegador. Para usar o seu próprio histórico, troque
`--demo` por `--repo CAMINHO --since ETIQUETA`, com o caminho do repositório
e a etiqueta da versão anterior. A interface e os títulos do relatório seguem
o idioma escolhido; as mensagens de commit mantêm o idioma original.

## Tests

```sh
python -m unittest discover -s tests
```
