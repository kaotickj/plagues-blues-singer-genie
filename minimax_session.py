"""One owned MiniMax worker for successive takes, with no listening sockets."""
import itertools
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import threading
import time

MARKER = 'minimax-warm-complete.json'


def arm_parent_death(expected):
    """Track the app process, not the Qt pool thread that spawned this child."""
    if os.getppid() != expected:
        raise RuntimeError('MiniMax app already exited')
    fd = os.pidfd_open(expected)
    if os.getppid() != expected:
        os.close(fd)
        raise RuntimeError('MiniMax app exited during worker startup')
    def watch():
        poller = select.poll()
        poller.register(fd, select.POLLIN)
        poller.poll()
        os._exit(1)
    threading.Thread(target=watch, name='MiniMax parent watcher', daemon=True).start()


def worker_jobs(stream):
    """Wait on the inherited pipe until EOF, without an idle deadline."""
    for sequence in itertools.count(1):
        raw = stream.readline(65537)
        if not raw:
            return
        if len(raw) > 65536 or not raw.endswith(b'\n'):
            raise ValueError('Invalid MiniMax command length')
        message = json.loads(raw)
        if type(message) is not dict or set(message) != {'request'} or type(message['request']) is not str:
            raise ValueError('Invalid MiniMax command')
        req = Path(message['request'])
        if req.name != 'request.json' or not req.is_absolute() or not req.is_file():
            raise ValueError('Invalid MiniMax request path')
        yield sequence, req


def write_completion(sequence, request):
    marker = request.with_name(MARKER)
    tmp = marker.with_suffix('.tmp')
    tmp.write_text(json.dumps({'pid':os.getpid(), 'sequence':sequence}), encoding='utf-8')
    tmp.replace(marker)


class MiniMaxSession:
    def __init__(self):
        self._lock = threading.RLock()
        self._process = None
        self._takes = 0

    def _close(self):
        process, self._process = self._process, None
        self._takes = 0
        if process is None:
            return
        if process.stdin is not None:
            try:
                process.stdin.close()
            except BrokenPipeError:
                pass
        for sig in (None, signal.SIGTERM, signal.SIGKILL):
            if process.poll() is not None:
                return
            if sig is not None:
                try:
                    os.killpg(process.pid, sig)
                except ProcessLookupError:
                    pass
            if sig == signal.SIGKILL:
                process.wait()
                return
            try:
                process.wait(timeout=.5)
                return
            except subprocess.TimeoutExpired:
                pass

    def close(self):
        """Stop only this worker. Return whether there had been a session."""
        with self._lock:
            had_session = self._process is not None
            self._close()
            return had_session

    def has_worker(self):
        """Check for an owned live child. Only called while no render is in flight."""
        with self._lock:
            return self._process is not None and self._process.poll() is None

    def render(self, command, request, notice, canceled, deadline):
        """Return True after each successful take while the child stays warm."""
        with self._lock:
            try:
                if canceled and canceled():
                    raise RuntimeError('Audio generation canceled')
                if self._process is not None and self._process.poll() is not None:
                    self._close()
                if self._process is None:
                    with request.with_name('minimax.log').open('wb') as log:
                        self._process = subprocess.Popen(
                            [*command, '--keep-loaded', str(os.getpid())],
                            stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
                process = self._process
                self._takes += 1
                sequence = self._takes
                message = json.dumps({'request':str(request.resolve(strict=True))}).encode('utf-8') + b'\n'
                if len(message) > 4096:  # fit a single bounded pipe write
                    raise ValueError('MiniMax request path is too long for its owned worker')
                process.stdin.write(message)
                process.stdin.flush()
                notice('Starting MiniMax warm session' if sequence == 1 else 'Reusing this app’s MiniMax worker')
                marker, status = request.with_name(MARKER), request.with_name('status.txt')
                last = None
                while True:
                    if canceled and canceled():
                        raise RuntimeError('Audio generation canceled')
                    if time.monotonic() >= deadline:
                        raise TimeoutError('MiniMax worker timed out')
                    if marker.exists():
                        result = json.loads(marker.read_text(encoding='utf-8'))
                        if result != {'pid':process.pid,'sequence':sequence}:
                            raise RuntimeError('Unexpected MiniMax worker completion')
                        if process.poll() is not None:
                            raise RuntimeError('MiniMax worker exited after the take')
                        return True
                    if process.poll() is not None:
                        raise RuntimeError('MiniMax warm worker stopped; see the first take’s minimax.log')
                    if status.exists():
                        current = status.read_text(encoding='utf-8').strip()
                        if current and current != last:
                            notice(current)
                            last = current
                    time.sleep(.1)
            except BaseException:
                self._close()
                raise
