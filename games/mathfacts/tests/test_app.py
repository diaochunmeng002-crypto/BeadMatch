"""串珠算术后端接口测试。"""

import os
import unittest

os.environ.setdefault("BEADMATCH_HISTORY", "off")

from fastapi.testclient import TestClient

from games.mathfacts.api import app

client = TestClient(app)


class TestMathFacts(unittest.TestCase):
    def test_levels_group_by_first_addend(self):
        body = client.get("/api/mathfacts/levels").json()
        self.assertEqual(body["total"], 25)
        self.assertEqual([row["level"] for row in body["levels"]], list(range(1, 6)))
        self.assertEqual([row["count"] for row in body["levels"]], [9, 7, 5, 3, 1])
        self.assertEqual([row["name"] for row in body["levels"]],
                         ["1 + x", "2 + x", "3 + x", "4 + x", "5 + x"])
        self.assertEqual(body["levels"][0]["range"], "1+1～1+9")
        self.assertEqual(body["levels"][-1]["range"], "5+5")

    def test_question_has_no_story(self):
        body = client.get("/api/mathfacts/puzzles/2-8").json()
        self.assertEqual(body["left"], 2)
        self.assertEqual(body["right"], 8)
        self.assertEqual(body["beads"], 10)
        self.assertEqual(body["answer_value"], 10)
        self.assertEqual(body["level_name"], "2 + x")
        self.assertEqual([row["color"] for row in body["participants"]], ["R", "Y"])
        self.assertNotIn("title", body)
        self.assertNotIn("story", body)
        self.assertTrue(body["rule"].endswith("一共有几颗？"))
        self.assertIn("+", body["rule"])

        one = client.get("/api/mathfacts/puzzles/1-1").json()
        self.assertEqual(one["answer_value"], 2)
        self.assertEqual(one["rule"], "红色 1 颗 + 黄色 1 颗，一共有几颗？")

    def test_last_level_has_only_five_plus_five(self):
        listing = client.get("/api/mathfacts/puzzles", params={"level": 5}).json()
        self.assertEqual(listing["count"], 1)
        self.assertEqual(listing["puzzles"][0]["id"], "5-5")
        picked = client.get("/api/mathfacts/random", params={"level": 5}).json()
        self.assertEqual(picked["id"], "5-5")

    def test_random_can_exclude_current_fact(self):
        first = client.get("/api/mathfacts/random", params={"level": 2}).json()
        second = client.get("/api/mathfacts/random", params={
            "level": 2,
            "exclude": first["id"],
        }).json()
        self.assertNotEqual(first["id"], second["id"])

    def test_next_follows_order_and_wraps_within_level(self):
        self.assertEqual(
            client.get("/api/mathfacts/next", params={"level": 2}).json()["id"],
            "2-2",
        )
        self.assertEqual(
            client.get("/api/mathfacts/next", params={
                "level": 2,
                "after": "2-2",
            }).json()["id"],
            "2-3",
        )
        self.assertEqual(
            client.get("/api/mathfacts/next", params={
                "level": 2,
                "after": "2-8",
            }).json()["id"],
            "2-2",
        )
        self.assertEqual(
            client.get("/api/mathfacts/next", params={
                "level": 5,
                "after": "5-5",
            }).json()["id"],
            "5-5",
        )

    def test_frontend_and_unknown_fact(self):
        page = client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("串珠算术", page.text)
        self.assertIn("组合组", page.text)
        self.assertIn(">下一题</button>", page.text)
        script = client.get("/static/app.js").text
        self.assertIn("API + '/next?level='", script)
        self.assertEqual(client.get("/api/mathfacts/puzzles/6-6").status_code, 404)


if __name__ == "__main__":
    unittest.main()
