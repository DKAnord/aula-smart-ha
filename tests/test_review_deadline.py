"""Event date and response deadline serve different consumers."""

from unittest import TestCase

import test_aula_smart as stubs


class DeadlineTests(TestCase):
    def test_upcoming_deadline_for_later_event_is_urgent(self):
        stubs._install_ha_stubs()
        mod = stubs._load_submodule("ai_task_schema")
        action = {"title": "Svar", "date": "2027-01-08", "deadline": "2027-01-01"}
        shaped = mod.shape_structured_response(
            {"urgent": bool, "events": list}, actions=[action], husk=[],
            parent_tasks=[action], today_iso="2026-12-31",
        )
        self.assertIs(shaped["urgent"], True)
        self.assertEqual(shaped["events"][0]["date"], "2027-01-08")
