"""Offline executable entrypoint matching the frozen launcher's zero arguments."""
import argparse
import configparser
import json
import os
from pathlib import Path
import re
import secrets
import sys
from python.substrate.xdg_paths import data_home
from python.runtime import launcher_engine
from python.runtime.launcher_engine import ordinary
from python.substrate.fs.godot_io import GodotFiles, MissingGodot, engine

def policy_agent_dir(source_root):
    """Bind consent to the installed addon, never onefile's temporary resources."""
    if not getattr(sys, 'frozen', False):
        return str(source_root)
    executable = Path(sys.executable).resolve()
    for parent in executable.parents:
        if parent.name == 'dist' and parent.parent.name == 'python':
            return str(parent.parent.parent)
        if parent.parent.name == 'addons':
            return str(parent)
    # A standalone candidate has no addon layout: protect its own directory.
    return str(executable.parent)

def safe_name(value):
    if (not value or value in ('.','..') or value[-1] in ('.',' ') or
        re.search(r'[<>:"/\\|?*\x00-\x1f]',value) or value.split('.')[0].upper() in
        {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}):
        raise ValueError('Ambiguous Godot userdata name; use explicit --state')
    return value

def bound_project(executable):
    exe=Path(executable).absolute();ordinary(exe)
    addons=[p for p in exe.parents if p.parent.name=='addons' and (p.parent.parent/'project.godot').is_file()]
    if len(addons)!=1:raise ValueError('Exe must belong to one addon deployment')
    addon=addons[0];project=addon.parent.parent
    manifest=addon/'plugin.cfg';ordinary(manifest);ordinary(project/'project.godot')
    if not manifest.is_file() or manifest.stat().st_size>65536:raise ValueError('No addon manifest')
    cfg=configparser.ConfigParser(interpolation=None)
    try:cfg.read_string(manifest.read_text('utf-8-sig'))
    except configparser.Error:raise ValueError('Invalid addon manifest') from None
    if cfg.get('plugin','script',fallback='')!='"editor/native/agent_entry.gd"':raise ValueError('Not the Godot Agent deployment')
    return project

def use_selected_editor(executable, value, environ):
    editor=launcher_engine.editor_identity(value.strip().strip('"'),bound_project(executable))
    environ[launcher_engine.ENGINE_ENV]=editor['path']

def bind_cli_editor(raw, project, environ):
    if raw:
        editor=launcher_engine.editor_identity(raw,project)
        environ[launcher_engine.ENGINE_ENV]=editor['path']

def configuration(argv,executable,environ):
    parser=argparse.ArgumentParser(description='Godot Agent owned HTTP executable')
    parser.add_argument('--project');parser.add_argument('--state');parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--panel-state', type=Path)
    parser.add_argument('--godot-bin')
    args=parser.parse_args(argv)
    if args.panel_state is not None:
        if (sys.platform!='linux' or not args.panel_state.is_absolute() or '..' in args.panel_state.parts
                or args.project is not None or args.state is not None or args.port != 0):
            raise ValueError('Invalid panel userdata')
    elif args.project is not None or args.state is not None:
        if not args.project or not args.state:raise ValueError('Both --project and --state required')
        project=Path(args.project).absolute();state=Path(args.state).absolute()
        ordinary(project);ordinary(state)
        bind_cli_editor(args.godot_bin,project,environ)
        if args.godot_bin:
            config=project/'project.godot'
            ordinary(config)
            if not config.is_file() or config.stat().st_size>1_000_000:
                raise ValueError('Project config is required for editor binding')
            # Persist only after the explicitly bound editor successfully reads
            # this project. A later zero-argument launch can restore the exact
            # validated editor identity instead of silently losing the binding.
            GodotFiles(project,1_000_000).read_raw('project.godot')
            launcher_engine.remember(project,environ)
        return project.resolve(),state.resolve(),args.port
    if args.port != 0 or argv and args.panel_state is None and not args.godot_bin:
        raise ValueError('Explicit server arguments required')
    project=bound_project(executable)
    bind_cli_editor(args.godot_bin,project,environ)
    config=project/'project.godot'
    ordinary(config)
    if config.stat().st_size>1_000_000:raise ValueError('Project config too large')
    section='';values={}
    restored=bool(args.godot_bin) or launcher_engine.restore(project,environ)
    binary=engine()
    if not environ.get(launcher_engine.ENGINE_ENV) and Path(binary).resolve().is_relative_to(project.resolve()):
        raise MissingGodot()  # A project-local program is not a system PATH installation.
    text=GodotFiles(project,1_000_000).read_raw('project.godot').decode('utf-8-sig')
    linux=sys.platform=='linux'
    if args.panel_state is not None:
        ordinary(args.panel_state)
        if args.panel_state.resolve().is_relative_to(project.resolve()): raise ValueError('Panel state must be external')
        launcher_engine.remember(project,environ,userdata=args.panel_state,config=text)
        return project.resolve(),args.panel_state,5000
    if linux:
        saved=launcher_engine.panel_userdata(project,environ,text)
        if saved is not None: return project.resolve(),saved,5000
    for line in text.splitlines():
        line=line.strip()
        if line.startswith('['):section=line
        elif section=='[application]' and '=' in line:
            key,value=line.split('=',1)
            if key.strip() in ('config/name','config/use_custom_user_dir','config/custom_user_dir_name'):
                if key.strip() in values:raise ValueError('Duplicate userdata setting')
                values[key.strip()]=json.loads(value.strip())
    name=values.get('config/name')
    if not isinstance(name,str):raise ValueError('Project config/name is required')
    name=safe_name(name)
    appdata=data_home(environ) if linux else Path(environ.get('APPDATA') or '')
    if not appdata.is_absolute():raise ValueError('An absolute userdata directory is required')
    state=appdata/('godot' if linux else 'Godot')/'app_userdata'/name
    custom=values.get('config/use_custom_user_dir',False)
    if type(custom) is not bool:raise ValueError('Invalid custom userdata setting')
    if custom:
        custom_name=values.get('config/custom_user_dir_name')
        if linux:
            if custom_name is None or custom_name=='': custom_name=name
            if not isinstance(custom_name,str):raise ValueError('Invalid custom userdata directory')
            state=appdata.joinpath(*(safe_name(part) for part in custom_name.replace('\\','/').split('/')))
        else:
            if not isinstance(custom_name,str):raise ValueError('Custom userdata needs explicit name or --state')
            state=appdata/safe_name(custom_name)
    ordinary(state)
    if args.godot_bin or (not restored and environ.get(launcher_engine.ENGINE_ENV)==binary):
        launcher_engine.remember(project,environ)
    return project.resolve(),state.absolute(),5000

def ensure_token(project,state):
    from python.substrate.assistant.server import server_auth
    source=Path(__file__).resolve().parents[2]
    ordinary(state)
    resolved=state.resolve()
    if any(resolved==root or root in resolved.parents for root in (project.resolve(),source)):
        raise ValueError('Token userdata must stay outside project/source')
    path=state/server_auth.TOKEN_FILE;ordinary(path)
    if not path.exists():
        state.mkdir(parents=True,exist_ok=True)
        try:
            with path.open('xb') as out:
                out.write(secrets.token_hex(32).encode('ascii'));out.flush();os.fsync(out.fileno())
        except FileExistsError:pass  # Panel won the exclusive creation race; preserve its token.
    ordinary(path)
    if not path.is_file() or path.stat().st_size>4096:raise ValueError('Invalid panel token file')
    token=server_auth.read_token(str(state))
    if not token or len(token)>4096:raise ValueError('Invalid panel token; never replacing it')
