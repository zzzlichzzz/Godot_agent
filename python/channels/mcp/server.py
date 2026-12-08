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
    def __init__(self, agent, name="godot-agent", version="0.1.0",modeling=None,graphics=None,animation=None):
        self._agent = agent
        self._name = name
        self._version = version
        self._modeling=modeling
        self._graphics=graphics
        self._animation=animation
        self._resources={uri:bridge for uri,bridge in (
            ('godot-agent://modeling/connection',modeling),('godot-agent://graphics/connection',graphics),
             ('godot-agent://graphics-animation/connection',animation)) if bridge}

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
            for bridge in self._resources.values():bridge.start(request.get('params',{}).get('clientInfo',{}))
            return answer(request_id, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": dict(tools={},**({'resources':{}} if self._resources else {})),
                "serverInfo": {"name": self._name, "version": self._version},
                "instructions": GUIDE,
            })
        if method=='resources/list' and self._resources:
            return answer(request_id,dict(resources=[dict(uri=uri,name=uri.split('/')[2].title()+' MCP connection',
                mimeType='application/json',description='Selected project context only after separate native approval.') for uri in self._resources]))
        if method=='resources/read' and self._resources:
            uri=request.get('params',{}).get('uri')
            if uri not in self._resources:
                return error(request_id,INVALID_PARAMS,'Unknown resource')
            try:value=self._resources[uri].resource()
            except AppError as exc:value=dict(available=False,error=exc.payload())
            return answer(request_id,dict(contents=[dict(uri=uri,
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
            elif params['name']=='graphics_ai' and self._graphics:
                with self._graphics.scope():answer_payload=self._agent.call(params['name'],arguments)
            elif params['name']=='graphics_animation_ai' and self._animation:
                with self._animation.scope():answer_payload=self._agent.call(params['name'],arguments)
            else:answer_payload = self._agent.call(params["name"], arguments)
        except AppError as exc:answer_payload=dict(ok=False,**exc.payload())
        image=(answer_payload.get('result') or {}).get('png_b64') if params['name'] in ('graphics_ai', 'graphics_animation_ai') and answer_payload.get('ok') else None
        text_payload=(dict(answer_payload,result={k:v for k,v in answer_payload['result'].items() if k!='png_b64'}) if image else answer_payload)
        content=[dict(type='text',text=json.dumps(text_payload,ensure_ascii=False))]
        if image:content.append(dict(type='image',data=image,mimeType='image/png'))
        return answer(request_id, {
            "content": content,
            "isError": not answer_payload.get("ok"),
        })


def answer(request_id, value):
    return {"jsonrpc": "2.0", "id": request_id, "result": value}


def error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}
