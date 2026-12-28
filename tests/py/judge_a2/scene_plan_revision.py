"""Two exact A2 observations affected by the 20-to-64 scene-operation limit."""
from copy import deepcopy
import hashlib
import json

from .observations import CORPUS, ROOT
from tests.py.release_0121_revision import SCENE, SCENE_PLAN


FIXTURE_PATH = ROOT / 'fixtures/corpus/assistant/judge/reference/A2/scene_plan_revision.json'
FIXTURE = json.loads(FIXTURE_PATH.read_text('utf-8'))
SOURCE = FIXTURE['source']
CASES = FIXTURE['cases']
CASE_IDS = frozenset(CASES)
HISTORICAL_MESSAGE = 'operations должен содержать от 1 до 20 операций'
HISTORICAL_RESULTS = {
    'scene_actions-reject-empty': {
        'error': 'SceneActionError', 'message': HISTORICAL_MESSAGE,
    },
    'scene_actions-reject-too-many': {
        'error': 'SceneActionError', 'message': HISTORICAL_MESSAGE,
    },
}


def _verify_source():
    spec = SCENE_PLAN[SCENE]
    expected = {
        'path': SCENE,
        'bytes': spec['after'][0],
        'sha256': spec['after'][1],
        'commit': spec['after_commit'],
    }
    if SOURCE != expected:
        raise ValueError('A2 scene-plan fixture does not match its source revision')
    raw = (ROOT / SCENE).read_bytes()
    if [len(raw), hashlib.sha256(raw).hexdigest()] != spec['after']:
        raise ValueError('Unexpected current scene-plan source endpoint')


def _case_spec(case):
    if not isinstance(case, dict) or case.get('id') not in CASES:
        raise ValueError('Unreviewed scene-plan A2 case')
    ident = case['id']
    canonical = json.dumps(case, sort_keys=True, ensure_ascii=False,
                           separators=(',', ':')).encode('utf-8')
    if hashlib.sha256(canonical).hexdigest() != CASES[ident]['case_sha256']:
        raise ValueError('Unreviewed scene-plan A2 case bytes: ' + ident)
    return ident


def _historical_observation(ident):
    path = CORPUS / 'observations' / (ident + '.json')
    raw = path.read_bytes()
    manifest = json.loads((CORPUS / 'manifest.json').read_text('utf-8'))
    pin = manifest['observations'][ident]
    if [len(raw), hashlib.sha256(raw).hexdigest(), raw.count(b'\n'), raw.count(b'\r\n')] != [
            pin['bytes'], pin['sha256'], pin['LF'], pin['CRLF']]:
        raise ValueError('Historical A2 observation pin drifted: ' + ident)
    observation = json.loads(raw.decode('utf-8'))
    if observation.get('result') != HISTORICAL_RESULTS[ident]:
        raise ValueError('Historical scene-plan A2 result drifted: ' + ident)
    return observation


def transport_scene_plan(case, observation, *, source, target, current_separator='\\'):
    if source not in ('historical', 'current') or target not in ('historical', 'current') or source == target:
        raise ValueError('Unknown scene-plan A2 revision direction')
    if current_separator not in ('/', '\\'):
        raise ValueError('Unknown scene-plan A2 path separator')
    ident = _case_spec(case)
    _verify_source()
    historical = _historical_observation(ident)
    current = deepcopy(historical)
    current['result'] = deepcopy(CASES[ident]['result'])
    if ident == 'scene_actions-reject-too-many':
        # This formerly rejected plan now returns two native absolute paths.
        # Adapt the pinned expectation only; compare the entire real observation.
        for field in ('normalized', 'normalized_again'):
            carrier = current['result'][field]
            if carrier[0]['scene'] != 'res://scene.tscn' or carrier[1] != '<sandbox>\\project\\scene.tscn':
                raise ValueError('Unexpected scene-plan A2 path fixture')
            carrier[1] = current_separator.join(('<sandbox>', 'project', 'scene.tscn'))
    expected = historical if source == 'historical' else current
    if observation != expected:
        raise ValueError('Unreviewed scene-plan A2 observation: ' + ident)
    return deepcopy(historical if target == 'historical' else current)
