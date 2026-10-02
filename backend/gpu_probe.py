"""Sample device memory for rough GPU sizing during manual experiments."""

import subprocess
import threading


class GpuMemoryProbe:
    def __init__(self, interval_seconds=1.0):
        self.interval_seconds = interval_seconds
        self.samples_mb = []
        self._stop = threading.Event()
        self._thread = None

    def _sample(self):
        try:
            output = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                text=True, stderr=subprocess.DEVNULL, timeout=5,
            )
            self.samples_mb.append(int(output.splitlines()[0].strip()))
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            pass

    def _run(self):
        while not self._stop.is_set():
            self._sample()
            self._stop.wait(self.interval_seconds)

    def start(self):
        self._sample()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=6)
        return max(self.samples_mb, default=None)
