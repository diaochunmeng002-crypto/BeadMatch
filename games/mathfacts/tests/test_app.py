"""串珠算术后端接口测试。"""

import os
import unittest

os.environ.setdefault("BEADMATCH_HISTORY", "off")

from fastapi.testclient import TestClient

from games.mathfacts.api import app

client = TestClient(app)


class TestMathFacts(unittest.TestCase):
    def test_levels_put_special_groups_first(self):
        body = client.get("/api/mathfacts/levels").json()
        self.assertEqual(body["total"], 26)
        self.assertEqual([row["level"] for row in body["levels"]], list(range(1, 7)))
        self.assertEqual([row["count"] for row in body["levels"]], [5, 5, 7, 5, 3, 1])
        self.assertEqual([row["name"] for row in body["levels"]],
                         ["凑10", "相同加数", "1 + x", "2 + x", "3 + x", "4 + x"])
        self.assertEqual(
            body["levels"][0]["range"],
            "1+9、2+8、3+7、4+6、5+5",
        )
        self.assertEqual(body["levels"][1]["range"], "1+1、2+2、3+3、4+4、5+5")
        self.assertEqual(body["levels"][-1]["range"], "4+5")

    def test_tens_form_the_first_level(self):
        listing = client.get("/api/mathfacts/puzzles", params={"level": 1}).json()
        self.assertEqual(
            [row["id"] for row in listing["puzzles"]],
            ["1-9", "2-8", "3-7", "4-6", "5-5"],
        )
        for row in listing["puzzles"]:
            self.assertEqual(row["level_name"], "凑10")
            self.assertEqual(row["beads"], 10)

    def test_same_addends_form_the_second_level(self):
        listing = client.get("/api/mathfacts/puzzles", params={"level": 2}).json()
        self.assertEqual(
            [row["id"] for row in listing["puzzles"]],
            ["1-1", "2-2", "3-3", "4-4", "5-5-2"],
        )
        for row in listing["puzzles"]:
            self.assertEqual(row["level_name"], "相同加数")
            self.assertEqual(row["left"], row["right"])
        self.assertEqual(client.get("/api/mathfacts/puzzles/5-5").json()["level"], 1)
        self.assertEqual(client.get("/api/mathfacts/puzzles/5-5-2").json()["level"], 2)

    def test_question_has_no_story(self):
        body = client.get("/api/mathfacts/puzzles/2-8").json()
        self.assertEqual(body["left"], 2)
        self.assertEqual(body["right"], 8)
        self.assertEqual(body["beads"], 10)
        self.assertEqual(body["answer_value"], 10)
        self.assertEqual(body["level"], 1)
        self.assertEqual(body["level_name"], "凑10")
        self.assertEqual([row["color"] for row in body["participants"]], ["R", "Y"])
        self.assertNotIn("title", body)
        self.assertNotIn("story", body)
        self.assertTrue(body["rule"].endswith("一共有几颗？"))
        self.assertIn("+", body["rule"])

        one = client.get("/api/mathfacts/puzzles/1-1").json()
        self.assertEqual(one["answer_value"], 2)
        self.assertEqual(one["rule"], "红色 1 颗 + 黄色 1 颗，一共有几颗？")

    def test_last_level_contains_the_remaining_four_plus_group(self):
        listing = client.get("/api/mathfacts/puzzles", params={"level": 6}).json()
        self.assertEqual(listing["count"], 1)
        self.assertEqual(listing["puzzles"][0]["id"], "4-5")
        picked = client.get("/api/mathfacts/random", params={"level": 6}).json()
        self.assertEqual(picked["id"], "4-5")

    def test_random_can_exclude_current_fact(self):
        first = client.get("/api/mathfacts/random", params={"level": 2}).json()
        second = client.get("/api/mathfacts/random", params={
            "level": 2,
            "exclude": first["id"],
        }).json()
        self.assertNotEqual(first["id"], second["id"])

    def test_next_follows_order_and_wraps_within_level(self):
        self.assertEqual(
            client.get("/api/mathfacts/next", params={"level": 4}).json()["id"],
            "2-3",
        )
        self.assertEqual(
            client.get("/api/mathfacts/next", params={
                "level": 4,
                "after": "2-3",
            }).json()["id"],
            "2-4",
        )
        self.assertEqual(
            client.get("/api/mathfacts/next", params={
                "level": 4,
                "after": "2-7",
            }).json()["id"],
            "2-3",
        )
        self.assertEqual(
            client.get("/api/mathfacts/next", params={
                "level": 6,
                "after": "4-5",
            }).json()["id"],
            "4-5",
        )

    def test_frontend_and_unknown_fact(self):
        page = client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("串珠算术", page.text)
        self.assertIn("难度", page.text)
        self.assertIn(">下一题</button>", page.text)
        script = client.get("/static/app.js").text
        self.assertIn("API + '/next?level='", script)
        self.assertEqual(client.get("/api/mathfacts/puzzles/6-6").status_code, 404)


if __name__ == "__main__":
    unittest.main()
