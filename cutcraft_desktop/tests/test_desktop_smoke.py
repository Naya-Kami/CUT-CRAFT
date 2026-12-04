"""Exercise the desktop app and its real FFmpeg output on each CI platform."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

import cutcraft_app as cutcraft


class DesktopSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        autosave = patch.object(cutcraft, "AUTOSAVE_PATH", self.directory / "autosave.json")
        autosave.start()
        self.addCleanup(autosave.stop)

    def test_window_recovery_and_timeline(self):
        cutcraft.AUTOSAVE_PATH.write_text('{"texts":[{"id":"txt_1","text":"前回の編集"}]}', encoding="utf-8")
        original_backup = cutcraft.AUTOSAVE_PATH.read_bytes()
        window = cutcraft.CutCraftProWindow()
        self.addCleanup(window.close)
        window.resize(1344, 900)
        window.show()
        self.app.processEvents()
        self.assertEqual(len(window.builtin_assets), 30)
        self.assertTrue(window._autosave())
        self.assertEqual(cutcraft.AUTOSAVE_PATH.read_bytes(), original_backup)
        window._restore_autosave()
        self.assertEqual(window.project.texts[0].text, "前回の編集")

        window.project = cutcraft.ProjectState(
            clips=[cutcraft.VideoClip("clip_1", "長尺", source_duration=7200, trim_end=7200)]
        )
        window.current_time = 3600
        window._refresh_all()
        self.app.processEvents()
        window._fit_timeline_zoom()
        self.app.processEvents()
        self.assertEqual(window.tl_scroll.horizontalScrollBar().maximum(), 0)
        self.assertEqual(window.current_time, 3600)

    def test_srt_round_trip(self):
        path = self.directory / "字幕.srt"
        cutcraft.write_srt_file(str(path), [cutcraft.TextOverlay("txt_1", "字幕", 59.9996, 1)])
        self.assertIn("00:01:00,000 --> 00:01:01,000", path.read_text(encoding="utf-8"))
        self.assertEqual(cutcraft.parse_srt_file(str(path)), [(60.0, 1.0, "字幕")])

    def test_media_exports(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        self.assertIsNotNone(ffmpeg, "FFmpeg must be installed for media smoke tests")
        self.assertIsNotNone(ffprobe, "ffprobe must be installed for media smoke tests")
        media_directory = self.directory / "素材"
        media_directory.mkdir()
        music = media_directory / "短いBGM.wav"
        subprocess.run(
            [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=d=0.4", str(music)],
            check=True, timeout=30,
        )
        expected_codecs = {
            "mp4": ["h264", "aac"],
            "webm": ["vp9", "opus"],
            "gif": ["gif"],
            "mp3": ["mp3"],
        }
        with patch.dict(cutcraft.ASPECT_PRESETS, {"test": (320, 180)}):
            project = cutcraft.ProjectState(
                aspect_key="test",
                clips=[cutcraft.VideoClip("clip_1", "デモ", trim_end=2)],
                bgm=cutcraft.BgmTrack("短いBGM", str(music), fade_in=0, fade_out=0),
            )
            for fmt, codecs in expected_codecs.items():
                with self.subTest(format=fmt):
                    output = self.directory / f"書き出し.{fmt}"
                    worker = cutcraft.ExportWorker(project, str(output), fmt, 15, 22)
                    errors = []
                    worker.failed.connect(errors.append)
                    worker.run()
                    self.assertFalse(errors, errors)
                    result = json.loads(subprocess.check_output(
                        [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_name",
                         "-of", "json", str(output)], timeout=30,
                    ))
                    self.assertEqual([stream["codec_name"] for stream in result["streams"]], codecs)
                    if fmt != "mp3":
                        self.assertAlmostEqual(float(result["format"]["duration"]), 2.0, delta=0.08)


if __name__ == "__main__":
    unittest.main()
