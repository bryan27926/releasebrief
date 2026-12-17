# Security

ReleaseBrief runs locally and offline by default. It reads Git history with
the `git` command and writes the report you ask for. It has no runtime
dependencies and makes no network requests unless you pass `--grok`.

With `--grok`, the request sends only commit subjects, IDs, classifications,
and breaking-change flags from the selected range to the xAI API, using the
key from your `XAI_API_KEY` environment variable. Commit bodies are never
sent. Check the subjects in the selected range for sensitive information
before opting in.

Grok's reply is treated as untrusted data: highlights must cite commit IDs
from the selected range, classifications must refer to submitted
unclassified commits, and anything else is rejected before rendering.

To report a vulnerability, open a GitHub issue describing the impact without
including secrets or private commit data. If the report itself is sensitive,
say so in the issue title and a maintainer will arrange a private channel.
