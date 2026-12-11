"""Bounded presentation-only state for the copied helper and Godot polling."""
import time

PHASES = frozenset(('checking_release', 'connecting', 'downloading', 'verifying',
                   'awaiting_confirmation', 'waiting_for_editor', 'waiting_for_runtime',
                   'installing', 'rolling_back', 'completed', 'failed'))


class Progress:
    def __init__(self, store, operation):
        self.store, self.operation = store, operation
        self.last = None
        self.at = 0

    def __call__(self, phase, current=0, total=0):
        if phase not in PHASES or type(current) is not int or type(total) is not int:
            raise ValueError('Invalid update progress')
        if not 0 <= current <= 400_000_000 or not 0 <= total <= 400_000_000:
            raise ValueError('Invalid update progress bounds')
        now = time.monotonic()
        if self.last == phase and now - self.at < 0.2 and (not total or current != total):
            return
        try:
            self.store.save('progress.json', dict(schema=1, operation=self.operation, phase=phase,
                                                 current=current, total=total))
        except OSError:
            # UI polling/AV can temporarily deny replacement on Windows. This
            # record is not WAL or a result: never abort or misreport an effect.
            pass
        self.last, self.at = phase, now
