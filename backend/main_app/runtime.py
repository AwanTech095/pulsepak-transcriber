"""One local backend owns a recording store at a time, including recovery."""

import os


class StoreLease:
    def __init__(self, root):
        self.path = root / '.backend.lock'
        self.handle = None

    def acquire(self):
        handle = self.path.open('a+b')
        try:
            if handle.seek(0, 2) == 0:
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise RuntimeError('Another backend is using this recording folder. Stop it before starting this backend.') from None
        self.handle = handle

    def release(self):
        if self.handle is not None:
            self.handle.close()  # The OS releases the lock even after process exit.
            self.handle = None
