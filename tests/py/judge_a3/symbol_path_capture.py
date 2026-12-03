"""Reversible metadata-only transport for exact pinned A3 symbol plans."""
from copy import deepcopy
from hashlib import sha256
import json

from .observations import CORPUS


MANIFEST_PIN = (17342, '21a6ebed5c61d0eb85365e2cf359b0ef5daf33656dd6e642c5bf01c1fb59cfe1')
CATALOG_PIN = (28331, '45d300c2865952d22f65851aa5ddd131b9d651c1e5a8adb1cef94703c990d83c')
COMMON_FILES = ('src/combatant.gd', 'src/control.gd', 'fight.tscn')
CLASS_FILES = ('src/combatant.gd', 'src/control.gd')
MEMBER_FILES = ('src/combatant.gd', 'fight.tscn')
DECLARATION_FILE = ('src/combatant.gd',)
CHILD_FILES = ('src/child.gd',) + COMMON_FILES
UNVERIFIED_FILES = ('src/combatant.gd', 'src/control.gd', 'src/unknown.gd', 'fight.tscn')
PATH_SUFFIXES = {
    'kind-function': COMMON_FILES,
    'kind-class_name': CLASS_FILES,
    'kind-signal': MEMBER_FILES,
    'kind-variable': MEMBER_FILES,
    'kind-const': DECLARATION_FILE,
    'kind-enum': DECLARATION_FILE,
    'kind-enum_member': DECLARATION_FILE,
    'search-comments': COMMON_FILES,
    'unknown-probable-False': COMMON_FILES,
    'unknown-strict-True': UNVERIFIED_FILES,
    'unknown-probable-True': UNVERIFIED_FILES,
    'dynamic-probable': COMMON_FILES,
    'class-API-string': CLASS_FILES + ('src/instantiate.gd',),
    'class-ordinary-string': CLASS_FILES,
    'override': CHILD_FILES,
    'override-self-call': CHILD_FILES,
    'grandchild': ('src/child.gd',) + CLASS_FILES + ('src/grandchild.gd', 'fight.tscn'),
    'subclass-typed': ('src/child.gd',) + CLASS_FILES + ('src/other.gd', 'fight.tscn'),
    'relative-extends': CHILD_FILES,
    'allowed-addon-override': COMMON_FILES,
    'nested-foreign-scope': COMMON_FILES,
    'local-variable': DECLARATION_FILE,
    'nested-member': DECLARATION_FILE,
    'class-foreign-local-warning': CLASS_FILES,
    'class-file-move': COMMON_FILES + ('src/load.gd',),
    'variable-instanced-scene': MEMBER_FILES + ('instance.tscn',),
    'CRLF': COMMON_FILES,
    'BOM': COMMON_FILES,
    'locator-correct-column': COMMON_FILES,
    'excluded-one-usage': MEMBER_FILES,
    'excluded-invalid': COMMON_FILES,
    'schema-coerced-mode': COMMON_FILES,
    'schema-nullable-boolean': COMMON_FILES,
}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def validated_suffixes(case):
    ident = case.get('id') if isinstance(case, dict) else None
    if not isinstance(ident, str) or ident not in PATH_SUFFIXES:
        raise ValueError('Unknown A3 symbol metadata capture')
    contents = []
    for name, expected in (('manifest.json', MANIFEST_PIN), ('catalog.json', CATALOG_PIN)):
        raw = (CORPUS / name).read_bytes()
        if (len(raw), sha256(raw).hexdigest()) != expected:
            raise ValueError('Changed A3 symbol capture provenance')
        contents.append(json.loads(raw))
    manifest, catalog = contents
    originals = [row for row in catalog['cases'] if row.get('id') == ident]
    if len(originals) != 1 or canonical(case) != canonical(originals[0]):
        raise ValueError('Changed A3 symbol capture input')
    raw = (CORPUS / 'observations' / (ident + '.json')).read_bytes()
    pin = dict(bytes=len(raw), sha256=sha256(raw).hexdigest(),
               LF=raw.count(b'\n'), CRLF=raw.count(b'\r\n'))
    if pin != manifest['observations'][ident]:
        raise ValueError('Changed A3 symbol capture observation')
    return PATH_SUFFIXES[ident]


def transport_symbol_metadata(case, observation, *, source_separator, target_separator):
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('Unsupported A3 metadata separator')
    suffixes = validated_suffixes(case)
    if (not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'}
            or not isinstance(observation['result'], dict)):
        raise ValueError('Not an A3 symbol observation')
    result = deepcopy(observation)
    for key in ('prepare_rename', 'prepare_rename_again'):
        prepared = result['result'].get(key)
        if (not isinstance(prepared, dict) or 'error' in prepared
                or not isinstance(prepared.get('kind'), str)
                or not isinstance(prepared.get('files'), list)
                or len(prepared['files']) != len(suffixes)):
            raise ValueError('Not the declared A3 symbol plan carrier')
        for patch, suffix in zip(prepared['files'], suffixes):
            source = source_separator.join(('<sandbox>', 'project', *suffix.split('/')))
            if (not isinstance(patch, dict) or patch.get('path') != 'res://' + suffix
                    or patch.get('absolute') != source):
                raise ValueError('Unexpected A3 symbol metadata path')
            patch['absolute'] = target_separator.join(('<sandbox>', 'project', *suffix.split('/')))
    return result
