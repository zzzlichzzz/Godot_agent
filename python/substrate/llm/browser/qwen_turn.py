"""One Qwen completion: retain progress, release branches only on a clean HTTP end."""
import json

from .qwen_net import QwenChatMonitor, _brotli
from .qwen_request_watch import completion


class _Events:
    """SSE dispatches on a blank line. A terminated JSON line alone is still pending."""
    def __init__(self):
        self.payload = []
        self.named = self.done = False

    def read(self, data):
        if data and not data.endswith(b'\n'):
            raise ValueError('incomplete SSE line')
        for line in data.decode('utf-8').split('\n')[:-1]:
            line = line.removesuffix('\r')
            if line.startswith((':', 'id:', 'retry:')):
                continue
            if line.startswith('event:'):
                if self.done or line[6:].strip().lower() in ('error', 'failed', 'response.failed'):
                    raise ValueError('failed completion event')
                self.named = True
            elif line.startswith('data:') and not self.done:
                self.payload.append(line[5:].removeprefix(' '))
            elif line:
                raise ValueError('unexpected SSE data')
            elif self.payload:
                value = '\n'.join(self.payload).strip()
                self.payload.clear()
                self.named = False
                if value == '[DONE]':
                    self.done = True
                    continue
                obj = json.loads(value)
                if not isinstance(obj, dict) or obj.get('error') or obj.get('type') in ('error','response.failed'):
                    raise ValueError('invalid completion event')
                yield obj
            elif self.named:
                raise ValueError('missing event data')


class TurnMonitor(QwenChatMonitor):
    def _match_request(self, url, method):
        return method == 'POST' and completion(url)

    def _match_response(self, url, mime):
        return completion(url) and mime.split(';')[0].strip().lower() == 'text/event-stream'

    def _reset_answer_state_locked(self):
        super()._reset_answer_state_locked()
        self._compressed = None
        self._closed_id = None
        self._events = _Events()
        self._invalid = False

    def _decode_frames_partial(self, raw_bytes):
        # Chrome usually exposes decoded SSE. Raw Brotli needs the final chunk.
        if self._compressed is None and raw_bytes.strip():
            self._compressed = not raw_bytes.lstrip().startswith((b'd', b'e', b':', b'i', b'r'))
        if self._compressed:
            return [], 0
        end = raw_bytes.rfind(b'\n') + 1
        return list(self._events.read(raw_bytes[:end])), end

    def _decode_frames(self, raw_bytes):
        if self._compressed or (self._compressed is None and not raw_bytes.lstrip().startswith(
                (b'data:', b'event:', b':', b'id:', b'retry:'))):
            try:
                raw_bytes = _brotli.decompress(raw_bytes) if _brotli else b''
            except _brotli.error:
                self._invalid = True
                return []
        try:
            return list(self._events.read(raw_bytes))
        except (ValueError, RecursionError):
            # Expected protocol failures must not reach the legacy body reader's traceback.
            self._invalid = True
            return []

    def _decode_final_tail(self, raw_bytes):
        return self._decode_frames(raw_bytes)

    def _apply_event(self, obj):
        if self._invalid: return
        try:
            self._validate_event(obj)
            super()._apply_event(obj)
        except (ValueError, TypeError, AttributeError, RecursionError):
            self._invalid = True

    def _validate_event(self, obj):
        if 'response.created' in obj:
            created = obj['response.created']
            if not isinstance(created, dict) or 'choices' in obj:
                raise ValueError('ambiguous branch')
            rid, index = created.get('response_id'), created.get('response_index')
            if rid is not None and (not isinstance(rid, str) or not rid or rid in self._branch_texts):
                raise ValueError('invalid response id')
            if index is not None and (type(index) is not int or index < 0 or index in self._branch_index.values()):
                raise ValueError('invalid response index')
        choices = obj.get('choices')
        if 'choices' in obj:
            if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
                raise ValueError('ambiguous choices')
            delta = choices[0].get('delta')
            rid = obj.get('response_id', self._NO_RID)
            if (not isinstance(delta, dict) or not isinstance(rid, str) or not rid or self._branch_finished.get(rid)
                    or delta.get('status') in ('failed', 'error', 'cancelled', 'canceled') or delta.get('error')):
                raise ValueError('invalid branch')
            if delta.get('phase') == 'answer' and not isinstance(delta.get('content', ''), str):
                raise ValueError('invalid answer')

    def _cleanup_request_locked(self, req_id, failed=False):
        if req_id is not None and self._active_request_id == req_id:
            failed = bool(failed or self._invalid or self._events.payload or self._events.named
                          or not self._branch_order or not all(self._branch_finished.values()))
            if not failed: self._closed_id = req_id
        super()._cleanup_request_locked(req_id, failed=failed)

    def completed(self, request_id):
        with self._lock:
            if (not request_id or self._closed_id != request_id or self._active_request_id is not None
                    or self._answer_request_count != 1 or self._chat_request_count != 1
                    or self._message_status != 'FINISHED' or not all(self._branch_finished.values())):
                return ()
            order = sorted(self._branch_order, key=lambda rid: self._branch_index.get(rid, len(self._branch_order)))
            texts = tuple(self._branch_texts[rid].strip() for rid in order)
            return texts if all(texts) else ()
