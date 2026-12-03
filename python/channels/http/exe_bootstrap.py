"""Thin channel entry over runtime-owned project/token IO."""
import os
import sys
from python.kernel.errors import AppError
from python.runtime.chrome_paths import configure_chrome_env
from python.runtime.exe_binding import MissingGodot,configuration,ensure_token,secrets,use_selected_editor


def _configuration(argv):
    try:
        return configuration(argv,sys.executable,os.environ)
    except MissingGodot as missing:
        if argv or not sys.stdin or not sys.stdin.isatty():raise
        print(missing.message, file=sys.stderr)
        try:
            value=input('Полный путь к редактору Godot 4, Enter для выхода: ')
            if not value.strip():raise missing
            use_selected_editor(sys.executable,value,os.environ)
        except (EOFError,KeyboardInterrupt,OSError,ValueError):raise missing from None
    return configuration(argv,sys.executable,os.environ)

def main(argv=None):
    try:
        if sys.platform=='linux':
            os.umask(0o077)  # Tokens, chat data and launcher records are private.
            if getattr(sys,'frozen',False):
                # Godot, Chrome and the driver need the system libraries, not onefile's.
                if 'LD_LIBRARY_PATH_ORIG' in os.environ:os.environ['LD_LIBRARY_PATH']=os.environ['LD_LIBRARY_PATH_ORIG']
                else:os.environ.pop('LD_LIBRARY_PATH',None)
        args=list(sys.argv[1:] if argv is None else argv)
        if args[:1] == ['--agent-update']:
            from python.runtime.update_commands import main as update_main
            return update_main(args[1:])
        if args[:1] == ['--mcp']:
            from python.channels.mcp.stdio import main as mcp_main
            return mcp_main(args[1:])
        if args == ['--check-browser-deps'] and sys.platform == 'linux':
            from python.runtime.chrome_paths import check_browser_packages
            return check_browser_packages()
        if args[:1]==['--install-browser-deps']:
            if sys.platform!='linux' or len(args)!=2: return 2
            from python.runtime.chrome_paths import install_browser_packages
            return install_browser_packages(args[1])
        # Diagnostic text may contain provider-localized errors. Preserve the
        # console encoding but never let an unencodable glyph abort a request.
        for stream in (sys.stdout,sys.stderr):
            if callable(getattr(stream,'reconfigure',None)):
                stream.reconfigure(errors='backslashreplace')
        project,state,port=_configuration(args)
        ensure_token(project,state)
        configure_chrome_env()
        from .app import serve
        serve(project,state,port)
    except MissingGodot as exc:
        print('HTTP startup refused:', exc.message, file=sys.stderr)
        return 2
    except (AppError,OSError,ValueError):
        print('HTTP startup refused: invalid deployment, external userdata or listener',file=sys.stderr)
        return 2
    return 0
