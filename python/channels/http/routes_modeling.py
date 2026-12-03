"""Authenticated native manual entry; execution stays in the shared dispatcher."""
from flask import jsonify, request
from .http_contract import status


def register_modeling_routes(app, agent, session):
    @app.post('/modeling/manual')
    def manual():
        authority = getattr(session, 'modeling_manual', None)
        if authority is None:
            return jsonify(ok=False, kind='unavailable', message='Modeling workspace unavailable'), 503
        if not authority.matches_project(request.headers.get('X-Modeling-Project')):
            return jsonify(ok=False, kind='denied', message='Modeling endpoint belongs to a different project',
                           hint='Выберите сервер текущего проекта; откройте проект по физическому пути.'), 403
        args = request.get_json()
        if not isinstance(args, dict):
            return jsonify(ok=False, kind='invalid_input', message='Expected workspace command'), 400
        # The route cannot select another tool or manufacture context/consent.
        with authority.grant():
            answer = agent.call('modeling_workspace', args)
        return jsonify(answer), (200 if answer.get('ok') else status(answer))
