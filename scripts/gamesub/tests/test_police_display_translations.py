"""Presentation translations must not modify the verified police facts."""
from copy import deepcopy
import unittest

from gamesub.police_ui_metadata import native_display_translations


class PoliceDisplayTranslationsTest(unittest.TestCase):
    def test_verified_visible_values_only(self):
        def parameter(zh, en, basis="verified_original_grammar_expansion"):
            return dict(value_zh=zh, value_en=en, value_basis=basis)

        reports = [
            dict(confirmed=True, parameters=[
                parameter("某街道", "Example Street"),
                parameter("某帽子", "Hat"),
                parameter("无关", "Unrelated"),
                parameter("有争议", "First"),
                parameter("有争议", "Second"),
                parameter("未核实", "Unverified", "unverified"),
            ]),
            dict(confirmed=False, parameters=[parameter("未确认", "Unconfirmed")]),
        ]
        status = dict(location=dict(place="可能：某街道", updatedAt=10),
                      appearance=dict(description="某帽子 · 有争议 · 未核实 · 未确认", updatedAt=10))
        original = deepcopy((reports, status))
        self.assertEqual(native_display_translations(reports, status),
                         {"某街道": "Example Street", "某帽子": "Hat"})
        self.assertEqual((reports, status), original)


if __name__ == "__main__":
    unittest.main()
