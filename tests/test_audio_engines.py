"""Local routing/export regression tests; no model, network or audio playback."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import music_engine as engine
from suno import SunoPackage, export_suno

SONG = SunoPackage(title='Studio song', lyrics='[Verse]\nThe clock keeps time.\n[Instrumental Break]',
                   style='Chicago blues, 72 BPM, E major. A verse and instrumental ending.', exclude_styles='')


class AudioEngineTests(unittest.TestCase):
    def test_minimax_request_preserves_text_and_has_no_ace_controls(self):
        conf = engine.MusicConfig(engine='minimax', seconds=78)
        req = engine.make_minimax_request(SONG, conf)
        self.assertEqual(req['lyrics'], SONG.lyrics)
        self.assertEqual(req['caption'], SONG.style)
        self.assertEqual(req['max_duration'], 78)
        self.assertNotIn('bpm', req)
        self.assertNotIn('keyscale', req)
        self.assertEqual(engine.MusicConfig().engine, 'ace')
        with self.assertRaisesRegex(ValueError, '30–360'):
            engine.make_minimax_request(SONG, engine.MusicConfig(engine='minimax', seconds=361))

    def test_missing_runtime_is_actionable_and_does_not_download(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(engine, 'MINIMAX_RUNTIME', Path(temp)):
            with self.assertRaisesRegex(FileNotFoundError, 'No automatic downloads'):
                engine.verify_audio_engine(engine.MusicConfig(engine='minimax'))

    def test_cancel_reaps_only_owned_child(self):
        with tempfile.TemporaryDirectory() as temp:
            pidfile = Path(temp)/'child.pid'
            canceled = threading.Event()
            timer = threading.Timer(.5, canceled.set)
            timer.start()
            try:
                with self.assertRaisesRegex(RuntimeError, 'canceled'):
                    engine._run([sys.executable, '-c',
                        f'import os,time,pathlib;pathlib.Path({str(pidfile)!r}).write_text(str(os.getpid()));time.sleep(30)'],
                        5, lambda _: None, canceled.is_set, Path(temp)/'cancel.log')
            finally:
                timer.cancel()
            pid = int(pidfile.read_text())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg needed for export test')
    def test_manual_names_survive_existing_and_concurrent_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old = root/'Studio song.wav'
            old.write_bytes(b'preserve old output')
            def render(req, conf, target, notice, cancelled, deadline):
                self.assertEqual(req['lyrics'], SONG.lyrics)
                self.assertEqual(req['caption'], SONG.style)
                (target.parent/'request.json').write_text(json.dumps(req))
                with wave.open(str(target), 'wb') as wav:
                    wav.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
                    wav.writeframes(b'\x01\x00' * (12*8000))
            convert = engine.convert_audio
            collisions = []
            def racing_export(source, target, *args):
                if not collisions:
                    target.write_bytes(b'preserve concurrent output')
                    collisions.append(target)
                return convert(source, target, *args)
            conf = engine.MusicConfig(engine='minimax', mode='cli', seconds=30,
                                      output_format='wav', auto_filename=True)
            with patch.object(engine, '_minimax_audio', render), patch.object(engine, 'convert_audio', racing_export):
                result = engine.generate_song(SONG, conf, root)
            self.assertEqual(Path(result['path']).name, 'Studio song-3.wav')
            self.assertEqual(old.read_bytes(), b'preserve old output')
            self.assertEqual(collisions[0].read_bytes(), b'preserve concurrent output')
            self.assertEqual(json.loads(Path(result['recipe']).read_text())['engine'], 'minimax')
            with self.assertRaises(FileExistsError):
                engine.generate_song(SONG, engine.MusicConfig(engine='minimax', seconds=30, output_format='wav'), root)

    def test_engine_failure_releases_lock_without_final_output(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(engine, '_minimax_audio', side_effect=RuntimeError('fixture failure')):
            with self.assertRaisesRegex(RuntimeError, 'fixture failure'):
                engine.generate_song(SONG, engine.MusicConfig(engine='minimax', seconds=30), temp)
            self.assertFalse(list(Path(temp).glob('*.mp3')))
            self.assertFalse(engine._AUD_LOCK.locked())


try:
    from PyQt6.QtWidgets import QApplication
    import main
except ImportError:
    main = None


@unittest.skipIf(main is None, 'PyQt6 needed for offscreen routing test')
class AudioGuiTests(unittest.TestCase):
    def test_default_selection_exact_dispatch_and_failure_cleanup(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'LOCALAPPDATA': temp}):
            window = main.MainWindow()
            self.assertEqual(window.music_config().engine, 'ace')
            window.audio_engine.setCurrentIndex(1)
            self.assertFalse(window.audio_bpm.isEnabled())
            self.assertFalse(window.ace_models.isEnabled())
            window.lyrics_output.setPlainText(SONG.lyrics)
            window.style_output.setPlainText(SONG.style)
            window.exclude_output.setPlainText('')
            window.song_approved = True
            window.reviewed_song_digest = hashlib.sha256(export_suno(SONG).encode()).hexdigest()
            calls = []
            def dispatch(song, conf, folder, progress, cancelled):
                calls.append((song.lyrics, song.style, conf.engine, conf.auto_filename))
                raise RuntimeError('fixture route failure')
            with patch.object(main, 'generate_song', dispatch):
                window.audio_generate.click()
                deadline = time.monotonic()+5
                while window.workers and time.monotonic()<deadline:
                    app.processEvents()
                    time.sleep(.01)
            self.assertEqual(calls, [(SONG.lyrics, SONG.style, 'minimax', True)])
            self.assertFalse(window.workers)
            self.assertTrue(window.audio_generate.isEnabled())
            self.assertFalse(window.audio_cancel.isEnabled())
            self.assertIn('fixture route failure', window.audio_log.toPlainText())
            window.close()
