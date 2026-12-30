"""IO ports for panel adapters; native references stay byte-exact and scoped."""
import re
from importlib import import_module
from pathlib import Path
from python.kernel.errors import AppError
from python.substrate.panel_state import ExternalPanelState

class PanelServices:
    def __init__(self,project,state,journal=None,writer=None,backups=None):
        from python.substrate.assistant.native_planner import NativePlanner
        self.project=str(project);self.state=Path(state)
        if journal is None:
            from python.runtime.config import journal_dir
            from python.substrate.store.journal import FileJournal
            journal=FileJournal(journal_dir('cli',self.state))
        self.journal=journal
        self.writer=writer
        if backups is None and getattr(journal, 'state_dir', None):
            from python.substrate.store.backups import FileBackups
            backups = FileBackups(Path(journal.state_dir).parent / 'backup')
        self.backups = backups
        self.reader=NativePlanner(project,self.state/'rebuild_state',Path(__file__).parents[2])
        self.files=ExternalPanelState(state,project)
        self._mirror=None;self._mirror_target=None;self._reload_fences={}

    def cache(self,classes=None,version=''):
        with self.reader._references():
            module=import_module('python.substrate.engine.gd_api_cache')
            path=self.files.check(self.reader.history_dir/module.CACHE_FILENAME)
            previous=module._cache
            try:
                module._cache={'root':None,'classes':{},'godot_version':''}
                if classes is not None:
                    with self.files.native_output(module,path):
                        count=module.save_cache(self.project,classes,version,addon_dir=None)
                    return dict(classes_count=count,godot_version=version)
                value=module.get_cached_version(self.project,self.reader.addon_dir)
                return dict(cached_version=value,has_cache=bool(value) or module.has_cache(self.project,self.reader.addon_dir))
            finally:module._cache=previous

    def log_report(self):
        from python.substrate.fs.project_view import project_view
        with self.reader._references():
            history=import_module('python.substrate.store.history_manager')
            reader=import_module('python.substrate.editor.references.log_reader')
            self.files.check(self.state/'logs/godot.log');self.files.check(self.reader.history_dir/'log_state.json')
            with project_view(self.project,self.reader.addon_dir,suffixes={'.gd','.godot','.cs','.tscn','.tres'}) as root:
                return reader.collect_errors(str(self.state),root,history.get_storage_dir(self.project))

    def index(self, rebuild=False):
        from python.substrate.fs.project_view import project_view
        with self.reader._references():
            module=import_module('python.substrate.context.ml_project_index')
            path=self.files.check(self.reader.log_path.parent/module.INDEX_FILE)
            if rebuild:
                with project_view(self.project,self.reader.addon_dir,indexed=True,suffixes=module.EXTS | {'.godot'}) as root:
                    count=module.build_index(root)
                return dict(files=count)
            return dict(enabled=path.is_file(),training_active=False,disk_bytes=path.stat().st_size if path.is_file() else 0)

    def log_message(self,report):
        with self.reader._references():return import_module('python.substrate.editor.references.log_reader').format_log_report(report)

    def validate_log_write(self):
        for name in ('log_state.json','log_state.json.tmp'):self.files.check(self.reader.history_dir/name)

    def log_sent(self,report):
        with self.reader._references():
            history=import_module('python.substrate.store.history_manager')
            module=import_module('python.substrate.editor.references.log_reader');self.validate_log_write()
            with self.files.native_output(module,self.reader.history_dir/'log_state.json.tmp'):
                module.save_sent_fingerprint(history.get_storage_dir(self.project),report['fingerprint'])

    def log_summary(self,report):
        return import_module('python.substrate.editor.references.log_reader').build_summary(report)

    def preview_diffs(self, deltas):
        if not deltas: return []
        with self.reader._references():
            render=import_module('python.substrate.project.project_tools').build_diff_preview
            return [dict(path=row['path'], **(render(row['before'],row['after']) or {})) for row in deltas]

    def rollback_preview(self, entry_id):
        if not isinstance(entry_id, str) or not entry_id:
            return None
        plan_id, separator, ordinal = entry_id.rpartition('#')
        if (
            not separator
            or re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', plan_id) is None
            or re.fullmatch(r'[0-9]{1,10}', ordinal) is None
            or int(ordinal) < 1
        ):
            return None
        entries = self.journal.read(plan_id)
        if not entries:
            return None
        from python.kernel.wal_log import state_of, receipts_of
        if state_of(entries) != 'COMMITTED':
            return None
        if any(row.get('state') == 'ROLLED_BACK' and row.get('entry_id') == entry_id for row in entries):
            return None
        prepared = next((row for row in entries if row.get('state') == 'PREPARED'), None)
        if not isinstance(prepared, dict):
            return None
        detail = prepared.get('detail') if isinstance(prepared.get('detail'), dict) else {}
        committed = next((row for row in reversed(entries)
                          if row.get('state') == 'COMMITTED'
                          and isinstance(row.get('result'), dict)
                          and row['result'].get('entry_id') == entry_id), None)
        if committed is None:
            return None
        result = committed['result']
        plan = prepared.get('plan') if isinstance(prepared.get('plan'), dict) else {}
        # The public result omits mkdir receipts. The WAL includes every effect.
        receipts = receipts_of(entries, entry_id)
        blocked = self._rollback_post_state_changed(plan, receipts, entries, entry_id)
        applied = result.get('applied') if isinstance(result.get('applied'), list) else []
        paths = [row['path'] for row in applied
                 if isinstance(row, dict) and isinstance(row.get('path'), str)]
        if not paths:
            paths = [row['step_id'] for row in receipts
                     if isinstance(row, dict) and isinstance(row.get('step_id'), str)]
        action = detail.get('action') if isinstance(detail.get('action'), dict) else {}
        package = detail.get('package') if isinstance(detail.get('package'), dict) else {}
        stages = package.get('stages') if isinstance(package.get('stages'), list) else []
        package_ids = package.get('ids') if isinstance(package.get('ids'), list) else []
        chain_total = len(stages) if len(stages) > 1 else 0
        return dict(id=entry_id, type=action.get('action', ''), path=paths[0] if paths else '',
                    paths=paths, chat_title='', ts=committed.get('finished_at', ''), blocked=blocked,
                    chain_id=package_ids[0] if chain_total and package_ids else '',
                    chain_total=chain_total)

    def _rollback_post_state_changed(self, plan, receipts, entries=None, entry_id=''):
        from python.kernel.paths import PathPolicy
        from python.modules.editing.shared.rollback_checks import preflight
        from python.runtime.context import ModuleContext
        from python.runtime.exe_binding import policy_agent_dir
        if self.writer is None or not receipts:
            return True
        if entries is None:
            # Standalone preview callers supply the receipt list without the WAL envelope.
            receipts = [dict({'undo_token': ''}, **row) for row in receipts]
            entries = [dict(state='RECEIPT', entry_id=entry_id, receipt=row) for row in receipts]
        policy = PathPolicy(self.project, agent_dir=policy_agent_dir(str(Path(__file__).parents[2])))
        ctx = ModuleContext('cli', path_policy=policy,
                            ports=dict(writer=self.writer, backups=getattr(self, 'backups', None)))
        try:
            preflight(ctx, plan, receipts, entries, entry_id)
        except (AppError, OSError):
            return True
        return False

    def selected_page(self, chat_id, session, *, reload=False, seq=None):
        from python.substrate.context.librarian_read import _LOCK
        busy = AppError('conflict', 'Браузер занят. Дождитесь окончания операции.')
        if not session.lock.acquire(blocking=False): raise busy
        try:
            if session.busy or not _LOCK.acquire(blocking=False): raise busy
            try:
                gateway = getattr(session, 'gateway', None)
                page = getattr(gateway, 'selected_page', None)
                record = gateway._selection() if page else None
                if not chat_id or not record or record.get('id') != chat_id or record.get('kind') == 'api':
                    raise AppError('conflict', 'Выберите открытый браузерный чат.')
                driver = gateway.current_driver()
                if not reload: return page.page_status(record, driver)
                page.reload(record, driver)
                if type(seq) is int and seq >= 0 and record.get('site_id') in ('qwen','arena','arena_battle'):
                    # Only edits made after this explicit navigation may reach the fresh document.
                    self._reload_fences[chat_id] = max(seq, self._reload_fences.get(chat_id, 0))
                    gateway._mirror_held.discard(chat_id)
                return dict(ok=True)
            finally: _LOCK.release()
        finally: session.lock.release()

    def live_input(self,data,session):
        from python.substrate.context.librarian_read import _LOCK
        def skipped(reason):return dict(ok=True,applied=False,reason=reason)
        if session.busy or not _LOCK.acquire(blocking=False):return skipped('busy')
        try:
            if session.busy:return skipped('busy')
            gateway=getattr(session,'gateway',None)
            driver=gateway.current_driver() if hasattr(gateway,'current_driver') else None
            if driver is None:return skipped('no_browser')
            selection=getattr(gateway,'_selection',None)
            rec=(selection() if callable(selection) else getattr(gateway,'_record',None)) or {}
            if not rec or rec.get('kind')=='api':return skipped('no_parser')
            if data.get('chat_id') and data['chat_id'] != rec.get('id'):return skipped('chat_changed')
            fence=self._reload_fences.get(rec.get('id'))
            if fence is not None and (type(data.get('seq')) is not int or data['seq'] <= fence):return skipped('stale_seq')
            if getattr(gateway,'selected_page',None):
                try:gateway.selected_page.require(rec,driver)
                except AppError:return skipped('history_only')
            from python.substrate.assistant.saved_page import site_for_record
            selected=site_for_record(rec)
            if not selected:return skipped('no_parser')
            url=rec.get('url') or selected['new_chat_url']
            if rec.get('id') in getattr(gateway,'_mirror_held',()):return skipped('send_unresolved')
            if selected['id']=='qwen':
                from python.substrate.llm.parsers.qwen_composer import QwenPage
                parser=QwenPage(driver,url,getattr(getattr(gateway,'selected_page',None),'window',None))
            elif selected['id']=='deepseek':
                from python.substrate.llm.parsers.deepseek_delivery import DeepSeekDelivery
                parser=DeepSeekDelivery(driver)
            elif selected['id']=='kimi':
                from python.substrate.llm.parsers.kimi_delivery import KimiDelivery
                parser=KimiDelivery(selected,driver)
            elif selected['id'] in ('arena','arena_battle'):
                from python.substrate.llm.parsers.arena_delivery import ArenaDelivery
                parser=ArenaDelivery(selected,driver,url)
            else:
                module=import_module('python.substrate.llm.parsers.'+selected['parser'])
                parser=getattr(module,'PARSER',module)
                if selected['id']=='aistudio':
                    from python.substrate.llm.parsers.studio_draft import StudioDraft
                    parser=StudioDraft(parser)
            self._mirror_target=(driver,parser,url)
            if self._mirror is None:
                from python.substrate.llm.browser.live_input import LiveInputMirror
                self._mirror=LiveInputMirror(get_driver=lambda:self._mirror_target[0],
                    get_parser=lambda:self._mirror_target[1],busy_fn=lambda:session.busy,
                    prefer_url_fn=lambda:self._mirror_target[2])
            result=self._mirror.apply(data.get('seq'),data.get('text',''))
            if not result['applied'] and getattr(parser,'draft_local',False):return skipped('draft_local')
            if result['ok']:return result
        except (AppError,OSError,RuntimeError,ValueError):
            pass
        finally:
            self._mirror_target=None
            _LOCK.release()
        return dict(ok=False,applied=False,reason='Mirror unavailable')
