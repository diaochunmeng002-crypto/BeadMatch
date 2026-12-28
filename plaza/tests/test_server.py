"""广场的访问清单：接口能查、页面能开、首页有入口。"""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from plaza import history
from plaza.server import app


class HistoryPageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = Path(__file__).resolve().parent / ".tmp_history_server.db"
        self.difficulty_config = (
            Path(__file__).resolve().parent / ".tmp_difficulty_settings_server.json"
        )
        self._remove()
        os.environ["BEADMATCH_HISTORY_DB"] = str(self.db)
        os.environ["BEADMATCH_DIFFICULTY_SETTINGS"] = str(self.difficulty_config)
        os.environ.pop("BEADMATCH_HISTORY", None)      # 强制打开，别被别的测试的 off 影响
        self.client = TestClient(app)

    def tearDown(self) -> None:
        os.environ.pop("BEADMATCH_HISTORY_DB", None)
        os.environ.pop("BEADMATCH_DIFFICULTY_SETTINGS", None)
        os.environ.pop("BEADMATCH_HISTORY", None)
        self._remove()

    def _remove(self) -> None:
        for suffix in ("", "-wal", "-shm"):
            path = Path(str(self.db) + suffix)
            if path.exists():
                path.unlink()
        if self.difficulty_config.exists():
            self.difficulty_config.unlink()

    def test_api_is_newest_first(self) -> None:
        history.record(game="calc", puzzle_id="old", level=1,
                       ts=datetime(2026, 9, 20, 1, 0, tzinfo=timezone.utc))
        history.record(game="logic", puzzle_id="new", level=2,
                       ts=datetime(2026, 9, 20, 2, 0, tzinfo=timezone.utc))

        data = self.client.get("/api/history", params={"limit": 200}).json()
        self.assertEqual(data["count"], 2)
        self.assertEqual([e["puzzle_id"] for e in data["events"]], ["new", "old"])
        self.assertEqual(data["events"][0]["game"], "logic")
        self.assertEqual(data["events"][0]["level"], 2)

    def test_api_honours_limit(self) -> None:
        for i in range(5):
            history.record(game="calc", puzzle_id="card-%d" % i)
        data = self.client.get("/api/history?limit=2").json()
        self.assertEqual(data["count"], 2)

    def test_game_endpoints_write_history(self) -> None:
        got = self.client.get("/api/games/calc/random", params={"level": 1})
        self.assertEqual(got.status_code, 200)
        card = got.json()

        rows = history.query(game="calc")
        self.assertEqual([e["source"] for e in rows], ["random"])
        self.assertEqual(rows[0]["puzzle_id"], card["id"])
        self.assertEqual(rows[0]["level"], 1)

        self.client.get("/api/games/calc/puzzles/%s" % card["id"])
        self.assertEqual([e["source"] for e in history.query(game="calc")], ["by_id", "random"])

    def test_kill_switch_stops_automatic_recording(self) -> None:
        os.environ["BEADMATCH_HISTORY"] = "off"
        try:
            self.client.get("/api/games/calc/random", params={"level": 1})
        finally:
            os.environ.pop("BEADMATCH_HISTORY", None)
        self.assertEqual(history.query(game="calc"), [])

    def test_history_page_and_home_link(self) -> None:
        page = self.client.get("/history")
        self.assertEqual(page.status_code, 200)
        self.assertIn("玩过什么", page.text)        # 页面上那行标题（原来写的是"访问清单"）
        self.assertIn('<nav class="home-tools" aria-label="历史页导航">', page.text)
        self.assertIn('<a class="home-action" href="/stars">', page.text)
        self.assertIn('<a class="home-action" href="/">← 游戏广场</a>', page.text)

        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn('href="/history"', home.text)
        self.assertIn('<a class="home-action" href="/history">历史</a>', home.text)
        self.assertIn('<a class="home-action" href="/difficulties">难度管理</a>', home.text)
        self.assertIn("github.com/diaochunmeng002-crypto/BeadMatch", home.text)

    def test_difficulty_page_lists_levels_from_each_game(self) -> None:
        """管理页数据动态来自每个游戏现有的 /levels，不维护第二份难度名单。"""
        games = self.client.get("/api/games").json()["games"]
        settings = self.client.get("/api/difficulty-settings")
        self.assertEqual(settings.status_code, 200)
        payload = settings.json()
        self.assertEqual(payload["count"], len(games))
        self.assertEqual(
            [row["id"] for row in payload["games"]],
            [row["id"] for row in games],
        )
        for listed, game in zip(payload["games"], games):
            expected = [row["level"] for row in game["levels"]]
            actual = [row["level"] for row in listed["levels"]]
            self.assertEqual(actual, expected, game["id"])
            self.assertTrue(all(row["enabled"] for row in listed["levels"]), game["id"])
            for level in listed["levels"]:
                self.assertEqual(
                    level["url"],
                    "/games/%s/?level=%d" % (game["id"], level["level"]),
                )

        page = self.client.get("/difficulties")
        self.assertEqual(page.status_code, 200)
        self.assertIn("难度管理", page.text)
        self.assertIn("/api/difficulty-settings", page.text)
        self.assertIn("method: 'PUT'", page.text)
        self.assertIn("switch-track", page.text)
        self.assertIn("grid-template-columns:repeat(4,minmax(0,1fr))", page.text)
        self.assertIn("queueSave();", page.text)
        self.assertNotIn('<button id="save"', page.text)
        self.assertIn("name.href = level.url", page.text)
        self.assertIn("titleLink.href = game.url", page.text)
        self.assertIn("const item = document.createElement('div')", page.text)

    def test_calc_levels_have_names_in_api_and_picker(self) -> None:
        """串珠数感每级都带固定标题，下拉框和当前卡片共用同一名字。"""
        data = self.client.get("/api/games/calc/levels").json()
        self.assertEqual(
            [row["name"] for row in data["levels"]],
            ["数一数", "一样多", "比多少", "合起来", "拿走一些", "补到目标",
             "拆成两组", "缺一个数", "连续与多组", "拆法找全", "凑数组合",
             "带条件找全"],
        )
        card = self.client.get("/api/games/calc/random", params={"level": 9}).json()
        self.assertEqual(card["level"], 9)
        self.assertEqual(card["level_name"], "连续与多组")

        script = self.client.get("/games/calc/static/app.js").text
        self.assertIn("${level} 级 · ${name || '未命名'}（${count} 张）", script)
        self.assertIn("p.level_name", script)

    def test_difficulty_settings_are_saved_and_loaded_by_game_pages(self) -> None:
        saved = self.client.put("/api/difficulty-settings",
                                json={"hidden": {"beadsort": [1, 2]}})
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(self.difficulty_config.is_file())

        listed = self.client.get("/api/difficulty-settings").json()
        beadsort = next(row for row in listed["games"] if row["id"] == "beadsort")
        states = {row["level"]: row["enabled"] for row in beadsort["levels"]}
        self.assertEqual(
            states,
            {level: level not in {1, 2} for level in states},
        )

        # 新请求模拟下次打开游戏：页面拿到本地配置，在读取 /levels 后过滤菜单。
        page = self.client.get("/games/beadsort/")
        self.assertIn("window.PLAZA_HIDDEN_LEVELS=[1, 2]", page.text)
        self.assertIn("new URLSearchParams(window.location.search).get('level')", page.text)
        self.assertIn("visible.unshift(visible.splice(target, 1)[0])", page.text)
        self.assertIn("var visible = data.levels.filter", page.text)
        self.assertIn("/levels(?:", page.text)

    def test_difficulty_settings_reject_invalid_changes(self) -> None:
        games = self.client.get("/api/difficulty-settings").json()["games"]
        beadsort = next(row for row in games if row["id"] == "beadsort")
        all_beadsort = [row["level"] for row in beadsort["levels"]]
        self.assertTrue(all_beadsort)

        no_level = self.client.put("/api/difficulty-settings",
                                   json={"hidden": {"beadsort": all_beadsort}})
        self.assertEqual(no_level.status_code, 400)
        self.assertIn("至少要保留一个难度", no_level.json()["detail"])

        bad_level = self.client.put("/api/difficulty-settings",
                                    json={"hidden": {"beadsort": [999]}})
        self.assertEqual(bad_level.status_code, 400)

        bad_game = self.client.put("/api/difficulty-settings",
                                   json={"hidden": {"not-a-game": [1]}})
        self.assertEqual(bad_game.status_code, 400)

    def test_home_shows_only_the_total(self) -> None:
        """首页每张卡片只报总数（"共 N 题"），不铺每级多少题。"""
        home = self.client.get("/").text
        self.assertIn("共 ", home)
        self.assertNotIn("1 级（", home)            # 等级明细只在游戏页的难度下拉里

    def test_math_modules_are_renamed_and_ordered_before_logic(self) -> None:
        """串珠系列沿用原 ID，并在首页和导航里排在推理之前。"""
        home = self.client.get("/").text
        self.assertIn('<span class="name">串珠数感</span>', home)
        self.assertIn('<span class="name">串珠算术</span>', home)
        self.assertIn('<span class="name">串珠实验室</span>', home)
        self.assertNotIn('<span class="name">计算</span>', home)
        self.assertNotIn('<span class="name">数学实验室</span>', home)
        self.assertLess(home.index('href="/games/mathfacts/"'),
                        home.index('href="/games/calc/"'))
        self.assertLess(home.index('href="/games/calc/"'),
                        home.index('href="/games/mathlab/"'))
        self.assertLess(home.index('href="/games/mathlab/"'),
                        home.index('href="/games/logic/"'))

        game = self.client.get("/games/logic/").text
        self.assertLess(game.index('href="/games/mathfacts/">串珠算术</a>'),
                        game.index('href="/games/calc/">串珠数感</a>'))
        self.assertLess(game.index('href="/games/calc/">串珠数感</a>'),
                        game.index('href="/games/mathlab/">串珠实验室</a>'))
        self.assertLess(game.index('href="/games/mathlab/">串珠实验室</a>'),
                        game.index('<span class="here">推理</span>'))

    def test_history_page_link_points_at_the_puzzle(self) -> None:
        """「打开」得带上题目 id（/games/<游戏>/?p=<id>）—— 光回游戏首页就开成随机一道了。"""
        page = self.client.get("/history").text
        self.assertIn("'/games/' + encodeURIComponent(ev.game) + '/'", page)
        self.assertIn("'?p=' + encodeURIComponent(ev.puzzle_id)", page)

    def test_history_page_shows_the_author_and_the_method(self) -> None:
        """「出题者」那栏要 **created_by + generator** 两个都显示。

        只看 created_by 会以为出题方式只有一种 —— 竞技串珠库里每一道都是
        ``beadsort``，可它们混着 sampler / layershuffle / kociemba / walk 四种
        方法出的，低级和高级还不是同一批；那层信息只在 generator 里。
        """
        history.record_served(game="beadsort",
                              payload={"id": "p1", "level": 1, "created_by": "beadsort",
                                       "generator": "sampler@1"})
        history.record_served(game="beadsort",
                              payload={"id": "p2", "level": 22, "created_by": "beadsort",
                                       "generator": "layershuffle@1"})

        events = self.client.get("/api/history").json()["events"]   # 新的在最前面
        self.assertEqual(events[0]["detail"]["generator"], "layershuffle@1")
        self.assertEqual(events[1]["detail"]["generator"], "sampler@1")

        page = self.client.get("/history").text
        self.assertIn("出题者", page)                  # 表头那一栏
        self.assertIn("ev.detail.created_by", page)    # 前端照着它渲染「谁出的」
        self.assertIn("ev.detail.generator", page)     # 还有「用哪套算法」
        # 算法名尾上的版本号**不显示**（sampler@1 → sampler）：@1 是给自己排错用的，
        # 摆在页面上只是噪音，要看就鼠标停一下（提示里给完整的）
        self.assertIn("full.split('@')[0]", page)

    def test_history_page_literal_keeps_its_backslashes(self) -> None:
        """页面那段 HTML 是**普通**三引号字符串：反斜杠必须成对写。

        2026-10-16 踩过 —— 给 tooltip 写「反斜杠 + n」（想让 JS 见到转义）时，Python
        先把它吃成一个**真换行**，于是那个 JS 字符串从中间被劈开、整段内联脚本报废：
        `load(false)` 根本不会跑，页面永远停在「读取中…」。所以这条盯着页面字面量里
        反斜杠的总数必须是偶数（成对的）。
        """
        path = Path(__file__).resolve().parent.parent / "server.py"
        src = path.read_text(encoding="utf-8")
        start = src.index('_HISTORY_PAGE = """') + len('_HISTORY_PAGE = """')
        body = src[start:src.index('"""', start)]
        self.assertIn("</html>", body)            # 切出来的确实是那一整段页面
        self.assertEqual(body.count("\\") % 2, 0,
                         "页面字面量里有落单的反斜杠 —— Python 会把它吃掉，"
                         "JS 那边就是一段断掉的字符串。要写换行请用「反斜杠 + n」两个字符")

    def test_clear_endpoint_wipes_the_history(self) -> None:
        """「清空」按钮走的就是这条接口：清完一条不剩，还报一句清掉了几条。"""
        history.record_served(game="beadsort", payload={"id": "p1", "level": 1})
        history.record_served(game="beadsort", payload={"id": "p2", "level": 2})
        self.assertEqual(self.client.get("/api/history").json()["count"], 2)

        got = self.client.post("/api/history/clear")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json(), {"ok": True, "deleted": 2})
        self.assertEqual(self.client.get("/api/history").json()["count"], 0)
        self.assertEqual(history.query(game="beadsort"), [])

        page = self.client.get("/history").text
        self.assertIn('id="clear"', page)              # 按钮在
        self.assertIn("/api/history/clear", page)      # 前端打的是这条接口
        self.assertIn("已清空", page)                   # 清完在状态行报一句

    def test_star_api_toggles_one_puzzle(self) -> None:
        """收藏接口：POST /api/star 幂等，GET /api/stars 列出来、能筛。"""
        body = {"game": "logic", "puzzle_id": "p1", "level": 5}
        first = self.client.post("/api/star", json=body)
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.json()["starred"])

        self.client.post("/api/star", json=body)      # 再收一次：不该多一条
        data = self.client.get("/api/stars").json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["stars"][0]["level"], 5)
        self.assertEqual(self.client.get("/api/stars", params={"game": "calc"}).json()["count"], 0)

        off = self.client.post("/api/star",
                               json={"game": "logic", "puzzle_id": "p1", "starred": False})
        self.assertEqual(off.status_code, 200)
        self.assertFalse(off.json()["starred"])
        self.assertEqual(self.client.get("/api/stars").json()["count"], 0)

    def test_star_api_rejects_bad_input(self) -> None:
        self.assertEqual(self.client.post("/api/star", json={"game": "nope", "puzzle_id": "p1"})
                         .status_code, 400)
        self.assertEqual(self.client.post("/api/star", json={"game": "logic", "puzzle_id": "  "})
                         .status_code, 400)

    def test_game_page_gets_the_star_widget(self) -> None:
        """每个游戏页面都由广场注入收藏星标；游戏侧只要上报"现在是哪一道"。"""
        page = self.client.get("/games/logic/").text
        self.assertIn('id="plaza-star"', page)       # 星标按钮
        self.assertIn("plaza-star", page)
        self.assertIn('class="glyph"', page)         # ☆ / ★ 单独一个 span，好上色
        self.assertIn('class="star-label"', page)    # 别用游戏的 .label，免得样式串台
        self.assertIn("flex-direction:row;align-items:center", page)
        self.assertIn("gap:4px", page)               # 星形和文字之间留空格
        self.assertIn("plazaSetPuzzle", page)        # 游戏页面调它上报当前题
        self.assertIn("/api/star", page)             # 点了打这条接口
        self.assertIn("/api/stars", page)            # 初始状态读这条

    def test_stars_page_and_home_link(self) -> None:
        """收藏页：布局照历史页；首页副标题有「收藏 →」入口。"""
        page = self.client.get("/stars")
        self.assertEqual(page.status_code, 200)
        self.assertIn("我收藏的题", page.text)
        self.assertIn('<nav class="home-tools" aria-label="收藏页导航">', page.text)
        self.assertIn('<a class="home-action" href="/history">历史</a>', page.text)
        self.assertIn('<a class="home-action" href="/">← 游戏广场</a>', page.text)
        self.assertIn("/api/stars", page.text)      # 页面读收藏列表
        self.assertIn("/api/star", page.text)       # 点星取消收藏
        self.assertIn("/games/", page.text)         # 「打开」还是深链接

        home = self.client.get("/").text
        self.assertIn('href="/stars"', home)
        self.assertIn("收藏", home)

    def test_extras_menu_is_a_light_top_right_entry(self) -> None:
        """首页只留历史与收藏；游戏页仍有其他入口，收藏留在最右边。"""
        home = self.client.get("/").text
        self.assertIn('class="home-tools"', home)
        self.assertNotIn('class="plaza-extra-toggle"', home)
        self.assertNotIn(">加餐<", home)
        self.assertLess(home.index('href="/history">历史</a>'),
                        home.index('href="/stars"'))
        for extra_id, name in (("slingshot", "弹弓"), ("pitchpot", "投壶"),
                               ("pickleball", "匹克球"), ("boardfeather", "板羽球"),
                               ("bouncyball", "弹弹球"),
                               ("tabletennis", "乒乓球"),
                               ("badminton", "羽毛球")):
            self.assertIn('href="/extras/%s"' % extra_id, home)
        self.assertIn('href="/extras/kendama"', home)
        self.assertIn('class="extra-games"', home)
        self.assertLess(home.index('href="/games/beadprob/"'),
                        home.index('class="extra-games"'))
        self.assertIn("照着动作卡练接球、平衡和进阶招式。", home)
        self.assertIn("从托球走动、接抛练到双拍、对墙和两人连续对打。", home)
        self.assertIn("从握拍托羽、原地上挑和落地停拍，再练对墙轻推、低手发球与合作对拍。", home)
        self.assertIn("单人用手、球拍和脚玩彩球，也能两人抛接、拍打和踢传。", home)
        self.assertIn("无台也能练球感与对墙，有台再练发球、落点和正反手。", home)
        self.assertIn("让羽球停稳、向上挑高，再练发球和连续来回。", home)
        self.assertEqual(home.count("共 5 级"), 2)
        self.assertEqual(home.count("共 6 级"), 1)
        self.assertEqual(home.count("共 11 级"), 1)
        self.assertEqual(home.count("共 21 级"), 1)
        self.assertEqual(home.count("共 22 级"), 1)
        self.assertEqual(home.count("共 7 级"), 1)
        self.assertEqual(home.count("共 2 级"), 1)

        game = self.client.get("/games/logic/").text
        self.assertIn('class="plaza-tools"', game)
        self.assertNotIn(">加餐<", game)
        self.assertLess(game.index('class="plaza-extra"'), game.index('class="plaza-tools"'))
        self.assertLess(game.index('class="plaza-tools"'), game.index('id="plaza-star"'))
        self.assertIn("flex-wrap:nowrap", game)
        self.assertIn("DOMContentLoaded", game)
        self.assertIn("background:var(--panel,var(--card,var(--bg,#fff)))", game)
        self.assertIn('href="/extras/kendama">剑玉</a>', game)
        for extra_id, name in (("slingshot", "弹弓"), ("pitchpot", "投壶"),
                               ("pickleball", "匹克球"), ("boardfeather", "板羽球"),
                               ("bouncyball", "弹弹球"),
                               ("tabletennis", "乒乓球"),
                               ("badminton", "羽毛球")):
            self.assertIn('href="/extras/%s">%s</a>' % (extra_id, name), game)

    def test_kendama_has_five_ordered_challenges(self) -> None:
        """剑玉按实际可区分的动作做 5 级；用普通游戏页的版式，没有换一题。"""
        page = self.client.get("/extras/kendama")
        self.assertEqual(page.status_code, 200)
        self.assertIn("剑玉", page.text)
        self.assertEqual(page.text.count("<option value="), 5)
        for name in ("侧皿平衡", "底皿平衡", "剑尖平衡", "抛上侧皿", "抛上剑尖"):
            self.assertIn(name, page.text)
        self.assertIn('class="plaza-nav"', page.text)
        self.assertIn('<span class="here" aria-current="page">剑玉</span>', page.text)
        self.assertIn("怎么玩", page.text)
        self.assertIn("过关", page.text)
        self.assertIn("开始前", page.text)
        self.assertNotIn("换一题", page.text)
        self.assertIn('id="plaza-star"', page.text)
        self.assertIn("plazaSetPuzzle", page.text)
        self.assertIn("/api/extras/kendama/view", page.text)
        self.assertIn("recordView(panel)", page.text)

        missing = self.client.get("/extras/not-found")
        self.assertEqual(missing.status_code, 404)

    def test_extra_view_is_recorded_and_opens_the_same_level(self) -> None:
        """打开物理玩法也进历史；历史页打开时回到同一玩具和级别。"""
        got = self.client.post("/api/extras/kendama/view", json={"level": 3})
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json()["puzzle_id"], "剑尖平衡")

        rows = history.query(game="kendama")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["puzzle_id"], "剑尖平衡")
        self.assertEqual(rows[0]["level"], 3)
        self.assertEqual(rows[0]["source"], "extra")
        self.assertEqual(rows[0]["detail"]["created_by"], "其他玩法")

        page = self.client.get("/history").text
        self.assertIn('"kendama": "/extras/kendama"', page)
        self.assertIn("const EXTRA_LINKS =", page)
        self.assertIn("extraUrl + '?level='", page)
        self.assertEqual(
            self.client.post("/api/extras/kendama/view", json={"level": 6}).status_code,
            400,
        )

    def test_other_physical_play_pages_and_their_stars(self) -> None:
        """实体玩法按各自的级数显示，并能收藏当前级别。"""
        for extra_id, name, count in (
            ("slingshot", "儿童弹弓", 2),
            ("pitchpot", "投壶", 5),
            ("pickleball", "匹克球", 21),
            ("boardfeather", "板羽球", 6),
            ("bouncyball", "弹弹球", 11),
            ("tabletennis", "乒乓球", 22),
            ("badminton", "羽毛球", 7),
        ):
            page = self.client.get("/extras/%s" % extra_id)
            self.assertEqual(page.status_code, 200, extra_id)
            self.assertIn(name, page.text)
            self.assertEqual(page.text.count("<option value="), count, extra_id)
            self.assertIn('id="plaza-star"', page.text, extra_id)
            self.assertIn("GAME_ID = %s" % ('"' + extra_id + '"'), page.text)
            if extra_id not in {"pickleball", "boardfeather", "bouncyball", "tabletennis"}:
                self.assertNotIn("<optgroup", page.text, extra_id)

    def test_bouncyball_covers_solo_paddle_foot_and_partner_play(self) -> None:
        """弹弹球围绕柔软的橡胶丝彩球安排单人、双人手脚拍玩法，不设结束条件。"""
        page = self.client.get("/extras/bouncyball")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.text.count("<option value="), 11)
        self.assertEqual(page.text.count("<optgroup label="), 4)
        for group in ("手玩彩球", "拍打彩球", "脚玩彩球", "双人合作"):
            self.assertIn('<optgroup label="%s">' % group, page.text)
        for text in (
            "把彩球轻轻向上抛，再用双手接住",
            "让彩球在两只手之间来回",
            "用拍面把彩球轻轻弹起来",
            "左右手各拿一只拍，让彩球在拍面之间来回",
            "用拍子两面轮流轻弹彩球",
            "用脚背把彩球轻轻踢起来",
            "左右脚轮流把彩球踢起，再用手接住",
            "两个人坐在椅子上，把彩球轻轻抛来抛去",
            "两个人用双手把彩球送来送去",
            "两个人用拍子轻轻互相送球",
            "用手抛、用脚踢、再用手接",
        ):
            self.assertIn(text, page.text)
        self.assertNotIn("板拍", page.text)
        self.assertNotIn('<div class="pass">', page.text)

    def test_board_feather_uses_six_basic_skill_levels(self) -> None:
        """板羽球只保留六个基础动作，不加入闯关道具和成功次数条件。"""
        page = self.client.get("/extras/boardfeather")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.text.count("<option value="), 6)
        self.assertEqual(page.text.count("<optgroup label="), 3)
        for group in ("基础控拍", "单人练习", "隔网基础"):
            self.assertIn('<optgroup label="%s">' % group, page.text)
        for text in (
            "认识球拍，让羽球停稳",
            "从下往上把羽球挑起来",
            "等羽球落地弹起，再把它停在拍面上",
            "用短动作把羽球送回墙面",
            "把羽球从下往上送过网",
            "两个人轻轻把羽球送回来",
        ):
            self.assertIn(text, page.text)
        for playful_text in ("宝箱", "口令卡", "藏宝图", "藏宝区", "棋子"):
            self.assertNotIn(playful_text, page.text)
        self.assertNotIn('<div class="pass">', page.text)

    def test_pickleball_levels_progress_from_floor_to_partner_rally(self) -> None:
        """匹克球把拖球、落地球感、单双拍控球、对墙和合作对打串成渐进阶梯。"""
        page = self.client.get("/extras/pickleball")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.text.count("<option value="), 21)
        self.assertEqual(page.text.count("<optgroup label="), 5)
        self.assertEqual(page.text.count("</optgroup>"), 5)
        for group in ("球感入门", "接球与缓冲", "颠球变化",
                      "进阶控球与对墙", "对打与应用"):
            self.assertIn('<optgroup label="%s">' % group, page.text)
        self.assertIn("球感入门 · 第 1 级 · 托球站稳", page.text)
        self.assertIn("对打与应用 · 第 21 级 · 落点控制", page.text)
        for text in (
            "托球站稳",
            "用球拍拖着球走",
            "控制球绕过障碍物",
            "等球落地，再用手接住",
            "听方向口令接球",
            "用拍面接球并停稳",
            "让球沿拍面滚到手里",
            "落地拍起，再用手接住",
            "球落地一次后接稳",
            "自己连续一弹一托",
            "用球拍连续颠球",
            "一次低颠，一次高颠",
            "用球拍正反面轮流颠球",
            "边走边颠，听口令停住",
            "落地后向前上方挑球",
            "两只球拍轮流颠球",
            "对墙击打落地球",
            "对墙连续不落地击打",
            "两个人轮流一弹一托",
            "两人不落地连续对打",
            "落点控制",
        ):
            self.assertIn(text, page.text)
        self.assertNotIn(">过关<", page.text)
        self.assertNotIn('<div class="pass">', page.text)

    def test_table_tennis_groups_mix_floor_and_table_practice(self) -> None:
        """乒乓球按难度分组，同组里同时容纳无台基础和有台练习。"""
        page = self.client.get("/extras/tabletennis")
        self.assertEqual(page.status_code, 200)
        self.assertIn("乒乓球", page.text)
        self.assertEqual(page.text.count("<option value="), 22)
        self.assertEqual(page.text.count("<optgroup label="), 5)
        self.assertEqual(page.text.count("</optgroup>"), 5)
        for group in ("球感入门", "接球与缓冲", "过网基础",
                      "落点与正反手", "对打应用"):
            self.assertIn('<optgroup label="%s">' % group, page.text)
        self.assertIn("球感入门 · 无台 · 第 1 级 · 拍面停球", page.text)
        self.assertIn("球感入门 · 有台 · 第 5 级 · 台面滚球", page.text)
        self.assertIn("过网基础 · 无台 · 第 10 级 · 对墙不落地", page.text)
        self.assertIn("对打应用 · 无台 · 第 20 级 · 空中对托", page.text)
        self.assertNotIn(">过关<", page.text)
        for text in (
            "让小球安静地停在球拍上",
            "让小球连续轻弹",
            "一次低颠，一次高颠",
            "用球拍正反面轮流颠球",
            "用拍面带着球沿台面滚",
            "听方向口令接球",
            "用拍面接球并停稳",
            "球落地一次后接稳",
            "打墙后接住回来那一下",
            "球不落地连续轻打墙面",
            "球在己方台面弹起后接稳",
            "让球先落在自己半台",
            "轻轻把球送过网",
            "让发球先落在自己台面",
            "把球送到左边或右边",
            "一次近网，一次靠后",
            "在身体右侧轻推来球",
            "在身体前方轻推来球",
            "左右来球轮流用正反手",
            "两人不落地轻托小球",
            "两个人在球台上来回",
            "听口令把球送到指定区域",
            "第一落点",
            "对面半台",
            "左右落点",
            "长短落点",
        ):
            self.assertIn(text, page.text)

    def test_badminton_uses_shuttle_and_net_specific_levels(self) -> None:
        """羽毛球从不会弹跳的羽球开始，再到低手发球、落点和合作高球。"""
        page = self.client.get("/extras/badminton")
        self.assertEqual(page.status_code, 200)
        self.assertIn("羽毛球", page.text)
        self.assertEqual(page.text.count("<option value="), 7)
        for text in (
            "让羽球稳稳停在拍面上",
            "从下往上轻轻挑",
            "自己把羽球连续挑起来",
            "一次挑低，一次挑高",
            "从下面把羽球送过网",
            "把羽球送到近网或靠后",
            "两个人把羽球挑回来",
            "羽毛球不会像小球那样弹跳",
            "合作高球",
        ):
            self.assertIn(text, page.text)

    def test_slingshot_has_two_summarised_levels(self) -> None:
        """原来的五步动作归纳为基础训练，靶场单独作为第二级。"""
        page = self.client.get("/extras/slingshot")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.text.count("<option value="), 2)
        self.assertIn("1 级（基础训练）", page.text)
        self.assertIn("2 级（百变靶场）", page.text)
        for text in ("空拉瞄准", "近距大靶", "连续命中",
                     "一根主绳", "5 米以上", "8 毫米的尼龙编织绳",
                     "每隔 25～30 厘米系一根", "垂绳末端绑长尾夹",
                     "纸：旧卷子", "纸板：", "易拉罐：",
                     "泡沫：", "气球：", "毛毡："):
            self.assertIn(text, page.text)
        second = page.text.split('data-level-number="2"', 1)[1].split("</article>", 1)[0]
        self.assertNotIn("<h3>", second)
        self.assertIn('<p class="goal">用一根主绳', second)
        self.assertLess(second.index("用一根主绳"), second.index("<br>主绳：5 米以上"))
        self.assertLess(second.index("主绳：5 米以上"), second.index("<br>垂绳：用"))
        self.assertLess(second.index("垂绳：用"), second.index("<br>夹子：垂绳末端"))
        self.assertIn('<ul class="steps plain-steps">', second)
        self.assertNotIn('<ol class="steps">', second)
        self.assertNotIn('id="target-rack"', page.text)

        opened = self.client.post("/api/extras/slingshot/view", json={"level": 2})
        self.assertEqual(opened.status_code, 200)
        self.assertEqual(opened.json()["puzzle_id"], "百变靶场")

        starred = self.client.post("/api/star", json={
            "game": "kendama", "puzzle_id": "侧皿平衡", "level": 1,
        })
        self.assertEqual(starred.status_code, 200)
        self.assertEqual(starred.json()["game"], "kendama")
        listed = self.client.get("/api/stars", params={"game": "kendama"}).json()
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["stars"][0]["puzzle_id"], "侧皿平衡")

        stars = self.client.get("/stars").text
        self.assertIn('"kendama": "/extras/kendama"', stars)
        self.assertIn("const EXTRA_LINKS =", stars)
        self.assertIn("extraUrl + '?level='", stars)

    def test_every_game_can_serve_a_puzzle_by_id(self) -> None:
        """深链接靠的是各游戏的 `/puzzles/{id}` —— 所有题库非空的游戏都得能按 id 取题。"""
        games = self.client.get("/api/games").json()["games"]
        self.assertTrue(games)
        for game in games:
            levels = [row["level"] for row in (game.get("levels") or [])]
            if not levels:
                continue                                  # 题库是空的：没得取，跳过
            got = self.client.get("/api/games/%s/random" % game["id"],
                                  params={"level": levels[0]})
            self.assertEqual(got.status_code, 200, game["id"])
            picked = got.json()
            again = self.client.get("/api/games/%s/puzzles/%s" % (game["id"], picked["id"]))
            self.assertEqual(again.status_code, 200, game["id"])
            self.assertEqual(again.json()["id"], picked["id"], game["id"])
            self.assertEqual(again.json()["level"], picked["level"], game["id"])

    def test_beadcipher_is_served_by_the_plaza(self) -> None:
        """新游戏要自动进首页，题目页要挂上广场接口前缀和收藏星标。"""
        games = self.client.get("/api/games").json()["games"]
        game = next((row for row in games if row["id"] == "beadcipher"), None)
        self.assertIsNotNone(game)
        self.assertEqual(game["name"], "彩珠密令")
        self.assertEqual(game["total"], 21)

        page = self.client.get("/games/beadcipher/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("彩珠密令", page.text)
        self.assertIn('window.API_BASE="/api/games/beadcipher"', page.text)
        self.assertIn('id="plaza-star"', page.text)

        js = self.client.get("/games/beadcipher/static/app.js")
        self.assertEqual(js.status_code, 200)
        self.assertIn("__beadcipher_loaded", js.text)

    def test_beadprob_is_served_by_the_plaza_and_stays_last(self) -> None:
        """彩珠机会屋能进广场，并且排在所有游戏最后。"""
        games = self.client.get("/api/games").json()["games"]
        game = next((row for row in games if row["id"] == "beadprob"), None)
        self.assertIsNotNone(game)
        self.assertEqual(game["name"], "彩珠机会屋")
        self.assertEqual(game["total"], 200)
        self.assertEqual(games[-1]["id"], "beadprob")

        page = self.client.get("/games/beadprob/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("彩珠机会屋", page.text)
        self.assertIn('window.API_BASE="/api/games/beadprob"', page.text)
        self.assertIn('id="plaza-star"', page.text)

        js = self.client.get("/games/beadprob/static/app.js")
        self.assertEqual(js.status_code, 200)
        self.assertIn("__beadprob_loaded", js.text)

    def test_game_url_without_slash_keeps_the_query(self) -> None:
        """/games/<游戏>?p=<id>（少个斜杠）跳过去时，题目 id 不能丢。"""
        got = self.client.get("/games/logic", params={"p": "X"}, follow_redirects=False)
        self.assertEqual(got.status_code, 307)
        self.assertTrue(got.headers["location"].endswith("/games/logic/?p=X"), got.headers)

    def test_frontend_says_no_cache(self) -> None:
        """前端资源要带 `Cache-Control: no-cache`。

        不发这个头，浏览器就按"启发式缓存"把 app.js 存上好几天（问都不问）：
        改了前端、刷新页面还是旧代码 —— 2026-10-16 就是这么被坑的（历史页的
        「打开」已经带上 ?p= 了，点进去却是旧前端的行为）。
        """
        page = self.client.get("/games/beadsort/")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers.get("cache-control"), "no-cache")

        js = self.client.get("/games/beadsort/static/app.js")
        self.assertEqual(js.status_code, 200)
        self.assertEqual(js.headers.get("cache-control"), "no-cache")
        self.assertIn("WANT_ID", js.text)      # 顺手确认发出去的确实是新版前端


if __name__ == "__main__":
    unittest.main()
