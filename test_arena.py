"""Regression checks for the existing classroom modes. No DB or external services."""
import unittest
import arena


class ArenaTests(unittest.TestCase):
    def setUp(self):
        self.room = {"teams":[{"name":"Blue","score":0},{"name":"Red","score":0}], "topic":"Dars"}
        self.source = {"categories":[{"title":"Dars","questions":[
            {"q":"2 + 3?", "options":["5","3","1","4"], "answer":"5","points":200},
            {"q":"2 + 2?", "options":["1","4","2","5"], "answer":1,"points":100}]}]}
        arena.start(self.room,"jeopardy",self.source)

    def act(self,action,**data):
        arena.apply(self.room,dict(action=action,**data))

    def test_roundtrip_and_double_answer(self):
        for mode in ("millionaire","auction","bomb","kahoot","classic_test","jeopardy"):
            self.act("set_mode",mode=mode)
            board = mode in arena.BOARD
            for i in range(2):
                if board:
                    self.act("select_jeopardy",cat_idx=0,q_idx=i)
                elif i:
                    self.act("nav_index",index=i)
                self.act("answer",choice=i)
                self.act("answer",choice=i)
                if board:
                    self.act("close_modal")
            if not board:
                self.act("finish")
            self.assertTrue(self.room["finished"])
            self.assertEqual([t["score"] for t in self.room["teams"]],[200,100])
        self.assertNotIn("used", self.source["categories"][0]["questions"][0])

    def test_oral_bomb_and_manual_credit(self):
        self.act("load_quiz_data",mode="bomb",data={"questions":[{"q":"3 + 4?", "answer":"7"}]})
        self.act("show_answer")
        self.act("award",team_idx=1)
        self.act("award",team_idx=0)
        self.act("finish")
        self.assertTrue(self.room["finished"])
        self.assertEqual([t["score"] for t in self.room["teams"]],[0,100])

    def test_invalid_upload_and_unanswered_close(self):
        with self.assertRaises(ValueError):
            self.act("load_quiz_data",mode="bomb",data={"questions":[]})
        self.act("select_jeopardy",cat_idx=0,q_idx=0)
        self.act("close_modal")
        self.assertFalse(self.room["data"]["categories"][0]["questions"][0]["used"])
        self.assertFalse(self.room["finished"])

    def test_clock_is_authoritative(self):
        from unittest.mock import patch
        with patch.object(arena, "time",return_value=100):
            self.act("load_quiz_data",mode="kahoot",data=self.source,seconds=3,teams=["A","B"])
            self.act("timeout")
            self.assertFalse(self.room["played"])
        with patch.object(arena, "time",return_value=102):
            self.act("nav_index",index=1)
            self.act("nav_index",index=0)
            self.assertEqual(self.room["active"]["deadline"],103)
        with patch.object(arena, "time",return_value=104):
            self.act("answer",choice=0)
            self.assertTrue(self.room["played"]["0"]["expired"])
            self.assertEqual(self.room["teams"][0]["score"],0)
            self.act("nav_index",index=1)
            self.assertEqual(self.room["active"]["deadline"],105)
            self.act("timeout")
            self.assertNotIn("1",self.room["played"])
        with patch.object(arena, "time",return_value=105):
            self.act("timeout")
            self.act("finish")
            self.assertTrue(self.room["finished"])

    def test_invalid_team_preserves_current_game(self):
        from copy import deepcopy
        old=deepcopy(self.room)
        with self.assertRaises(ValueError):
            self.act("load_quiz_data",data=self.source,mode="kahoot",teams=["A","a"])
        self.assertEqual(self.room,old)
