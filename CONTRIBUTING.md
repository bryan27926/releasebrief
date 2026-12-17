# Contributing

ReleaseBrief is a small, dependency-free Python tool. Contributions that keep
it that way are welcome.

## Run the tests

```sh
python -m unittest discover -s tests
```

Python 3.10 or newer is required. Git is required for the integration test
and for repository mode; the demo runs offline with Python alone.

## Ground rules

- **No runtime dependencies.** The standard library only, so the tool runs
  anywhere Python does.
- **Every claim cites a commit.** Anything the report states must be
  traceable to a commit ID in the selected range. AI suggestions are labeled
  as suggestions and verified against the source before rendering.
- **Offline first.** Classification rules must work without a network or an
  API key. The Grok review stays opt-in (`--grok`) and sends only commit
  subjects, IDs, classifications, and breaking-change flags.
- **Add a test with every behavior change**, including new classification
  rules and new report languages.

## Good first contributions

- A classification rule for a real dependency-bump format the offline rules
  currently leave in **Needs review** (include the commit subject in the test).
- A new report language: add the labels in `releasebrief.py`, the board
  strings in `report.html`, and demo subjects in `demo_commits`.
- Documentation fixes and clearer error messages.
