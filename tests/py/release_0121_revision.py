"""Exact outer release proofs; retain every historical source and corpus pin."""
import hashlib
import json
from pathlib import Path


SCENE = 'python/substrate/editing/scene_actions.py'
TRANSACTION = 'python/substrate/editing/transaction_actions.py'
OVERLAY = 'editor/core/structural_overlay.gd'
RESOURCE = 'editor/native/agent_resource_executor.gd'
SPATIAL = 'editor/core/scene_property_adapter.gd'
BOOTSTRAP = 'python/runtime/bootstrap.py'
ROOT = Path(__file__).resolve().parents[2]
SCENE_PLAN = json.loads((ROOT / 'fixtures/corpus/scene_model/scene_plan_revision.json').read_bytes())
EDITOR_CONTEXT = {
    BOOTSTRAP: {
        'before_commit': '8ab49cd2eb8c23419103d681bc77d2e3ab464b5b',
        'before': [13564, '6f88e11763fb63ea174b49c6c46843a659827141abbc500f393fb3f5b107899b'],
        'after': [13677, 'c22af9171d2e1a557cf858c16ef0b1d14f3e1c52108be6f2dd0e2d8122aa49cb'],
        'reverse': [
            [85, 86, '            "editor": EditorClient()}\n'],
            [123, 125, "            with self._context_request() if tool == 'context' else nullcontext():\n"],
        ],
    },
}
COMPOSITION = {
    BOOTSTRAP: {
        'before_commit': '7d876b6f0e58904ed2ec827fefa8933911f74d55',
        'before': [13281, '440c6911133766670b90e085f4ec78304743b3daf3115d1ae977b14ee5a44748'],
        'after': [13564, '6f88e11763fb63ea174b49c6c46843a659827141abbc500f393fb3f5b107899b'],
        'reverse': [
            [68, 68, '    from python.formats.tscn import parent_first\n'],
            [80, 81, '                engine_overlay=EngineOverlay(project_root, state, AGENT_DIR, script_interface=project_interface),\n'
                     '                node_order=parent_first),\n'],
            [97, 98, "    ports['native_planner'].rewrite_csharp = ports['librarian'].rewrite_csharp = rewrite_csharp\n"],
            [140, 142, '                allow_addons=False, allow_self_edit=False, state_dir=None, *, local_editor=False):\n'],
            [155, 157, ''],
            [176, 181, ''],
        ],
    },
}
CSHARP_PATCH = {
    BOOTSTRAP: {
        'before': [13081, '525d58b9debf62c6c9ab5422c89d9395f08118cedb085ad02ba1a795249fdff0'],
        'after': [13281, '440c6911133766670b90e085f4ec78304743b3daf3115d1ae977b14ee5a44748'],
        'before_commit': 'f5242c971e830cd577b6a4e4f31cd5e95ed993b3',
        'reverse': [
            [97, 98, '    from python.runtime.rename_bindings import complete\n'],
            [99, 101, ''],
        ],
    },
    TRANSACTION: {
        'before': [20306, 'd9006d2b0a567983d43e3e684131cd4301927466dfabcdddfe26c97331d49150'],
        'after': [20186, 'afa9d0dc709f7eff4d173bed2fc40448a70a413d29c5347e98b7abff86c54ed2'],
        'before_commit': 'baf49604e8c90865fdec761761eb571355651621',
        'reverse': [
            [14, 15, ''],
            [207, 209, '            try:\n'
                       '                text = item["after_bytes"].decode("utf-8-sig").replace("\\r\\n", "\\n")\n'
                       '            except UnicodeDecodeError:\n'],
            [210, 211, '            if (count := text.count(operation["search"])) != 1:\n'],
            [214, 214, '            candidate = text.replace(operation["search"], operation["replace"], 1).encode("utf-8")\n'],
        ],
    },
}
REVISIONS = {
    BOOTSTRAP: {
        'before': [12991, '762b59374304cd5b7e5d66bb63ecf84b213d87de3ffdc94243ed617e1db753b2'],
        'after': [13081, '525d58b9debf62c6c9ab5422c89d9395f08118cedb085ad02ba1a795249fdff0'],
        'before_commit': '20232271bececf2ad50aa58e6c5fd014efcfa784',
        'reverse': [
            [68, 69, ''],
            [81, 83, '                engine_overlay=EngineOverlay(project_root, state, AGENT_DIR, script_interface=project_interface)),\n'],
        ],
    },
    SPATIAL: {
        'before': [17266, '5ebc3239f7029ed78f3f6acc26608681defcc090b4b71f1eb477ed8c9af0401e'],
        'after': [19038, 'c3b1787dfdd1e3ad93aae197f207655a7fb96efe3108dd3c498473751624a9a3'],
        'before_commit': 'd7536fa865df7e45fa4fe0da78feccef448ade65',
        'reverse': [
            [1, 2, '# ADR-0115/0139: native position setters persist through offsets or transform.\n'],
            [6, 7, 'var _spatial_position_targets: Array[Node3D] = []\n'],
            [135, 137, ''],
            [170, 171, '\tvar stored := false\n\tfor info in node.get_property_list():\n'
                       '\t\tif str(info.get("name", "")) == "transform":\n'
                       '\t\t\tvar usage := int(info.get("usage", 0))\n'
                       '\t\t\tstored = int(info.get("type", TYPE_NIL)) == TYPE_TRANSFORM3D \\\n'
                       '\t\t\t\t\tand (usage & PROPERTY_USAGE_STORAGE) != 0 and (usage & PROPERTY_USAGE_READ_ONLY) == 0\n'
                       '\t\t\tbreak\n\tif not stored:\n'],
            [185, 187, '\tif not _spatial_position_targets.has(node):\n\t\t_spatial_position_targets.append(node)\n'],
            [188, 220, ''],
            [306, 308, '\t\t\tif field == "position" and (node is Node3D or node is Control):\n'],
            [321, 322, '\t_spatial_position_targets.clear()\n'],
            [327, 328, '\tvar spatials := _spatial_position_targets.duplicate()\n'],
            [332, 333, '\t_spatial_position_targets.clear()\n'],
        ],
    },
    RESOURCE: {
        'before': [32576, 'e56466e266dd98525d79f1f7efe200f316b5621e3468b9e62d71770cd56555e2'],
        'after': [33154, '60c79a223236ffb0f52a70b77e0ccb9c407be1b604fbb36851a3ef1656d7732b'],
        'before_commit': 'fc816b7f7d5a235cce43019818f9b6055eb919e9',
        'reverse': [
            [54, 55, '\tvar uid_before := ResourceLoader.get_resource_uid(path)\n'],
            [64, 66, '\tif uid_before != ResourceUID.INVALID_ID:\n'
                     '\t\tvar uid_error := ResourceSaver.set_uid(temporary_path, uid_before)\n'],
            [69, 77, ''],
            [95, 96, '\tvar validated := _validate_saved_resource(path, action, uid_before)\n'],
        ],
    },
    SCENE: {
        'before': [17866, '428e6d98a8d81badb65981e5fe8c50541800102b6a892da79d53287375025f1c'],
        'after': [20224, '669a6581226b3a4d10712c222ddfa8d16bff19f3809f84dfeb0c63b110a8398a'],
        'before_commit': '463b162ae58a97d3f99a9e78e99b40c853489750',
        'reverse': [
            [13, 15, 'from project_tools import _resolve_safe_path, can_write_project_path\n'],
            [95, 118, ''],
            [122, 123, '    if kind not in _SCALAR_TYPES and kind not in _VARIANT_ARITY:\n'],
            [142, 146, ''],
            [179, 183, ''],
            [184, 185, '                "property": prop, "value": normalize_variant(raw["value"])}\n'],
            [264, 268, ''],
        ],
    },
    TRANSACTION: {
        'before': [20130, '0ce3f0146530451f010af50105aa6dfcd74ef4660a7955894342e40ed1f4c112'],
        'after': [20306, 'd9006d2b0a567983d43e3e684131cd4301927466dfabcdddfe26c97331d49150'],
        'before_commit': 'b1b971180b050b2f17d82b176927ce427086478e',
        'reverse': [
            [14, 14, '\n'],
            [63, 64, 'def _canonical(project_root, value, allow_addons,\n'
                      '               allow_self_edit=False, addon_dir=None):\n'],
            [66, 68, '        raise TransactionError("Некорректный или запрещённый путь: %s" % path)\n'],
            [77, 79, '        raise TransactionError("project.godot изменяется только через edit_project_settings")\n'],
        ],
    },
    OVERLAY: {
        'before': [3342, '2cda5ad218375e6c7bec6d4d75f19df3abfc20098dee6678ba114ba10d0f45f5'],
        'after': [3606, '2fb2f0c581bcf0a3b4603b38354a3e95e220abda01ab02a0a5be5771448e3cc2'],
        'before_commit': 'e5f5584f54d03db1bbf66ae3fdbb6ff1f1cee46f',
        'reverse': [[35, 39, '']],
    },
}


