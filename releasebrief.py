"""Turn local Git history into an auditable Markdown release draft."""

import argparse
from dataclasses import dataclass, replace
import json
from pathlib import Path
import re
import subprocess
import sys

from grok_draft import Highlight, generate_draft

VERSION = "3.1.0"


CONVENTIONAL = re.compile(r"^(?P<kind>[a-z]+)(?:\((?P<scope>[^()]+)\))?(?P<breaking>!)?:\s+(?P<title>.+)$", re.I)
BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE:\s*\S", re.M)
DEPENDENCY_SCOPE = re.compile(r"(?:deps|dependencies)(?:[-/][\w/-]+)?", re.I)
DEPENDENCY_SUBJECT = re.compile(
    r"^(?:"
    r"(?:bump|update|upgrade) (?:the )?\S+ group\b.*\b\d+ updates?\b"
    r"|(?:bump|update|upgrade) (?:the )?(?:(?:dev|development|test|runtime|production)[ -])?dependencies\b"
    r"|\[pre-commit\.ci\] (?:pre-commit )?autoupdate\b"
    r"|(?:bump|update|upgrade) (?:dependency )?[\w@./-]+(?: requirement)? from v?\d+\.\d+\S* to v?\d+\.\d+\S*"
    r"|(?:bump|update|upgrade) [\w@.-]+/[\w@./-]+ from \S+ to \S+"
    r"|bump https://github\.com/[\w.-]+/[\w.-]+(?: \(#\d+\))?$"
    r"|update [\w./-]+ to (?:the )?latest dependencies\b"
    r")", re.I,
)
GROUPS = {
    "feat": "features", "fix": "fixes", "perf": "performance", "docs": "docs",
    "build": "maintenance", "chore": "maintenance", "ci": "maintenance",
    "refactor": "maintenance", "style": "maintenance", "test": "maintenance", "deps": "dependencies",
}
REPORT_GROUPS = ("features", "fixes", "performance", "docs", "dependencies", "maintenance", "review")
LABELS = {
    "en": {
        "title": "Release draft", "summary": "Grok draft for users", "breaking": "Breaking changes",
        "features": "Features", "fixes": "Fixes", "performance": "Performance", "docs": "Documentation",
        "dependencies": "Dependency and CI updates", "maintenance": "Maintenance",
        "review": "Unclassified changes to review", "evidence": "Commit evidence", "grok_group": "group suggested by Grok",
        "empty": "No commits in the selected range.", "count": "Commits reviewed",
        "demo": "Demo with fictional commit data.", "draft": "Verify the wording against the cited commits before publishing.",
        "no_highlights": "Grok suggested no user-facing highlights for this range.",
        "suggested_version": "Suggested next version", "no_bump": "no version bump suggested",
    },
    "es": {
        "title": "Borrador de la versión", "summary": "Borrador de Grok para usuarios", "breaking": "Cambios incompatibles",
        "features": "Novedades", "fixes": "Correcciones", "performance": "Rendimiento", "docs": "Documentación",
        "dependencies": "Actualizaciones de dependencias y CI", "maintenance": "Mantenimiento",
        "review": "Cambios sin clasificar que requieren revisión", "evidence": "Commits de referencia",
        "grok_group": "grupo sugerido por Grok",
        "empty": "No hay commits en el rango seleccionado.", "count": "Commits revisados",
        "demo": "Demostración con commits ficticios.", "draft": "Comprueba cada punto con los commits citados antes de publicar.",
        "no_highlights": "Grok no sugirió novedades para los usuarios en este rango.",
        "suggested_version": "Próxima versión sugerida", "no_bump": "sin cambio de versión sugerido",
    },
    "pt": {
        "title": "Rascunho da versão", "summary": "Rascunho do Grok para usuários", "breaking": "Mudanças incompatíveis",
        "features": "Novidades", "fixes": "Correções", "performance": "Desempenho", "docs": "Documentação",
        "dependencies": "Atualizações de dependências e CI", "maintenance": "Manutenção",
        "review": "Mudanças sem classificação para revisar", "evidence": "Commits de referência",
        "grok_group": "grupo sugerido pelo Grok",
        "empty": "Não há commits no intervalo selecionado.", "count": "Commits revisados",
        "demo": "Demonstração com commits fictícios.", "draft": "Confira cada ponto com os commits citados antes de publicar.",
        "no_highlights": "O Grok não sugeriu novidades para os usuários neste intervalo.",
        "suggested_version": "Próxima versão sugerida", "no_bump": "sem mudança de versão sugerida",
    },
}


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str
    title: str
    group: str
    breaking: bool
    grok_group: bool = False

    @property
    def ref(self) -> str:
        return f"`{self.sha[:12]}`"


