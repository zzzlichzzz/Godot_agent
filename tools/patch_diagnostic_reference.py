"""ADR-0142: one exact additive diagnostic delta, never a result normalizer."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path


CASE = 'high-invalid'
CORPUS = Path(__file__).resolve().parents[1] / 'fixtures/corpus/assistant/judge'
CATALOG_PIN = (76832, '00b347bb1cfe28f4ca6ffad54c808b4247f8c11a08f5e35289b19e1ca5818ff6')
NATIVE_PIN = (6104, 'fea7f76c5aa63e482b20efece0ca365ec93570433ebb33bea52a87f8950797ac')
HISTORICAL_FINDING = dict(severity='blocking', category='transaction',
    message='patch_file должен иметь одно точное совпадение: res://src/combatant.gd')
HINT = 'Текст search не найден. Прочитайте актуальный файл и составьте точный патч.'
DETAILS = dict(match_count=0, path='res://src/combatant.gd')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def pinned(path, pin):
    raw = path.read_bytes()
    if (len(raw), sha256(raw).hexdigest()) != pin:
        raise ValueError('Historical J1 diagnostic reference pin changed')
    return json.loads(raw)


def corpus_expected(record):
    if record.get('id') != CASE: return record['expect']
    original = next(row for row in pinned(CORPUS / 'catalog.json', CATALOG_PIN) if row['id'] == CASE)
    if canonical(record) != canonical(original):
        raise ValueError('Only the exact reviewed J1 corpus record may change')
    expected = deepcopy(original['expect'])
    if expected['result']['blocking'] != [HISTORICAL_FINDING]:
        raise ValueError('Historical J1 diagnostic changed')
    expected['result']['blocking'] = [dict(HISTORICAL_FINDING, hint=HINT, details=deepcopy(DETAILS))]
    return expected


def current_expected(case, historical):
    if case.get('id') != CASE:
        return historical
    original = next(row for row in pinned(CORPUS / 'catalog.json', CATALOG_PIN) if row['id'] == CASE)
    frozen = pinned(CORPUS / 'native' / (CASE + '.json'), NATIVE_PIN)
    original_input = {key: original[key] for key in ('id', 'args')}
    if canonical(case) != canonical(original_input) or canonical(historical) != canonical(frozen):
        raise ValueError('Only the exact reviewed J1 case and envelope may change')
    if canonical(frozen['answer']) != canonical(original['expect']):
        raise ValueError('Historical J1 corpus and native envelope disagree')
    expected = deepcopy(historical)
    expected['answer'] = corpus_expected(original)
    return expected
