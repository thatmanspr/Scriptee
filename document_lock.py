"""Non-blocking advisory locks for recovery slots. Never unlink lock files.

The OS releases locks on process exit, including abnormal termination.
Locks coordinate Scriptee processes sharing a recovery directory, not other editors.
"""
import os
from contextlib import contextmanager


class DocumentBusy(OSError):
    pass


@contextmanager
def document_lock(slot):
    if slot is None:
        yield
        return
    path = slot.with_suffix('.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            if stream.seek(0, os.SEEK_END) == 0:
                stream.write(b'\0')
                stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise DocumentBusy('Document busy; retry after the other operation finishes.') from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise DocumentBusy('Document busy; retry after the other operation finishes.') from exc
        yield
        # Closing the descriptor releases the lock on both platforms.
