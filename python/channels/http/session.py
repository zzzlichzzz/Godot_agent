"""Request-local chat inputs and transient state belonging to one project listener."""
import threading
from contextvars import ContextVar
from .turn_clock import TurnClock
from .turn_control import TurnControl


class HttpSession:
    def __init__(self):
        self.lock=threading.RLock();self.pending=None;self.last_receipt=None;self.journal=None
        self.editor_snapshot={};self.busy=False;self.turn_context=ContextVar('http_chat_turn',default=(None,None))
        self.approved_read=ContextVar('http_approved_read',default=None);self.ticket=None;self.progress={}
        self.transcript_writer=None;self.pending_chat=None
        self.present_answer=lambda _cid,text:text
        self.report_ticket=None;self.report_destination=lambda _cid: None
        # The original user request survives a confirmed write so the panel can
        # ask the same chat for its next dependent step without a second user
        # message.  It never bypasses the normal preview/read-consent funnel.
        self.task_text='';self.task_chat=None;self.task_snap={};self.task_steps=0;self.task_receipts=[];self.continuation_ticket=None
        self.package_plan_id=None
        self.clock=None;self.timing_writer=None
        self.turns=TurnControl()

    def bind_turn_chat(self, chat_id):
        _, snapshot = self.turn_context.get()
        if snapshot is not None:
            self.turn_context.set((chat_id, snapshot))

    def remember(self, chat_id, entries, receipt_entry_id=''):
        if self.transcript_writer is None:
            return {}
        from flask import request
        from python.kernel.errors import AppError
        try:
            token=request.headers['X-Agent-Token']
            if receipt_entry_id:
                self.transcript_writer(chat_id, entries, token, receipt_entry_id)
            else:
                self.transcript_writer(chat_id, entries, token)
            return {}
        except (OSError, AppError, ValueError, TypeError, RuntimeError):
            return {'transcript_warning': 'Не удалось сохранить этот ход. Скопируйте нужные сообщения до закрытия чата.'}

    def finish_preview_note(self, text, receipt_entry_id=''):
        owner,self.pending_chat=self.pending_chat,None
        return self.remember(owner,[('system',text)],receipt_entry_id) if owner else {}

    def report_progress(self,update):
        if self.busy:self.progress=self.clock.observe(update) if self.clock else update

    def report_read(self,tool,outcomes):
        if self.clock:self.clock.data.update(read_tool=tool,read_results=outcomes)
        if any(label in ('budget','error','directory','not_found','denied','invalid_input','unavailable') for label in outcomes):
            self.report_failure('tool')

    def report_failure(self, stage):
        if self.clock:self.clock.data['failure_stage']=stage

    def report_refusal(self,action,code):
        if self.clock:self.clock.data.update(structural_action=action,native_code=code,failure_stage='editor')

    def report_summary(self, result):
        if self.clock:self.clock.data['summary_result']=result

    def report_arena(self, events, observed_posts):
        if self.clock:
            self.clock.data.setdefault('arena', []).extend(events)
            self.clock.data.setdefault('arena_posts', []).append(observed_posts)
            self.clock.choice = events[-1] if events and 'selected' in events[-1] else None

    def start_turn(self, continued):
        self.clock=TurnClock(continued);self.progress={};self.busy=True

    def finish_turn(self, outcome):
        from python.kernel.errors import AppError
        clock,self.clock=self.clock,None
        self.busy=False;self.progress={}
        if self.timing_writer:
            try:self.timing_writer(clock.finish(outcome))
            except (AppError, OSError, ValueError, RuntimeError):pass  # Diagnostic IO never retries a model turn.
        return {'battle_choice':clock.choice} if clock.choice else {}

    def clear_task(self):
        self.task_text='';self.task_chat=None;self.task_snap={};self.task_steps=0;self.task_receipts=[];self.continuation_ticket=None
        self.package_plan_id=None
