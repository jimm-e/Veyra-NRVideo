"""Exercise live language switching on the production police HUD without a build."""
import os
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[2]


class PoliceLocalizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def test_language_switch(self):
        engine = QQmlApplicationEngine()
        engine.setUiLanguage("zh-CN")
        engine.loadData(b'''import QtQuick
import "overlay" as Display
Display.PoliceChannelOverlay {
    width: 1920; height: 1080; reducedMotion: true; currentTimeSec: 102
    caption: ({text:"test", speakerRole:"dispatcher", updatedAt:100})
    property string ageText: formatAge(100, false)
    property string officerText: sourceLabel("officer")
    property string stageText: stageLabel({unit:"\\u6218\\u672f\\u5355\\u4f4d",stage:"on_scene"})
    property string locationText: localizedLocation({place:"\\u67d0\\u5730",placeLabelEn:"Example Park"})
    property string threatText: localized("\\u8b66\\u5458\\u5012\\u5730")
}''', QUrl.fromLocalFile(str(ROOT / "qml/Veyra/PoliceLocalizationTest.qml")))
        self.assertTrue(engine.rootObjects())
        hud = engine.rootObjects()[0]
        expected = {
            "zh-CN": ("2秒前", "警员目视", "战术单位已到场", "某地", "警员倒地", "调度中心"),
            "en": ("2s ago", "Officer sighting", "Tactical units on scene", "Example Park", "Officer down", "Dispatch"),
            "zh-TW": ("2秒前", "警员目视", "战术单位已到场", "某地", "警员倒地", "调度中心"),
        }
        keys = ("ageText", "officerText", "stageText", "locationText", "threatText", "captionSpeakerLabel")
        for language in ("zh-CN", "en", "zh-TW", "en", "zh-CN"):
            engine.setUiLanguage(language)
            QTest.qWait(50)
            self.assertEqual(tuple(hud.property(key) for key in keys), expected[language])
            self.assertEqual(hud.property("currentTimeSec"), 102)
        engine.deleteLater()


if __name__ == "__main__":
    unittest.main()
