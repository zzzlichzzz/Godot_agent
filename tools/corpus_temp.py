"""Strict disposal of harness-owned trees after Windows delete-pending handles."""
import os
import tempfile
import time


def cleanup_with_retry(cleanup, *, platform=None):
    platform = os.name if platform is None else platform
    for attempt in range(6):
        try:
            return cleanup()
        except OSError as error:
            if platform != 'nt' or getattr(error, 'winerror', None) not in (32, 145) or attempt == 5:
                raise
            time.sleep(0.05 * (2 ** attempt))


class CorpusDirectory(tempfile.TemporaryDirectory):
    def cleanup(self):
        return cleanup_with_retry(super().cleanup)