def before_0121(path, raw):
    raw = _reverse(EDITOR_CONTEXT, path, raw,
                   'Unreviewed context endpoint: ', 'Historical context preimage drifted: ')
    raw = _reverse(COMPOSITION, path, raw,
                   'Unreviewed composition endpoint: ', 'Historical composition preimage drifted: ')
    raw = _reverse(CSHARP_PATCH, path, raw,
                   'Unreviewed C# patch source endpoint: ',
                   'Historical C# patch source preimage drifted: ')
    raw = _reverse(SCENE_PLAN, path, raw,
                   'Unreviewed scene-plan source endpoint: ',
                   'Historical scene-plan source preimage drifted: ')
    return _reverse(REVISIONS, path, raw,
                    'Unreviewed release source endpoint: ',
                    'Historical release source preimage drifted: ')


def _reverse(revisions, path, raw, endpoint_error, preimage_error):
    if path not in revisions:
        return raw
    spec = revisions[path]
    if [len(raw), hashlib.sha256(raw).hexdigest()] != spec['after']:
        raise ValueError(endpoint_error + path)
    lines = raw.decode('utf-8').splitlines(keepends=True)
    for start, end, previous in reversed(spec['reverse']):
        lines[start:end] = [previous]
    previous = ''.join(lines).encode('utf-8')
    if [len(previous), hashlib.sha256(previous).hexdigest()] != spec['before']:
        raise ValueError(preimage_error + path)
    return previous
