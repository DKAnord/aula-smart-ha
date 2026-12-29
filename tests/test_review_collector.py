"""Regression tests for collector timetable merging and engine field bounds."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import test_aula_smart as stubs


class CollectorReviewTests(IsolatedAsyncioTestCase):
    def test_adjacent_lessons_with_distinct_notes_stay_separate(self):
        stubs._install_ha_stubs()
        mod = stubs._load_submodule("aula_collector")
        first = {"subject": "Idræt", "start": "08:00", "end": "08:45", "note": "Aflyst"}
        second = {"subject": "Idræt", "start": "08:45", "end": "09:30", "note": "Hal 1"}
        self.assertEqual(mod._consolidate_day_lessons([first, second]), [first, second])
        no_note = {"subject": "Idræt", "start": "08:45", "end": "09:30", "note": None}
        self.assertEqual(len(mod._consolidate_day_lessons([first, no_note])), 2)
        self.assertEqual(len(mod._consolidate_day_lessons([{**first, "note": "Hal 1"}, no_note])), 1)
        merged = mod._consolidate_day_lessons([{**first, "note": "Hal 1"}, second])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["start"], "08:00")
        self.assertEqual(merged[0]["end"], "09:30")
        self.assertEqual(merged[0]["note"], "Hal 1")

    async def test_oversized_post_and_message_titles_are_bounded_without_loss(self):
        stubs._install_ha_stubs()
        mod = stubs._load_submodule("aula_collector")
        title_256 = "A" * 256
        title_257 = "B" * 256 + "<"
        pub_long = "2026-12-01T10:00:00+01:00" + ("0" * 300)
        id_long = "id-" + ("9" * 300)

        async def fake_call(_domain, _service, data, **_kwargs):
            uri = data["uri"]
            if "profiles.getProfilesByLogin" in uri:
                return {"data": {"profiles": [{"institutionProfiles": [{"id": 1}]}]}}
            if "posts.getAllPosts" in uri:
                return {
                    "data": {
                        "posts": [
                            {"id": "p1", "title": title_256, "content": {"html": "<p>ok</p>"}},
                            {"id": id_long, "publishAt": pub_long, "title": title_257, "content": {"html": "<p>body</p>"}},
                        ]
                    }
                }
            if "messaging.getThreads" in uri:
                return {
                    "data": {
                        "threads": [
                            {"id": "t1", "subject": title_256, "latestMessage": {"text": {"html": "<p>ok</p>"}}},
                            {"id": id_long, "startedTime": pub_long, "subject": title_257, "latestMessage": {"text": {"html": "<p>body</p>"}}},
                        ]
                    }
                }
            return {}

        hass = SimpleNamespace(
            data={},
            services=SimpleNamespace(has_service=lambda *_: True, async_call=AsyncMock(side_effect=fake_call)),
        )
        posts = await mod._async_fetch_aula_posts_readonly(hass)
        self.assertEqual(posts[0]["title"], title_256)
        self.assertEqual(posts[0]["html"], "<p>ok</p>")
        self.assertEqual(len(posts[1]["title"]), 256)
        self.assertEqual(len(posts[1]["id"]), 256)
        self.assertEqual(len(posts[1]["publishedAt"]), 256)
        self.assertIn("<p>" + ("B" * 256) + "&lt;</p>", posts[1]["html"])
        self.assertIn("<p>body</p>", posts[1]["html"])

        msgs = await mod._async_fetch_aula_messages_readonly(hass)
        self.assertEqual(msgs[0]["title"], title_256)
        self.assertEqual(msgs[0]["html"], "<p>ok</p>")
        self.assertEqual(len(msgs[1]["title"]), 256)
        self.assertEqual(len(msgs[1]["id"]), 256)
        self.assertEqual(len(msgs[1]["publishedAt"]), 256)
        self.assertIn("<p>" + ("B" * 256) + "&lt;</p>", msgs[1]["html"])
        self.assertIn("<p>body</p>", msgs[1]["html"])
