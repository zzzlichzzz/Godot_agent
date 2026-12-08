"""Authenticated fixed-tool native endpoint; never accepts authority from JSON."""
from flask import jsonify, request
from .http_contract import status


def register_graphics_routes(app, agent, session):
    @app.post('/graphics/manual')
    def graphics_manual():
        authority = getattr(session, 'graphics_manual', None)
        if authority is None:
            return jsonify(ok=False, kind='unavailable', message='Graphics workspace unavailable'), 503
        if not authority.matches_project(request.headers.get('X-Graphics-Project')):
            return jsonify(ok=False, kind='denied', message='Graphics endpoint belongs to another project'), 403
        args = request.get_json()
        if not isinstance(args, dict):
            return jsonify(ok=False, kind='invalid_input', message='Expected graphics command'), 400
        with authority.grant():
            answer = agent.call('graphics_workspace', args)
        return jsonify(answer), (200 if answer.get('ok') else status(answer))

    @app.post('/graphics/animation')
    def graphics_animation():
        authority = getattr(session, 'animation_manual', None)
        if authority is None:
            return jsonify(ok=False, kind='unavailable', message='Graphics animation unavailable'), 503
        if not authority.matches_project(request.headers.get('X-Graphics-Project')):
            return jsonify(ok=False, kind='denied', message='Animation endpoint belongs to another project'), 403
        args = request.get_json()
        if not isinstance(args, dict):
            return jsonify(ok=False, kind='invalid_input', message='Expected animation command'), 400
        with authority.grant():
            answer = agent.call('graphics_animation', args)
        return jsonify(answer), (200 if answer.get('ok') else status(answer))
