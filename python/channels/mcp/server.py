"""channels/mcp/server.py - MCP-сервер: `tools/list` и `tools/call` (R-04).

Канал ничего не решает: схема инструмента приходит из реестра (ADR-0006),
вызов уходит в `protocol/dispatch`, ошибки уже типизированы доменом (R-15).
"""

import json
import math
from python.kernel.errors import AppError

PROTOCOL_VERSION = "2024-11-05"
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
GUIDE = (
    "Start with tree for project layout, search for text, read for line ranges or pages, "
    "and functions for GDScript functions. Use context for available sections. "
    "For targeted analysis use scene, usages, analyze_rename or verify as needed. "
    "For text edits use assistant_plan.operations to preview; show the diff to the user "
    "and call assistant_confirm only after explicit approval. Use assistant_rollback to undo. "
    "Use these tools directly; chat, assistant_turn and judge are optional orchestration, "
    "not prerequisites for working with the project."
)


class McpServer:
    def __init__(self, agent, name="godot-agent", version="0.1.0",modeling=None):
        self._agent = agent
        self._name = name
        self._version = version
        self._modeling=modeling

    def handle(self, request):
        """JSON-RPC запрос → ответ; уведомления дают None (ответа нет)."""
        if not isinstance(request, dict) or request.get('jsonrpc') != '2.0':
            return error(None, INVALID_REQUEST, "ожидался объект JSON-RPC 2.0")
        request_id = request.get("id")
        method = request.get("method")
        valid_id = type(request_id) in (str, int) or (type(request_id) is float and
                   math.isfinite(request_id) and request_id.is_integer())
        if 'id' in request and not valid_id:
            return error(None, INVALID_REQUEST, "неверный id запроса")
        if not isinstance(method, str):
            return error(request_id, INVALID_REQUEST, "нет поля method")
        if 'id' not in request:
            # Notifications carry no response or authority to invoke tools.
            return None
        if 'params' in request and not isinstance(request['params'], dict):
            return error(request_id, INVALID_PARAMS, "params должен быть объектом")
        if method == "ping":
            return answer(request_id, {})
        if method == "initialize":
            if self._modeling:self._modeling.start(request.get('params',{}).get('clientInfo',{}))
            return answer(request_id, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": dict(tools={},**({'resources':{}} if self._modeling else {})),
                "serverInfo": {"name": self._name, "version": self._version},
                "instructions": GUIDE,
            })
        if method=='resources/list' and self._modeling:
            return answer(request_id,dict(resources=[dict(uri='godot-agent://modeling/connection',
                name='Modeling MCP connection',mimeType='application/json',
                description='Connection ID; exact project context only after separate native approval.')]))
        if method=='resources/read' and self._modeling:
            if request.get('params',{}).get('uri')!='godot-agent://modeling/connection':
                return error(request_id,INVALID_PARAMS,'Unknown resource')
            try:value=self._modeling.resource()
            except AppError as exc:value=dict(available=False,error=exc.payload())
            return answer(request_id,dict(contents=[dict(uri='godot-agent://modeling/connection',
                mimeType='application/json',text=json.dumps(value,ensure_ascii=True))]))
        if method == "tools/list":
            return answer(request_id, {"tools": self._agent.tools()})
        if method == "tools/call":
            return self._call(request_id, request.get("params"))
        return error(request_id, METHOD_NOT_FOUND, "метод не поддержан: %r" % method)

    def _call(self, request_id, params):
        if not isinstance(params, dict) or not isinstance(params.get("name"), str) or not params['name']:
            return error(request_id, INVALID_PARAMS, "нужен params.name")
        arguments = params.get('arguments', {})
        if not isinstance(arguments, dict):
            return error(request_id, INVALID_PARAMS, "arguments должен быть объектом")
        try:
            if params['name']=='modeling_ai' and self._modeling:
                with self._modeling.scope():answer_payload=self._agent.call(params['name'],arguments)
            else:answer_payload = self._agent.call(params["name"], arguments)
        except AppError as exc:answer_payload=dict(ok=False,**exc.payload())
        return answer(request_id, {
            "content": [{"type": "text",
                         "text": json.dumps(answer_payload, ensure_ascii=False)}],
            "isError": not answer_payload.get("ok"),
        })


def answer(request_id, value):
    return {"jsonrpc": "2.0", "id": request_id, "result": value}


def error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}
