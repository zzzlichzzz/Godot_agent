"""Lazy native read judge; shared Librarian profile routing, never project writes."""
import os

from python.kernel.errors import AppError
from python.substrate.context.librarian_read import LibrarianRead, _LOCK
from .native_actions import nodes, refactor, NODE_REFACTORS


def _refactor_judgment(result, root, policy, rewrite_csharp, omitted):
    action=result.get('action') or {}; kind=action.get('action')
    if kind not in (*NODE_REFACTORS,'rename_file'):return result
    issues=result['blocking']
    if len(issues)!=1 or issues[0]['category']!='schema' or issues[0]['message']!='unknown action: '+kind:return result
    try:
        if kind == 'rename_file':
            from python.kernel.csharp_transfer import guard_csharp_action
            guard_csharp_action(action, inspect_project=True)
            policy = dict(policy, rewrite_csharp=rewrite_csharp, omitted=omitted)
        prepared=(nodes if kind in NODE_REFACTORS else refactor)(root,action,policy)
    except Exception as exc:
        return dict(result,blocking=[dict(issues[0],category='refactor',message=str(exc))])
    if not prepared['files']:return result
    return dict(result,acceptable=True,blocking=[],score=88,evidence=['Project refactor prepared without applying changes'])


def _patch_judgment(result, root, policy):
    """Enrich only the unchanged native exact-patch refusal, using its owner."""
    issues = result.get('blocking', [])
    candidates = [issue for issue in issues if issue.get('category') == 'transaction'
                  and issue.get('message', '').startswith('patch_file должен иметь одно точное совпадение:')]
    if len(candidates) != 1: return result
    action = result.get('action') or {}
    from python.substrate.editing import transaction_actions
    try:
        if action.get('action') == 'project_command':
            from .high_level_actions import compile_action
            action = compile_action(root, action, **policy)
        if action.get('action') != 'transaction': return result
        transaction_actions.prepare(root, action, **policy)
    except transaction_actions.TransactionError as error:
        if str(error) == candidates[0]['message'] and 'match_count' in error.details:
            enriched = dict(candidates[0], hint=error.hint, details=error.details)
            return dict(result, blocking=[enriched if issue is candidates[0] else issue for issue in issues])
    except (ValueError, KeyError, TypeError, OSError):
        pass  # A changed input must not replace the native refusal with a new judgment.
    return result


class JudgeRead(LibrarianRead):
    rewrite_csharp = None

    def _public_value(self, value, root):
        if isinstance(value, str):
            for prefix in (root.replace('\\', '\\\\')+'\\\\', root+'\\', root.replace('\\', '/')+'/'):
                value = value.replace(prefix, 'res://')
            return value
        if isinstance(value, dict):
            return {key: self._public_value(item,root) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._public_value(item,root) for item in value]
        return value

    def judge(self, full_text, *, allow_addons=False, allow_self_edit=False):
        return self._evaluate(full_text, False, allow_addons, allow_self_edit)

    def select(self, variants):
        return self._evaluate(variants, True, False, False)

    def _evaluate(self, value, multiple, allow_addons, allow_self_edit):
        if not os.path.isdir(self._project):
            raise AppError('not_found', 'корень проекта не найден')
        self._guard_storage()
        with _LOCK:
            from python.substrate.llm import runtime_bindings
            runtime_bindings.register()
            from . import answer_judge
            from python.substrate.context import ml_data
            from python.substrate.store import history_manager
            from python.substrate.engine import gd_api_cache
            from python.substrate.llm.parsers import parser_base
            previous = ml_data._BASE_OVERRIDE
            previous_history = history_manager._STORAGE_OVERRIDE
            previous_migration = gd_api_cache._migrate_legacy_addon_cache
            previous_sample = parser_base._save_corpus_sample
            try:
                parser_base._save_corpus_sample = lambda _raw, _error: None
                gd_api_cache._migrate_legacy_addon_cache = lambda _addon_dir: None
                history_manager.set_storage_dir(str(self.storage_base))
                history_path = history_manager._STORAGE_OVERRIDE
                if not history_path or os.path.normcase(os.path.abspath(history_path)) != os.path.normcase(str(self.history_dir)):
                    raise AppError('denied', 'хранилище истории профиля judge недоступно')
                routed = ml_data.set_storage_base(str(self.storage_base))
                if not routed or os.path.normcase(os.path.abspath(routed)) != os.path.normcase(str(self.log_path.parent)):
                    raise AppError('denied', 'хранилище профиля judge недоступно')
                self._guard_storage()
                omitted = set() if self.project_view else None
                with self.view(allow_addons=allow_addons,allow_self_edit=allow_self_edit,omitted=omitted) as root:
                    from python.substrate.fs.project_view import view_addon
                    policy=dict(addon_dir=view_addon(root,self._project,self.addon_dir),
                                allow_addons=allow_addons, allow_self_edit=allow_self_edit)
                    from python.substrate.llm.parsers.panel_frame import judgment_frame, rejection_diagnostic
                    def evaluate(text):
                        frame, invalid=judgment_frame(text,getattr(self,'file_issue',None))
                        if invalid is None:
                            frame=rejection_diagnostic(text,frame,answer_judge.split_net_text_and_action,
                                                       answer_judge.parse_action_json)
                        result=answer_judge.judge_answer(root,frame,**policy)
                        if invalid:
                            action,message=invalid
                            return dict(result,action=action,acceptable=False,vote_eligible=False,score=0,
                                        blocking=[dict(severity='blocking',category='schema',message=message)])
                        judged = _refactor_judgment(result, root, policy, self.rewrite_csharp, omitted)
                        return _patch_judgment(judged, root, policy)
                    if multiple:
                        all_results=[(k,evaluate(t)) for k,t in value]
                        index,(key,best)=max(enumerate(all_results),key=lambda row:row[1][1]['score'])
                        text=value[index][1]
                        return key,text,self._public_value(best,root),self._public_value(all_results,root)
                    return self._public_value(evaluate(value),root)
            finally:
                ml_data._BASE_OVERRIDE = previous
                history_manager._STORAGE_OVERRIDE = previous_history
                gd_api_cache._migrate_legacy_addon_cache = previous_migration
                parser_base._save_corpus_sample = previous_sample
