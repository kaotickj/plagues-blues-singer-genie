
import io, json, sys, time, unittest, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from minimax_session import MiniMaxSession, worker_jobs
from music_engine import _stinger_package, STINGER_TARGETS, STINGER_STYLES

ROOT = Path(__file__).resolve().parents[1]

FIXTURE = """
import sys, json, time
sys.path.insert(0, sys.argv[1])
from minimax_session import worker_jobs, write_completion, MARKER
for sequence, req in worker_jobs(sys.stdin.buffer):
    mode = json.loads(req.read_text()).get('mode')
    if mode == 'stall':
        time.sleep(60)
    elif mode == 'bad':
        req.with_name(MARKER).write_text('{}')
    else:
        write_completion(sequence, req)
"""

@unittest.skipUnless(sys.platform.startswith("linux"), "Linux worker lifecycle")
class MiniMaxOfflineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.session = MiniMaxSession()
        self.addCleanup(self.session.close)
        self.command = [
            sys.executable, "-c", FIXTURE,
            str(ROOT)
        ]

    def request(self, name, mode="normal"):
        directory = Path(self.temp.name) / name
        directory.mkdir()
        req = directory / "request.json"
        req.write_text(json.dumps({"mode": mode}))
        return req

    def render(self, req, seconds=5, cancel=None):
        return self.session.render(
            self.command, req, lambda _: None,
            cancel, time.monotonic() + seconds
        )

    def test_reuse_and_unload(self):
        self.assertTrue(self.render(self.request("take1")))
        child = self.session._process
        self.assertTrue(self.render(self.request("take2")))
        self.assertIs(child, self.session._process)
        self.assertTrue(self.session.close())
        self.assertIsNotNone(child.poll())
        self.assertFalse(self.session.has_worker())

    def test_wrong_completion(self):
        with self.assertRaises(RuntimeError):
            self.render(self.request("bad", "bad"))
        self.assertFalse(self.session.has_worker())

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            self.render(self.request("stall", "stall"), .5)
        self.assertFalse(self.session.has_worker())

    def test_cancel_before_launch(self):
        with self.assertRaises(RuntimeError):
            self.render(self.request("cancel"), cancel=lambda: True)
        self.assertFalse(self.session.has_worker())

    def test_invalid_worker_message(self):
        with self.assertRaises(ValueError):
            list(worker_jobs(io.BytesIO(b'{}\n')))

    def test_stinger_packages(self):
        for style in STINGER_STYLES:
            for target in STINGER_TARGETS:
                pkg = _stinger_package(style, target)
                self.assertEqual(pkg.lyrics, "")
                self.assertIn("No vocals", pkg.style)
        with self.assertRaises(ValueError):
            _stinger_package("groove", 31)

if __name__ == "__main__":
    unittest.main(verbosity=2)
