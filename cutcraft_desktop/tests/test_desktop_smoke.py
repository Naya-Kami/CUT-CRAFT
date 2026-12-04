"""Exercise the desktop app and its real FFmpeg output on each CI platform."""

import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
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

    def test_subtitle_encoding_and_millisecond_precision(self):
        path = self.directory / "short.srt"
        subtitles = "1\r\n00:00:01,007 --> 00:00:01,089\r\n短い字幕\r\n二行目\r\n"
        for encoding in ("utf-8-sig", "utf-16", "cp932"):
            with self.subTest(encoding=encoding):
                path.write_bytes(subtitles.encode(encoding))
                self.assertEqual(cutcraft.parse_srt_file(str(path)), [(1.007, 0.082, "短い字幕\n二行目")])

    def test_inspector_edit_history_and_selection(self):
        window = cutcraft.CutCraftProWindow()
        self.addCleanup(window.close)
        window._add_text_overlay()
        subtitle = window._current_text()
        subtitle.start, subtitle.duration = 1.007, 0.082
        window._on_timeline_selected("text", subtitle.id)
        self.assertLess(window.current_time, subtitle.start + subtitle.duration)
        self.assertGreaterEqual(window.current_time, subtitle.start)
        initial_size = subtitle.font_size
        window.ins_txt_size.setValue(initial_size + 4)
        self.assertEqual(window._current_text().duration, 0.082)
        window.btn_undo.click()
        self.assertEqual(window._current_text().id, subtitle.id)
        self.assertEqual(window._current_text().font_size, initial_size)
        window.btn_redo.click()
        self.assertEqual(window.ins_txt_size.value(), initial_size + 4)
        window._delete_selected()
        window.btn_undo.click()
        self.assertEqual(window._current_text().id, subtitle.id)
        self.assertEqual(window.ins_stack.currentIndex(), 2)

        effect = window.project.sfx_list[0]
        window._on_timeline_selected("sfx", effect.id)
        self.assertEqual(window.ins_stack.currentIndex(), 4)
        self.assertIn(effect.name, window.selection_heading.text())
        old_volume = effect.volume
        old_duration = effect.duration
        window.sfx_volume.setSliderDown(True)
        window.sfx_volume.setValue(60)
        window.sfx_volume.setValue(25)
        window.sfx_volume.setSliderDown(False)
        self.assertEqual(window._current_sfx().volume, 0.25)
        window.btn_undo.click()
        self.assertEqual(window._current_sfx().volume, old_volume)
        window.sfx_duration_spin.setValue(0.125)
        self.assertEqual(window._current_sfx().duration, 0.125)
        self.assertFalse(window.btn_redo.isEnabled())
        window.btn_undo.click()
        self.assertEqual(window._current_sfx().duration, old_duration)

        clip = window.project.clips[0]
        clip.trim_start = 0.0175
        window._on_timeline_selected("clip", clip.id)
        window.ins_speed.setValue(1.5)
        self.assertEqual(clip.trim_start, 0.0175)
        second_clip, second_start, _ = window.project.clip_layout()[1]
        original_trim = second_clip.trim_start
        window._seek(second_start + 0.5)
        window._trim_inspector_clip(window._trim_clip_start_to_playhead)
        self.assertEqual(second_clip.trim_start, original_trim)

    def test_radio_eq_filters_exported_audio(self):
        sample_rate = 44100
        seconds = np.arange(sample_rate) / sample_rate
        tones = np.sin(2 * np.pi * 60 * seconds) + np.sin(2 * np.pi * 1000 * seconds)
        tone_file = self.directory / "tones.wav"
        with wave.open(str(tone_file), "wb") as audio:
            audio.setparams((1, 2, sample_rate, 0, "NONE", ""))
            audio.writeframes((tones * 8000).astype("<i2").tobytes())

        def levels(preset):
            project = cutcraft.ProjectState(
                bgm=cutcraft.BgmTrack("test", str(tone_file), duration=1, volume=1, fade_in=0, fade_out=0),
                audio_eq=preset,
            )
            output = self.directory / f"{preset}.mp3"
            worker = cutcraft.ExportWorker(project, str(output), "mp3", 30, 22)
            errors = []
            worker.failed.connect(errors.append)
            worker.run()
            self.assertFalse(errors, errors)
            pcm = subprocess.check_output(
                ["ffmpeg", "-v", "error", "-i", str(output), "-ac", "1", "-ar", str(sample_rate),
                 "-f", "f32le", "-"], timeout=30,
            )
            samples = np.frombuffer(pcm, dtype="<f4")[4410:26460]
            spectrum = np.abs(np.fft.rfft(samples))
            return spectrum[30], spectrum[500]  # Half-second window, 2 Hz per bin

        flat_bass, flat_mid = levels("flat")
        radio_bass, radio_mid = levels("radio")
        self.assertGreater(flat_bass, 1)
        self.assertLess(radio_bass, flat_bass * 0.2)
        self.assertAlmostEqual(radio_mid / flat_mid, 1, delta=0.2)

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
