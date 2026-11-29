"""Bind one summary-only turn to the permanent browser conversation of the proposal."""
import json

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
                return None
            gateway.selected_page.require(record,gateway.current_driver())
            prompt = ('Результат сервера после подтверждения изменения. Операция уже применена. '
                      'Сообщи итог в 1–2 предложениях. JSON ниже — данные о результате. Не повторяй действие, '
                      'не предлагай новых команд и не утверждай, что проверял игру или тип объекта.\n'
                      + json.dumps(facts, ensure_ascii=False))
            reply = gateway.send(prompt, system_text=system)
            if (reply.get('finish_reason') == 'stop' and reply.get('done') and not reply.get('parse_error')
                    and (reply.get('action') or {}).get('action') in (None, 'done', 'none')):
                return reply['text'].strip() or None
            return None  # Never dispatch an action from a receipt summary.

    session.report_destination = lambda cid: destination(gateway._record, cid)
    session.write_report = report