def classify(sha: str, subject: str, body: str = "") -> Commit:
    match = CONVENTIONAL.match(subject)
    breaking = bool(BREAKING_FOOTER.search(body))
    title = match["title"] if match else subject or "(no subject)"
    kind = match["kind"].lower() if match else ""
    scope = (match["scope"] or "") if match else ""
    group = GROUPS.get(kind, "review")
    if kind in {"build", "chore", "ci"} and DEPENDENCY_SCOPE.fullmatch(scope):
        group = "dependencies"
    elif group in {"review", "maintenance"} and DEPENDENCY_SUBJECT.match(title):
        group = "dependencies"
    return Commit(sha, subject, title, group, breaking or bool(match and match["breaking"]))


def apply_grok_groups(commits: list[Commit], classifications: dict[str, str]) -> list[Commit]:
    updated = []
    for commit in commits:
        group = classifications.get(commit.sha, "review")
        if commit.group == "review" and group != "review":
            commit = replace(commit, group=group, grok_group=True)
        updated.append(commit)
    return updated


SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def parse_version(value: str | None) -> tuple[int, int, int] | None:
    match = SEMVER.match(value.strip()) if value else None
    return tuple(int(part) for part in match.groups()) if match else None


def suggest_version(current: str | None, commits: list[Commit]) -> str | None:
    """Suggest the next semantic version from the classified changes.

    Breaking changes bump the major version (the minor version while the
    project is still on 0.x, per semver), features bump the minor version,
    and fixes or performance work bump the patch version. Dependency,
    documentation, and maintenance changes alone suggest no release.
    """
    parsed = parse_version(current)
    if parsed is None or not commits:
        return None
    major, minor, patch = parsed
    if any(commit.breaking for commit in commits):
        major, minor, patch = (0, minor + 1, 0) if major == 0 else (major + 1, 0, 0)
    elif any(commit.group == "features" for commit in commits):
        minor, patch = minor + 1, 0
    elif any(commit.group in {"fixes", "performance"} for commit in commits):
        patch += 1
    else:
        return None
    return f"{major}.{minor}.{patch}"


def git(repo: Path, *arguments: str) -> str:
    try:
        result = subprocess.run(["git", "-C", str(repo.resolve()), *arguments], check=True,
                                capture_output=True, encoding="utf-8", errors="replace", timeout=30)
    except FileNotFoundError as exc:
        raise ValueError("Git is required for repository mode. Try --demo or install Git.") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(exc.stderr.strip() or "Git could not read the selected history.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Git took too long. Try a narrower commit range.") from exc
    return result.stdout


def read_commits(repo: Path, since: str | None, paths: list[str] | None = None) -> list[Commit]:
    history = "HEAD"
    limit = 30
    if since is not None:
        base = git(repo, "rev-parse", "--verify", "--end-of-options", f"{since}^{{commit}}").strip()
        history = f"{base}..HEAD"
        limit = 101
    records = git(repo, "log", "--no-merges", "--encoding=UTF-8", "-z", "--format=%H%x00%s%x00%b",
                  f"--max-count={limit}", history, "--", *(paths or []))
    fields = records[:-1].split("\0") if records else []
    commits = [classify(sha, subject, body) for sha, subject, body in zip(fields[::3], fields[1::3], fields[2::3])]
    if since is not None and len(commits) > 100:
        raise ValueError("The range has more than 100 non-merge commits. Choose a more recent starting point.")
    return commits


