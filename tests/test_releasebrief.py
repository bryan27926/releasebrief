import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from grok_draft import generate_draft, read_draft
from releasebrief import (VERSION, apply_grok_groups, classify, demo_commits, main,
                          read_commits, render, render_html, render_json, suggest_version)


def completed_response(text, sources, classifications=()):
    draft = {"highlights": [{"text": text, "sources": sources}], "classifications": list(classifications)}
    return {
        "status": "completed",
        "output": [
            {"type": "reasoning"},
            {"type": "message", "content": [
                {"type": "output_text", "text": json.dumps(draft)}
            ]},
        ],
    }


class ReleaseBriefTests(unittest.TestCase):
    def test_spanish_demo_stays_offline_even_with_a_key(self):
        output = io.StringIO()
        with patch("grok_draft.getenv", return_value="not-a-real-key"), patch("grok_draft.urlopen") as request:
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--demo", "--lang", "es"]), 0)
        request.assert_not_called()
        self.assertIn("## Cambios incompatibles", output.getvalue())
        self.assertIn("## Actualizaciones de dependencias y CI", output.getvalue())
        self.assertIn("## Cambios sin clasificar", output.getvalue())
        self.assertIn(demo_commits()[0].sha, output.getvalue())

    def test_missing_key_does_not_create_a_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "draft.md"
            error = io.StringIO()
            with patch("grok_draft.getenv", return_value=""), contextlib.redirect_stderr(error):
                self.assertEqual(main(["--demo", "--grok", "--output", str(path)]), 1)
            self.assertFalse(path.exists())
        self.assertIn("XAI_API_KEY", error.getvalue())

    def test_output_preserves_an_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "draft.md"
            path.write_text("keep this", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--demo", "--output", str(path)]), 1)
            self.assertEqual(path.read_text(encoding="utf-8"), "keep this")

    @unittest.skipUnless(shutil.which("git"), "Git is required for this integration test")
    def test_real_git_range_and_breaking_footer(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("RELEASEBRIEF_TEST_TMP")) as directory:
            repo = Path(directory)

            def run_git(*args):
                result = subprocess.run(["git", "-C", directory, "-c", "user.name=ReleaseBrief Test", "-c",
                                         "user.email=test@example.invalid", *args], capture_output=True,
                                        encoding="utf-8", errors="replace", timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr.strip())

            run_git("init", "--quiet")
            run_git("commit", "--allow-empty", "--message", "chore: initial baseline")
            run_git("tag", "v1.0.0")
            run_git("commit", "--allow-empty", "--message", "fix(sync): conservar los cambios sin conexión",
                    "--message", "BREAKING CHANGE: requires a new config file")
            run_git("commit", "--allow-empty", "--message", "feat: import a CSV")
            commits = read_commits(repo, "v1.0.0")
            self.assertEqual(len(commits), 2)
            self.assertEqual(read_commits(repo, "HEAD"), [])
            with self.assertRaises(ValueError):
                read_commits(repo, "nonexistent-tag")
        text = render(commits, "es", False, None)
        self.assertIn("conservar los cambios sin conexión", text)
        self.assertIn("## Cambios incompatibles", text)
        self.assertNotIn("initial baseline", text)
        self.assertNotIn("## Correcciones", text)

    def test_claim_with_unknown_source_is_rejected(self):
        sha = demo_commits()[0].sha
        response = completed_response("Export in a new format", [sha, "not-a-commit"])
        with self.assertRaisesRegex(ValueError, "outside the selected history"):
            read_draft(response, {sha}, set())

    def test_dependency_noise_matches_actual_commit_formats_without_reclassifying_features(self):
        subjects = [
            "Bump the actions group with 2 updates (#7640)",
            "Bump https://github.com/astral-sh/ruff-pre-commit (#7616)",
            "Update lock-issues.yml to latest dependencies (#7609)",
            "Bump actions/setup-python from 6.2.0 to 6.3.0 in the actions group (#7561)",
            "Bump certifi from 2025.1 to 2025.2",
            "chore(deps-dev): update Ruff",
        ]
        sha = "a" * 40
        for subject in subjects:
            with self.subTest(subject=subject):
                self.assertEqual(classify(sha, subject).group, "dependencies")
        self.assertEqual(classify(sha, "Bump cache limit from 5 to 10").group, "review")
        self.assertEqual(classify(sha, "feat: update dependencies through the settings screen").group, "features")
        self.assertTrue(classify(sha, "chore(deps)!: update the database client").breaking)

    def test_grok_assignments_reject_known_ids_invalid_groups_and_duplicates(self):
        review_id, known_id = "a" * 40, "b" * 40
        cases = (
            ([{"id": known_id, "group": "fixes"}], "not submitted for classification"),
            ([{"id": "unrelated", "group": "docs"}], "not submitted for classification"),
            ([{"id": review_id, "group": "urgent"}], "invalid commit category"),
            ([{"id": review_id, "group": "fixes"}, {"id": review_id, "group": "docs"}], "more than once"),
        )
        for assignments, message in cases:
            with self.subTest(assignments=assignments), self.assertRaisesRegex(ValueError, message):
                read_draft(completed_response("A fix", [review_id], assignments), {review_id, known_id}, {review_id})

    def test_grok_groups_keep_clear_local_classifications_and_mark_inferred_groups(self):
        review_id, known_id, uncertain_id = "a" * 40, "b" * 40, "c" * 40
        commits = [classify(review_id, "Avoid timing out on large downloads"),
                   classify(known_id, "chore(deps): update the HTTP client"), classify(uncertain_id, "Misc tweaks")]
        draft = read_draft(completed_response("Fixed timeouts", [review_id], [{"id": review_id, "group": "fixes"}]),
                           {review_id, known_id, uncertain_id}, {review_id, uncertain_id})
        final = apply_grok_groups(commits, draft.classifications)
        self.assertEqual([commit.group for commit in final], ["fixes", "dependencies", "review"])
        self.assertEqual([commit.grok_group for commit in final], [True, False, False])
        self.assertIn("group suggested by Grok", render(final, "en", False, draft.highlights))
        self.assertIn('"grokGroup": true', render_html(final, "en", False, draft.highlights))

    def test_html_keeps_commit_text_inside_the_json_script(self):
        subject = "fix: preserve </script> & markup"
        document = render_html([classify("a" * 40, subject)], "en", False, None)
        data = document.split('id="release-data">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(data)["commits"][0]["subject"], subject)
        self.assertNotIn(subject, document)

    def test_piped_html_stays_utf8_under_a_legacy_console_encoding(self):
        script = Path(__file__).resolve().parents[1] / "releasebrief.py"
        result = subprocess.run([sys.executable, "-B", str(script), "--demo", "--lang", "es", "--format", "html"],
                                env={**os.environ, "PYTHONIOENCODING": "cp1252"}, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertIn("Revisión de la versión", result.stdout.decode("utf-8"))

    def test_grok_sends_only_allowed_commit_metadata_and_uses_nested_output(self):
        sha = "a" * 40
        commit = classify(sha, "feat: import an inventory", "Private marker in the body")
        mocked_response = completed_response("Import warehouse inventory", [sha])
        environment = {"XAI_API_KEY": "test-key", "XAI_MODEL": "configured-model"}
        with patch("grok_draft.getenv", side_effect=environment.get), patch("grok_draft.urlopen") as request:
            request.return_value.__enter__.return_value = io.BytesIO(json.dumps(mocked_response).encode())
            draft = generate_draft([commit], "en")
        body = json.loads(request.call_args.args[0].data)
        self.assertFalse(body["store"])
        self.assertEqual(body["model"], "configured-model")
        self.assertNotIn("Private marker", json.dumps(body))
        self.assertEqual(draft.highlights[0].sources, (sha,))
        self.assertIn(f"Import warehouse inventory (`{sha[:12]}`)", render([commit], "en", False, draft.highlights))

    def test_portuguese_demo_and_board(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--demo", "--lang", "pt"]), 0)
        self.assertIn("## Mudanças incompatíveis", output.getvalue())
        self.assertIn("## Atualizações de dependências e CI", output.getvalue())
        board = render_html(demo_commits("pt"), "pt", True, None)
        self.assertIn('"lang": "pt"', board)
        self.assertIn("Revisão da versão", board)

    def test_json_output_is_machine_readable(self):
        payload = json.loads(render_json(demo_commits(), "en", True, None))
        self.assertEqual(payload["tool"], "releasebrief")
        self.assertEqual(payload["version"], VERSION)
        self.assertEqual(payload["commits_reviewed"], 6)
        self.assertEqual(payload["breaking_changes"], 1)
        self.assertEqual(payload["groups"]["dependencies"], 1)
        self.assertEqual(len(payload["commits"]), 6)
        self.assertTrue(all(len(commit["id"]) == 40 for commit in payload["commits"]))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--demo", "--format", "json"]), 0)
        self.assertEqual(json.loads(output.getvalue())["commits_reviewed"], 6)

    def test_semver_suggestion_follows_breaking_features_and_fixes(self):
        sha = "a" * 40
        breaking = [classify(sha, "feat(config)!: require a warehouse ID")]
        feature = [classify(sha, "feat: export as CSV")]
        fix = [classify(sha, "fix: preserve edits")]
        chore = [classify(sha, "chore(deps): update the parser")]
        self.assertEqual(suggest_version("v2.4.1", breaking), "3.0.0")
        self.assertEqual(suggest_version("0.4.1", breaking), "0.5.0")
        self.assertEqual(suggest_version("2.4.1", feature), "2.5.0")
        self.assertEqual(suggest_version("2.4.1", fix), "2.4.2")
        self.assertIsNone(suggest_version("2.4.1", chore))
        self.assertIsNone(suggest_version("not-a-version", feature))
        self.assertIn("Suggested next version: v3.0.0", render(breaking, "en", False, None, "v2.4.1"))
        payload = json.loads(render_json(feature, "en", False, None, "v2.4.1"))
        self.assertEqual(payload["suggested_version"], "2.5.0")

    @unittest.skipUnless(shutil.which("git"), "Git is required for this integration test")
    def test_path_filter_limits_commits_to_a_monorepo_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            def run_git(*args):
                result = subprocess.run(["git", "-C", directory, "-c", "user.name=ReleaseBrief Test", "-c",
                                         "user.email=test@example.invalid", *args], capture_output=True,
                                        encoding="utf-8", errors="replace", timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr.strip())
            run_git("init", "--quiet")
            (repo / "app").mkdir(); (repo / "docs").mkdir()
            (repo / "app" / "main.py").write_text("print(1)\n", encoding="utf-8")
            run_git("add", "."); run_git("commit", "--message", "feat: add the app")
            run_git("tag", "v1.0.0")
            (repo / "docs" / "guide.md").write_text("guide\n", encoding="utf-8")
            run_git("add", "."); run_git("commit", "--message", "docs: write the guide")
            (repo / "app" / "main.py").write_text("print(2)\n", encoding="utf-8")
            run_git("add", "."); run_git("commit", "--message", "fix: correct the output")
            all_commits = read_commits(repo, "v1.0.0")
            app_commits = read_commits(repo, "v1.0.0", ["app"])
        self.assertEqual(len(all_commits), 2)
        self.assertEqual([commit.title for commit in app_commits], ["correct the output"])


if __name__ == "__main__":
    unittest.main()
