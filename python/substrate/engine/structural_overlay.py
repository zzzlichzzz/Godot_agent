"""Owned native editor preparation; only the B funnel writes the real project."""
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
import uuid
from pathlib import Path
from dataclasses import dataclass
from python.kernel.animation_paths import property_track_path
from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy, normalize_rel
from .overlay_links import (check_reference_asset, check_saved_links,
                            reference_sources, relative_node_port_lines, restore_link_uids, saved_links)
from .overlay_plugins import HARNESS_CONFIG, OverlaySettings
from .overlay_autoloads import AutoloadRemoval, removes_only
from .overlay_profile import editor_environment
from .native_refusals import explanation, hint as refusal_hint
from .overlay_scripts import (check_scene, inputs as isolated_inputs, inspect_scripts,
                              saved_interface, without_surrogate_uids)
from .overlay_resources import local_resources, saved_slots
from .overlay_roots import check_children, placeholder, project_children

SKIP = {'.godot', '.git', 'addons', '.agent_history', 'node_modules', '__pycache__', '_t1_overlay'}
CODES = ('.gd', '.gdc', '.cs', '.res', '.scn', '.gdextension', '.pck')
ASSETS = {'.godot', '.tscn', '.tres', '.png', '.jpg', '.jpeg', '.webp', '.svg', '.wav', '.ogg', '.mp3', '.ttf', '.otf', '.gdshader', '.gd'}
TIMEOUT = 120
MAX_BYTES = 32 * 1024 * 1024

# Keep the trusted observers' core -> native relative references intact.
SDK_FILES = {
    'native/agent_scene_executor.gd': 'native/agent_scene_executor.gd',
    'native/agent_resource_executor.gd': 'native/agent_resource_executor.gd',
    'agent_project_settings_executor.gd': 'native/agent_project_settings_executor.gd',
    'harness.gd': 'core/structural_overlay.gd',
    'core/resource_observer.gd': 'core/resource_publication_observer.gd',
    'core/scene_properties.gd': 'core/scene_property_adapter.gd',
}

def plain(path):
    for current in (path, *path.parents):
        if not current.exists() and not current.is_symlink(): continue
        value = current.lstat()
        if stat.S_ISLNK(value.st_mode) or getattr(value, 'st_file_attributes', 0) & 0x400:
            raise AppError('denied', 'linked overlay storage запрещён')

def contains(root, path):
    try: path.relative_to(root); return True
    except ValueError: return False


def check_inputs(project, expected, *, except_target=None):
    for name, raw in expected.items():
        if name == except_target: continue
        path = project / name
        plain(path)
        if not path.is_file() or path.stat().st_size != len(raw) or path.read_bytes() != raw:
            raise AppError('conflict', 'неожиданный structural asset effect')


def walk_values(value, reference_only=()):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == 'source_scene' and value.get('op') == 'instantiate_scene' and item[6:] in reference_only: continue
            if key != 'summary': yield from walk_values(item, reference_only)
    elif isinstance(value, list):
        for item in value: yield from walk_values(item, reference_only)
    else: yield value


@dataclass(frozen=True)
class _OverlayInputs:
    before: dict
    sources: set
    interfaces: dict
    scalars: bool
    settings: OverlaySettings
    removal: AutoloadRemoval | None
    inputs: dict
    original_uids: dict
    retained: list
    layout: object
    linked_scripts: dict