def demo_commits(lang: str = "en") -> list[Commit]:
    samples = [
        ("4c8a021", "feat(export): export low-stock items as CSV",
         "feat(export): exportar a CSV los productos con pocas existencias",
         "feat(export): exportar para CSV os produtos com pouco estoque"),
        ("5167fc2", "fix(sync): preserve unsent inventory edits when a connection drops",
         "fix(sync): conservar los cambios de inventario cuando se corta la conexión",
         "fix(sync): manter as edições de estoque quando a conexão cai"),
        ("903f4de", "feat(config)!: require a warehouse ID in import settings",
         "feat(config)!: exigir un identificador de almacén al importar",
         "feat(config)!: exigir um identificador de armazém ao importar"),
        ("7fc53b4", "docs: document the warehouse migration",
         "docs: explicar cómo migrar los almacenes existentes",
         "docs: explicar como migrar os armazéns existentes"),
        ("b286f6c", "Update validation for old inventory files",
         "Actualizar la validación de archivos de inventario antiguos",
         "Atualizar a validação de arquivos de estoque antigos"),
        ("db5f70a", "chore(deps): update the CSV parser to 2.1",
         "chore(deps): actualizar el lector de CSV a la versión 2.1",
         "chore(deps): atualizar o leitor de CSV para a versão 2.1"),
    ]
    column = {"en": 1, "es": 2, "pt": 3}[lang]
    return [classify(sample[0] + str(index) * 33, sample[column])
            for index, sample in enumerate(samples, start=1)]


def markdown_text(value: str) -> str:
    plain = " ".join(value.split())
    return re.sub(r"([\\`*_\[\]<>~!])", r"\\\1", plain)


def render(commits: list[Commit], lang: str, demo: bool, highlights: list[Highlight] | None,
           current_version: str | None = None) -> str:
    labels = LABELS[lang]
    by_sha = {commit.sha: commit for commit in commits}
    lines = [f"# {labels['title']}", ""]
    if demo:
        lines.extend([f"> {labels['demo']}", ""])
    if not commits:
        return "\n".join([*lines, labels["empty"], ""])
    lines.extend([f"{labels['count']}: {len(commits)}", ""])
    suggested = suggest_version(current_version, commits)
    if parse_version(current_version) is not None:
        shown = f"v{suggested}" if suggested else labels["no_bump"]
        lines.extend([f"{labels['suggested_version']}: {shown}", ""])
    if highlights is not None:
        message = labels["draft"] if highlights else labels["no_highlights"]
        lines.extend([f"## {labels['summary']}", "", message, ""])
        for highlight in highlights:
            refs = ", ".join(by_sha[sha].ref for sha in highlight.sources)
            lines.append(f"- {markdown_text(highlight.text)} ({refs})")
        lines.append("")
    groups = {"breaking": [commit for commit in commits if commit.breaking]}
    for group in REPORT_GROUPS:
        groups[group] = [commit for commit in commits if commit.group == group and not commit.breaking]
    for group, entries in groups.items():
        if entries:
            lines.extend([f"## {labels[group]}", ""])
            for commit in entries:
                attribution = f" · {labels['grok_group']}" if commit.grok_group else ""
                lines.append(f"- {markdown_text(commit.title)} ({commit.ref}{attribution})")
            lines.append("")
    lines.extend([f"## {labels['evidence']}", ""])
    lines.extend(f"- `{commit.sha}` {markdown_text(commit.subject)}" for commit in commits)
    return "\n".join([*lines, ""])


