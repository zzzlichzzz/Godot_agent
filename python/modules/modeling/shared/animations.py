"""Strict bounded source format for rigid, stable-element animation clips."""
import math
import re
from . import affine as a

KINDS = {'button_press', 'joystick_tilt', 'rigid_open_close', 'custom_rigid'}
MAX_CLIPS, MAX_TRACKS, MAX_KEYS = 32, 256, 4096


def rigid_basis(value):
    if not isinstance(value, list) or len(value) != 9:
        return False
    columns = [value[index:index+3] for index in (0, 3, 6)]
    if any(type(v) not in (int, float) or not math.isfinite(v) for col in columns for v in col):
        return False
    dot = lambda a, b: sum(x*y for x, y in zip(a, b))
    return (all(abs(dot(col, col)-1) <= 1e-5 for col in columns) and
            all(abs(dot(columns[i], columns[j])) <= 1e-5 for i in range(3) for j in range(i)) and
            dot(columns[0], [columns[1][1]*columns[2][2]-columns[1][2]*columns[2][1],
                             columns[1][2]*columns[2][0]-columns[1][0]*columns[2][2],
                             columns[1][0]*columns[2][1]-columns[1][1]*columns[2][0]]) > .99999)


def _id(value):
    if not isinstance(value, str) or re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value) is None:
        raise ValueError('Animation IDs must be stable ASCII identifiers.')
    return value


def target_ids(clip):
    tracks = clip.get('tracks') if isinstance(clip, dict) else None
    if not isinstance(tracks, list):
        return []
    return [row['element_id'] for row in tracks
            if isinstance(row, dict) and isinstance(row.get('element_id'), str)]


def _world_basis(row, rows, cache):
    if row['id'] not in cache:
        parent = rows.get(row['parent'])
        cache[row['id']] = a.matrix(_world_basis(parent, rows, cache), row['basis']) if parent else row['basis']
    return cache[row['id']]


def _number(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError('Animation values must be finite and within the supported range.')
    return float(value)+0.0


def _quaternion(value):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError('Animation rotation must be an [x,y,z,w] quaternion.')
    result = [_number(v, -1, 1) for v in value]
    length = math.sqrt(sum(v*v for v in result))
    if abs(length-1) > 1e-4:
        raise ValueError('Rigid animation quaternions must be normalized.')
    return [v/length for v in result]


def validate(clips, elements):
    if not isinstance(clips, list) or len(clips) > MAX_CLIPS:
        raise ValueError('Animation clip budget exceeded (32).')
    rows = {row['id']: row for row in elements}
    ids, total_tracks, total_keys, result = set(), 0, 0, []
    bases = {}
    for clip in clips:
        if not isinstance(clip, dict) or set(clip) != {
                'id', 'name', 'kind', 'duration_seconds', 'loop', 'tracks'}:
            raise ValueError('Animation clips require the exact bounded rigid-clip fields.')
        clip_id = _id(clip['id'])
        if clip_id in ids or clip_id in rows:
            raise ValueError('Animation clip ID must be unique and distinct from element IDs.')
        ids.add(clip_id)
        name = clip['name']
        if (not isinstance(name, str) or len(name) > 256 or any(ord(c) < 32 for c in name)):
            raise ValueError('Animation clip name must be plain text of at most 256 characters.')
        kind = clip['kind']
        if kind not in KINDS:
            raise ValueError('Unsupported rigid animation kind.')
        duration = _number(clip['duration_seconds'], .01, 30)
        if type(clip['loop']) is not bool:
            raise ValueError('Animation loop must be boolean.')
        tracks = clip['tracks']
        if not isinstance(tracks, list) or not 1 <= len(tracks) <= 100:
            raise ValueError('Each clip requires 1–100 stable element tracks.')
        total_tracks += len(tracks)
        if total_tracks > MAX_TRACKS:
            raise ValueError('Animation track budget exceeded (256).')
        clean_tracks, targets = [], set()
        for track in tracks:
            if not isinstance(track, dict) or set(track) != {'element_id', 'keys'}:
                raise ValueError('Animation tracks require an element ID and keys only.')
            target = _id(track['element_id'])
            if target not in rows or target in targets:
                raise ValueError('Animation target is missing or duplicated.')
            targets.add(target)
            if not rigid_basis(_world_basis(rows[target], rows, bases)):
                raise ValueError('Rigid animation targets require an orthonormal local basis.')
            keys = track['keys']
            if not isinstance(keys, list) or not 2 <= len(keys) <= 100:
                raise ValueError('Each animation track requires 2–100 keys.')
            total_keys += len(keys)
            if total_keys > MAX_KEYS:
                raise ValueError('Animation key budget exceeded (4096).')
            clean_keys, previous_time, previous_quat = [], -1.0, None
            for key in keys:
                if not isinstance(key, dict) or set(key) != {'time', 'translation_delta', 'rotation_delta'}:
                    raise ValueError('Animation keys require time and rigid transform deltas only.')
                time = _number(key['time'], 0, duration)
                if time <= previous_time:
                    raise ValueError('Animation key times must be strictly increasing.')
                delta = key['translation_delta']
                if not isinstance(delta, list) or len(delta) != 3:
                    raise ValueError('Animation translation delta must be a 3-vector.')
                position = [_number(v, -1000, 1000) for v in delta]
                rotation = _quaternion(key['rotation_delta'])
                if previous_quat is not None and sum(a*b for a,b in zip(previous_quat, rotation)) < 0:
                    rotation = [-v for v in rotation]
                clean_keys.append(dict(time=time, translation_delta=position, rotation_delta=rotation))
                previous_time, previous_quat = time, rotation
            if clean_keys[0]['time'] != 0 or clean_keys[-1]['time'] != duration:
                raise ValueError('Animation tracks must start at zero and end at clip duration.')
            if clip['loop']:
                first, last = clean_keys[0], clean_keys[-1]
                dot = abs(sum(a*b for a,b in zip(first['rotation_delta'], last['rotation_delta'])))
                if first['translation_delta'] != last['translation_delta'] or dot < 1-1e-5:
                    raise ValueError('Looping rigid clips must return to their initial pose.')
            clean_tracks.append(dict(element_id=target, keys=clean_keys))
        result.append(dict(id=clip_id, name=name, kind=kind, duration_seconds=duration,
                           loop=clip['loop'], tracks=sorted(clean_tracks, key=lambda row: row['element_id'])))
    return sorted(result, key=lambda row: row['id'])
