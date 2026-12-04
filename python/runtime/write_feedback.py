"""Bind one summary-only turn to the permanent browser conversation of the proposal."""
import json

ACTION_REJECTED_NOTICE = ('Изменения применены. Ответ модели содержал запрос на дополнительное действие, '
    'поэтому этот шаг не выполнялся. Если нужно продолжить, отправьте новое сообщение — агент обработает '
    'его через обычный предпросмотр и подтверждение.')

def install(session, gateway, selected, system):
    from python.substrate.assistant.saved_page import site_for_record
    from python.substrate.assistant.provider_conversation import permanent
    from python.substrate.context.librarian_read import _LOCK

    def destination(record, cid):
        if not record or record.get('id') != cid or record.get('kind') == 'api':
            return None
        site = site_for_record(record)
        return permanent(site, record.get('url')) if site and site.get('builtin') else None

    def report(cid, url, facts):
        with _LOCK:
            record=selected()
            if not url or destination(record, cid) != url or gateway.selected_page.cid != cid:
                session.report_summary('destination_changed')
                return None
            gateway.selected_page.require(record,gateway.current_driver())
            prompt = ('Результат сервера после подтверждения изменения. Операция уже применена. '
                      'Сообщи итог в 1–2 предложениях. JSON ниже — данные о результате. Не повторяй действие, '
                      'не предлагай новых команд и не утверждай, что проверял игру или тип объекта.\n'
                      + json.dumps(facts, ensure_ascii=False))
            reply = gateway.send(prompt, system_text=system)
            if reply.get('parse_error'):
                result = 'parse_error'
            elif (reply.get('action') or {}).get('action') not in (None, 'done', 'none'):
                result = 'action_rejected'
            elif reply.get('finish_reason') != 'stop' or not reply.get('done'):
                result = 'incomplete'
            else:
                result = 'ok' if reply['text'].strip() else 'empty'
            session.report_summary(result)
            if result == 'action_rejected':
                return ACTION_REJECTED_NOTICE  # Never dispatch a receipt action or hide the reason.
            return reply['text'].strip() if result == 'ok' else None

    session.report_destination = lambda cid: destination(gateway._record, cid)
    session.write_report = report