def render_json(commits: list[Commit], lang: str, demo: bool, highlights: list[Highlight] | None,
                current_version: str | None = None) -> str:
    """Machine-readable draft for automation and CI pipelines."""
    groups = {group: sum(1 for commit in commits if commit.group == group) for group in REPORT_GROUPS}
    payload = {
        "tool": "releasebrief",
        "version": VERSION,
        "lang": lang,
        "demo": demo,
        "commits_reviewed": len(commits),
        "breaking_changes": sum(1 for commit in commits if commit.breaking),
        "current_version": current_version,
        "suggested_version": suggest_version(current_version, commits),
        "groups": groups,
        "suggestedVersion": suggest_version(current_version, commits),
        "highlights": None if highlights is None else [
            {"text": highlight.text, "sources": list(highlight.sources)} for highlight in highlights
        ],
        "commits": [
            {"id": commit.sha, "subject": commit.subject, "title": commit.title,
             "group": commit.group, "breaking": commit.breaking, "grok_group": commit.grok_group}
            for commit in commits
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def render_html(commits: list[Commit], lang: str, demo: bool, highlights: list[Highlight] | None,
                current_version: str | None = None) -> str:
    data = {
        "lang": lang,
        "demo": demo,
        "commits": [
            {"id": commit.sha, "subject": commit.subject, "title": commit.title,
             "group": commit.group, "breaking": commit.breaking, "grokGroup": commit.grok_group}
            for commit in commits
        ],
        "currentVersion": current_version,
        "suggestedVersion": suggest_version(current_version, commits),
        "highlights": None if highlights is None else [
            {"text": highlight.text, "sources": highlight.sources} for highlight in highlights
        ],
    }
    serialized = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("&", "\\u0026")
    candidates = [Path(__file__).with_name("report.html"),
                  Path(sys.prefix) / "share" / "releasebrief" / "report.html"]
    template_path = next((path for path in candidates if path.is_file()), candidates[0])
    template = template_path.read_text(encoding="utf-8")
    return template.replace("__RELEASEBRIEF_DATA__", serialized, 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="use a built-in fictional Git history")
    parser.add_argument("--repo", type=Path, help="Git repository path (default: current directory)")
    parser.add_argument("--since", help="exclude this tag or commit and read through HEAD")
    parser.add_argument("--path", action="append", default=[],
                        help="only include commits touching this path (repeatable, for monorepos)")
    parser.add_argument("--from-version",
                        help="current release version for the semver suggestion (default: --since when it is a version tag)")
    parser.add_argument("--lang", choices=LABELS, default="en", help="report headings and optional AI draft language")
    parser.add_argument("--grok", action="store_true", help="send commit subjects, IDs and labels to Grok")
    parser.add_argument("--format", choices=("markdown", "html", "json"), default="markdown",
                        help="Markdown draft, interactive HTML report, or machine-readable JSON")
    parser.add_argument("--version", action="version", version=f"releasebrief {VERSION}")
    parser.add_argument("--output", type=Path, help="write to a new file instead of stdout")
    args = parser.parse_args(argv)
    if args.demo and (args.repo is not None or args.since is not None or args.path):
        parser.error("--demo cannot be combined with --repo, --since, or --path")
    if args.from_version is not None and parse_version(args.from_version) is None:
        parser.error("--from-version must look like 1.2.3 or v1.2.3")
    try:
        commits = demo_commits(args.lang) if args.demo else read_commits(args.repo or Path.cwd(), args.since, args.path)
        draft = generate_draft(commits, args.lang) if args.grok and commits else None
        if draft is not None:
            commits = apply_grok_groups(commits, draft.classifications)
        render_report = {"html": render_html, "json": render_json}.get(args.format, render)
        current_version = args.from_version or (args.since if parse_version(args.since) else None)
        report = render_report(commits, args.lang, args.demo,
                               None if draft is None else draft.highlights, current_version)
        if args.output is None:
            if not sys.stdout.isatty() and hasattr(sys.stdout, "buffer"):
                sys.stdout.buffer.write(report.encode("utf-8"))
            else:
                sys.stdout.write(report)
        else:
            with args.output.open("x", encoding="utf-8", newline="\n") as output:
                output.write(report)
    except (OSError, ValueError) as exc:
        print(f"ReleaseBrief: {exc}", file=sys.stderr)
        return 1
    return 0


def entry() -> None:
    """Console-script entry point for the installed `releasebrief` command."""
    sys.exit(main())


if __name__ == "__main__":
    entry()
