"""Static export smoke tests."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from plaza.server import app
from tools.static_site.build import (
    MARKER,
    StaticBuildError,
    build_static,
    normalize_base_path,
    rewrite_root_urls,
)


class StaticBuildTest(unittest.TestCase):
    def setUp(self) -> None:
        self._old_history = os.environ.get("BEADMATCH_HISTORY")
        os.environ["BEADMATCH_HISTORY"] = "off"

    def tearDown(self) -> None:
        if self._old_history is None:
            os.environ.pop("BEADMATCH_HISTORY", None)
        else:
            os.environ["BEADMATCH_HISTORY"] = self._old_history

    def test_base_path_and_root_url_rewrite(self) -> None:
        self.assertEqual(normalize_base_path("/BeadMatch/"), "/BeadMatch")
        self.assertEqual(normalize_base_path(""), "")
        html = '<a href="/games/calc/">x</a><script src="/static/a.js"></script>'
        got = rewrite_root_urls(html, "/BeadMatch")
        self.assertIn('href="/BeadMatch/games/calc/"', got)
        self.assertIn('src="/BeadMatch/static/a.js"', got)

    def test_one_game_export(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "site"
            marker = build_static(
                out,
                base_path="/BeadMatch",
                game_ids=["mathfacts"],
                client=TestClient(app),
            )
            self.assertEqual(marker["games"], 1)
            self.assertEqual(marker["extras"], 6)

            site = json.loads((out / "data" / "site.json").read_text(encoding="utf-8"))
            self.assertEqual([row["id"] for row in site["games"]], ["mathfacts"])

            levels = json.loads(
                (out / "data" / "games" / "mathfacts" / "levels.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(levels["total"], 26)
            puzzle = json.loads(
                (out / "data" / "games" / "mathfacts" / "puzzles" / "1-1.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(puzzle["answer_value"], 2)

            page = (out / "games" / "mathfacts" / "index.html").read_text(encoding="utf-8")
            self.assertIn("static-api.js", page)
            self.assertLess(page.index("static-api.js"), page.index("window.API_BASE"))
            self.assertIn('href="/BeadMatch/games/calc/"', page)
            self.assertNotIn("C:\\\\Code\\\\AI", page)

            history = (out / "history" / "index.html").read_text(encoding="utf-8")
            self.assertIn("BEADMATCH_STATIC", history)
            self.assertIn("static-api.js", history)
            self.assertTrue((out / MARKER).is_file())
            self.assertTrue((out / ".nojekyll").is_file())

            node = shutil.which("node")
            if node:
                runtime_test = Path(__file__).with_name("static_runtime_test.mjs")
                env = dict(os.environ, STATIC_SITE=str(out))
                done = subprocess.run(
                    [node, str(runtime_test)],
                    cwd=out,
                    env=env,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(done.returncode, 0, done.stderr + done.stdout)

    def test_refuses_to_replace_unknown_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "site"
            out.mkdir()
            (out / "keep.txt").write_text("do not delete", encoding="utf-8")
            with self.assertRaises(StaticBuildError):
                build_static(out, game_ids=["mathfacts"], client=TestClient(app))
            self.assertEqual((out / "keep.txt").read_text(encoding="utf-8"), "do not delete")


if __name__ == "__main__":
    unittest.main()