class EngineOverlay:
    files = None
    def __init__(self, project, state, addon, *, godot_bin=None, runner=None, script_interface=None):
        self.project = Path(os.path.abspath(project)); self.state = Path(os.path.abspath(state))
        self.addon = Path(os.path.abspath(addon))
        self.godot_bin = godot_bin if godot_bin is not None else os.environ.get('GODOT_AGENT_GODOT_BIN', '')
        self.runner = runner or subprocess.run
        self.script_interface = script_interface
        self.last_report = None
        self.last_dependencies = {}

    def _target(self, action):
        kind = action.get('action'); key = 'resource' if kind == 'edit_resource' else 'scene'
        target = 'res://project.godot' if kind == 'edit_project_settings' else action.get(key)
        rel = target[6:] if isinstance(target, str) and target.startswith('res://') else ''
        if not rel or not PathPolicy(self.project).can_read(rel) or any(p in SKIP for p in Path(rel).parts) or ':' in rel or '\\' in rel:
            raise AppError('denied', 'structural target вне разрешённого проекта')
        if kind not in ('create_scene', 'edit_scene', 'edit_resource', 'edit_project_settings'):
            raise AppError('invalid_input', 'неизвестное structural действие')
        scripts = {op.get('script') for op in action.get('operations', []) if op.get('op') == 'attach_script'}
        if kind == 'create_scene': scripts.add(action.get('root', {}).get('script'))
        for value in walk_values(action):
            if isinstance(value, str) and value.lower().endswith(CODES) and not (value.endswith('.gd') and value in scripts):
                raise AppError('denied', 'executable/binary structural dependency не изолирована')
        return rel

    def _references(self, rel, raw, *, reference_only=False, deferred=()):
        suffix = Path(rel).suffix.lower()
        shader = suffix == '.gdshader' or (reference_only and suffix == '.gdshaderinc')
        if rel == 'project.godot': raw = OverlaySettings.capture(raw).project
        if suffix in ('.tscn', '.tres'):
            (check_reference_asset if reference_only else check_scene)(rel, raw)
        if rel == 'project.godot' and re.search(rb'(?im)^\s*\[autoload\]', raw):
            raise AppError('denied', 'autoload structural проект не изолирован')
        if suffix not in ('.tscn', '.tres', '.godot') and not shader: return
        node_ports = relative_node_port_lines(raw) if suffix == '.tscn' else ()
        for index, line in enumerate(raw.splitlines()):
            if index in node_ports or (deferred and line.strip() in deferred): continue
            # A one-letter node (A:visible) resembles a drive only outside a typed track slot.
            if suffix == '.tres' and (track := re.fullmatch(rb'tracks/\d+/path = NodePath\("([^"]+)"\)', line)):
                if property_track_path(track[1].decode('utf-8', 'strict')): continue
            for m in re.finditer(rb'"([^"\r\n]*)"', line):
                value = m[1].decode('utf-8', 'strict')
                path_field = line.lstrip().startswith(b'[ext_resource') and re.search(rb'\bpath\s*=\s*$', line[:m.start()])
                if value.startswith('uid://') and not shader and not path_field: continue
                if (shader or path_field) and '://' not in value and not re.match(r'^[/\\]|^[A-Za-z]:', value):
                    if normalize_rel(value) != value: raise AppError('denied', 'некорректная относительная ссылка Godot')
                    value = 'res://'+(Path(rel).parent/value).as_posix()
                if value.startswith('res://'):
                    name = value[6:]
                    self._safe_asset(name, reference_only=reference_only, origin=(rel, index + 1))
                    # --editor never runs the main scene; set_main_scene supplies its new target via the action.
                    if rel != 'project.godot' or not re.match(rb'^\s*run/main_scene\s*=', line): yield name
                elif ('://' in value or value.startswith(('/', './', '../')) or value == '..' or '\\' in value
                      or re.match(r'^[A-Za-z]:', value) or value.lower().endswith(('.cfg', *CODES))):
                    raise AppError('denied', 'external/encoded engine reference запрещён')

    def _safe_asset(self, rel, *, reference_only=False, origin=None):
        suffix = Path(rel).suffix.lower()
        supported = suffix in ASSETS or (reference_only and suffix == '.gdshaderinc')
        if (not rel or normalize_rel(rel) != rel or ':' in rel or '\\' in rel or not PathPolicy(self.project).can_read(rel)
                or any(p.casefold() in SKIP for p in Path(rel).parts)
                or (suffix == '.gd' and not rel.endswith('.gd'))
                or (rel != 'project.godot' and suffix == '.godot')):
            raise AppError('denied', 'недопустимая зависимость structural операции')
        if not supported:
            # Report the checked source, never the untrusted reference or source text.
            if origin and suffix in ('.gdshaderinc', '.glsl'):
                source, line = origin
                include = suffix == '.gdshaderinc'
                reason = 'loaded_shader_include' if include else 'unsupported_shader'
                message = ('.gdshaderinc допускается только в незагружаемых зависимостях.' if include else
                           'Изолированный предпросмотр не поддерживает зависимость .glsl.')
                raise AppError('denied', message, hint='Проверьте ссылку в указанной строке и правку сцены в Godot.',
                               details=dict(isolation_reason=reason, source='res://' + source, line=line))
            raise AppError('denied', 'недопустимая зависимость structural операции')

    def _capture(self, action, target, sources, *, interfaces=None, scalars=False):
        pending = {'project.godot'} | {v[6:] for v in walk_values(action, sources)
                                       if isinstance(v, str) and v.startswith('res://')}
        captured = {}; graph = {}; total = 0; saved = {}

        def walk(pending, *, reference_only):
            nonlocal total
            while pending:
                rel = pending.pop()
                if rel in captured: continue
                self._safe_asset(rel, reference_only=reference_only); path = self.project/rel; plain(path)
                if action['action'] == 'create_scene' and rel == target: continue
                if not path.is_file(): raise AppError('invalid_input', 'Не найден файл structural операции: res://'+rel)
                if path.stat().st_size > MAX_BYTES-total or len(captured) >= 4096:
                    raise AppError('invalid_input', 'structural snapshot превышает лимит')
                raw = self.files.read_raw(rel) if self.files else path.read_bytes(); total += len(raw)
                if total > MAX_BYTES: raise AppError('invalid_input', 'structural snapshot превышает лимит')
                captured[rel] = raw
                deferred = saved_links(action, raw, scalars=scalars) if rel == target and action['action'] == 'edit_scene' else {}
                saved.update(deferred)
                # A remove-only preview loads a blank project, never the original settings or their dependencies.
                if rel == 'project.godot' and removes_only(action):
                    required = set()
                else:
                    required = set(self._references(rel, raw, reference_only=reference_only, deferred=deferred))
                graph[rel] = required | {link.path for link in deferred.values()}
                pending.update(required - captured.keys())

        walk(pending, reference_only=False)
        loaded = set(captured)
        if interfaces is None:
            interfaces = inspect_scripts(captured, self.script_interface)
        dependencies = set()
        for name, interface in interfaces.items():
            required = interface.type_dependencies | interface.resource_dependencies
            dependencies.update(required)
            graph[name].update(required)
        walk((sources | dependencies | {link.path for link in saved.values()}) - loaded, reference_only=True)
        return captured, loaded, graph, interfaces, saved

    def _run(self, argv, project):
        phase = 'import' if '--import' in argv else 'prepare'
        try:
            env = editor_environment(self.godot_bin, project)
            result = self.runner([str(self.godot_bin), *map(str, argv)], shell=False, timeout=TIMEOUT,
                                 cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, env=env)
        except subprocess.TimeoutExpired:
            raise AppError('unavailable', 'Истекло время ожидания Godot при подготовке предпросмотра.',
                           hint='Проверьте, завершается ли импорт или подготовка в выбранном редакторе.',
                           details=dict(phase=phase, reason='timeout')) from None
        except OSError:
            raise AppError('unavailable', 'Не удалось запустить Godot для предпросмотра.',
                           hint='Проверьте путь к редактору в GODOT_AGENT_GODOT_BIN и права на запуск.',
                           details=dict(phase=phase, reason='start_failed')) from None
        if result.returncode != 0:
            raise AppError('unavailable', 'Godot завершился с ошибкой при подготовке предпросмотра.',
                           hint='Проверьте локальный журнал редактора и код завершения. План не создан.',
                           details=dict(phase=phase, reason='nonzero_exit', exit_code=result.returncode))

    def _check_instance_dependencies(self, pending, target, graph):
        seen = set()
        while pending:
            rel = pending.pop()
            if os.path.normcase(rel) == os.path.normcase(target):
                raise AppError('invalid_input', 'Вставка PackedScene создаёт цикл зависимости сцен.')
            if rel not in seen:
                seen.add(rel)
                pending.update(graph[rel])

    def prepare(self, action):
        self.last_dependencies = {}
        rel = self._target(action); plain(self.state)
        if any(contains(root, other) or contains(other, root) for root, other in ((self.project, self.state), (self.addon, self.state))):
            raise AppError('denied', 'overlay state должен быть внешним')
        if not self.godot_bin or not Path(self.godot_bin).is_absolute():
            raise AppError('unavailable', 'задайте абсолютный GODOT_AGENT_GODOT_BIN')
        snapshot = self._prepare_inputs(action, rel)
        target = self.project / rel; plain(target)
        exists=lambda: self.files.exists(rel) if self.files else target.exists()
        if action['action'] == 'create_scene' and exists(): raise AppError('conflict', 'create_scene target уже существует')
        self.state.mkdir(parents=True, exist_ok=True); plain(self.state); self.last_report = None
        with tempfile.TemporaryDirectory(prefix='structural-', dir=self.state) as folder:
            scratch = Path(folder); project = scratch / 'project'; project.mkdir()
            staged, response = self._execute(action, snapshot, scratch, project)
            # Reuse the guarded type paths; a byte change already invalidates the plan.
            current = self._capture(action, rel, snapshot.sources, interfaces=snapshot.interfaces,
                                    scalars=snapshot.scalars)[0]
            if current != snapshot.before or (exists() and rel not in snapshot.before):
                raise AppError('conflict', 'проект изменился во время structural prepare')
            after, preview, result = self._verified_output(action, rel, response, project, staged)
            return self._restore(action, rel, snapshot, after, preview, result, staged)

    def _prepare_inputs(self, action, rel):
        sources = reference_sources(action)
        # Keep the full interface for ordinary native and script properties.
        # Only a refused @tool can require the narrower, untouched-link proof.
        scalars = False
        try:
            snapshot = self._capture(action, rel, sources)
        except AppError as error:
            if (action['action'] != 'edit_scene' or error.kind != 'denied'
                    or error.details.get('isolation_reason') != 'tool'):
                raise
            scalars = True
            snapshot = self._capture(action, rel, sources, scalars=True)
        before, loaded, graph, interfaces, saved = snapshot
        if 'project.godot' not in before: raise AppError('invalid_input', 'project.godot отсутствует')
        if action['action'] != 'create_scene' and rel not in before: raise AppError('invalid_input', 'structural target отсутствует')
        instances = {op['source_scene'][6:] for op in action['operations'] if op['op'] == 'instantiate_scene'}
        saved_by_path = {link.path: link for link in saved.values()}
        self._check_instance_dependencies(instances | saved_by_path.keys(), rel, graph)
        removal = AutoloadRemoval.capture(before[rel], action) if removes_only(action) else None
        settings = OverlaySettings(b'config_version=5\n') if removal else OverlaySettings.capture(before['project.godot'])
        inputs = {name: before[name] for name in loaded}
        inputs['project.godot'] = settings.project
        inputs = isolated_inputs(inputs, self.addon, interfaces, before)
        original_uids, retained, layout, linked_scripts = self._placeholders(
            action, rel, before, loaded, sources, saved_by_path, inputs)
        return _OverlayInputs(before, sources, interfaces, scalars, settings, removal, inputs,
                              original_uids, retained, layout, linked_scripts)

    def _placeholders(self, action, rel, before, loaded, sources, saved_by_path, inputs):
        loaded_identities = {os.path.normcase(name) for name in loaded}
        original_uids = {}; retained = []; linked_scripts = {}
        layout = None
        resources = local_resources(before.get(rel, b''))
        for name in sources | saved_by_path.keys():
            if os.path.normcase(name) not in loaded_identities:
                saved_link = saved_by_path.get(name)
                slots = saved_slots(saved_link, resources) if saved_link else {}
                inputs[name], uid, script, root_type = placeholder(name, before, slots)
                if saved_link and saved_link.inherited_root:
                    children, layout = project_children(before[name], before[rel], action['operations'])
                    inputs[name] += children
                if slots:
                    script_rel = script[6:]
                    stub = saved_interface(self.script_interface, before, script_rel, root_type, slots, self.addon)
                    if os.path.normcase(script_rel) in loaded_identities or (script_rel in inputs and inputs[script_rel] != stub):
                        raise AppError('denied', 'Сохранённое поле требует другого загруженного интерфейса.')
                    inputs[script_rel] = stub
                if saved_link and saved_link.nodes:
                    if saved_link.uid and saved_link.uid != uid:
                        raise AppError('conflict', 'UID сохранённого PackedScene не совпадает с источником: res://' + name)
                    uid = saved_link.uid
                    retained.append(saved_link)
                original_uids[b'res://' + name.encode('utf-8')] = uid
                if script:
                    linked_scripts['res://' + name] = script
        return original_uids, retained, layout, linked_scripts

    def _execute(self, action, snapshot, scratch, project):
        inputs, removal, settings = snapshot.inputs, snapshot.removal, snapshot.settings
        linked_scripts, interfaces = snapshot.linked_scripts, snapshot.interfaces
        staged = dict(inputs)
        for destination, source in SDK_FILES.items():
            staged['_t1_overlay/' + destination] = (self.addon / 'editor' / source).read_bytes()
        for name, raw in staged.items():
            copied = project / name; copied.parent.mkdir(parents=True, exist_ok=True); copied.write_bytes(raw)
        request, response = scratch / 'action.json', scratch / 'response.json'; native = dict(action)
        if removal:
            native['_present_autoloads'] = removal.names
        if native['action'] == 'create_scene': native['_create_action_id'] = uuid.uuid4().hex
        if native['action'] in ('create_scene', 'edit_scene'):
            native['_linked_root_scripts'] = linked_scripts
            native['_node_port_aliases'] = {'res://' + name: aliases for name, interface in interfaces.items()
                                            if (aliases := interface.node_port_aliases)}
        self._run(['--headless', '--editor', '--import', '--path', project], project)
        # --editor --script would replace the editor's main loop with a second SceneTree.
        check_inputs(project, staged)
        config = '_t1_overlay/plugin.cfg'
        for path in (project / config, request, response):
            plain(path)
            if path.exists(): raise AppError('conflict', 'Посторонний файл при подготовке предпросмотра.')
        staged[config] = HARNESS_CONFIG
        staged['project.godot'] = settings.registered()
        with (project / config).open('xb') as stream: stream.write(HARNESS_CONFIG)
        (project / 'project.godot').write_bytes(staged['project.godot'])
        with request.open('x', encoding='utf-8') as stream:
            json.dump(native, stream, ensure_ascii=False, allow_nan=False)
        self._run(['--headless', '--editor', '--path', project, '--max-fps', '60', '--quit-after', '1200',
                   '--', request, response], project)
        return staged, response

    def _verified_output(self, action, rel, response, project, staged):
        plain(response)
        if not response.is_file() or response.stat().st_size > MAX_BYTES: raise AppError('unavailable', 'нет ограниченного structural response')
        try: report = json.loads(response.read_bytes())
        except (ValueError, UnicodeError): raise AppError('unavailable', 'некорректный structural response') from None
        self.last_report = report
        if not isinstance(report, dict) or not isinstance(report.get('preview'), dict) or not isinstance(report.get('result'), dict):
            raise AppError('unavailable', 'некорректная structural envelope')
        preview, result = report['preview'], report['result']
        check_inputs(project, staged, except_target=rel)
        if preview.get('ok') is not True or result.get('ok') is not True:
            failure = preview if preview.get('ok') is not True else result
            code, message = explanation(action['action'],failure.get('code'))
            raise AppError('invalid_input', message, hint=refusal_hint(action['action'], code),
                           details={'native_code': code,'structural_action':action['action']})
        output = project / rel; plain(output)
        if not output.is_file() or output.stat().st_size > MAX_BYTES: raise AppError('unavailable', 'нет ограниченного native target')
        after = output.read_bytes(); digest = hashlib.sha256(after).hexdigest()
        key = 'resource_hash' if action['action'] == 'edit_resource' else 'project_hash' if action['action'] == 'edit_project_settings' else 'scene_hash'
        if result.get(key) != digest: raise AppError('conflict', 'native target hash не подтверждён')
        return after, preview, result

    def _restore(self, action, rel, snapshot, after, preview, result, staged):
        inputs, before = snapshot.inputs, snapshot.before
        original_uids, retained, layout = snapshot.original_uids, snapshot.retained, snapshot.layout
        settings, removal = snapshot.settings, snapshot.removal
        scripted = any(name.endswith('.gd') for name in inputs)
        if scripted:
            after = without_surrogate_uids(after)
        if original_uids:
            after = restore_link_uids(after, original_uids)
        if retained:
            check_saved_links(after, retained, before[rel])
        if layout is not None:
            check_children(after, layout)
        # Guard the snapshot, including saved and transitive references. A scalar
        # edit can load a material even when no operation names that material.
        asset_inputs = action['action'] in ('create_scene', 'edit_scene', 'edit_resource') and any(
            name not in (rel, 'project.godot') for name in before)
        if scripted or asset_inputs:
            self.last_dependencies = {name: raw for name, raw in before.items() if name != rel}
        if rel == 'project.godot':
            if removal:
                removal.verify(preview, result)
            if result.get('already_satisfied') is True:
                if after != staged[rel]: raise AppError('conflict', 'Настройки изменились без операции сохранения.')
                after = before[rel]
            else:
                after = settings.restore(after)
                if removal:
                    after = removal.after
        files = [] if before.get(rel) == after else [dict(path='res://' + rel, before_bytes=before.get(rel), after_bytes=after)]
        warnings = ['Структура и ссылки проверены без исполнения исходных скриптов; игровая логика не проверялась.'] if scripted else []
        if original_uids:
            warnings.append('Некоторые PackedScene проверены только как ссылки; их содержимое не загружалось.')
        return files, warnings
