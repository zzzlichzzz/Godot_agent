"""HTTP status and public error body for already typed agent results."""
from flask import jsonify, request
from werkzeug.exceptions import HTTPException


def status(answer):
    if answer.get('details',{}).get('source')=='model' and answer['kind']=='invalid_input':return 422
    return {'invalid_input':400,'denied':403,'not_found':404,'unknown_tool':404,
            'conflict':409,'stale_plan':409,'unavailable':503,'engine_down':503}.get(answer['kind'],500)


def invalid(message):
    return jsonify(ok=False,kind='invalid_input',message=message,error=message),400


def install(app):
    @app.errorhandler(HTTPException)
    def routing(error):
        response=error.get_response()  # Retain protocol headers such as Allow.
        response.set_data(app.json.dumps(dict(ok=False,kind='not_found' if error.code==404 else 'invalid_input',
                                             error=error.name,message=error.name)))
        response.content_type='application/json'
        return response

    @app.errorhandler(Exception)
    def unexpected(error):
        # Log a source location, never exception text, request values or locals.
        frame=error.__traceback__
        while frame and frame.tb_next:frame=frame.tb_next
        app.logger.error('HTTP failure endpoint=%s exception=%s at %s:%s',request.endpoint or 'routing',
                         type(error).__name__,frame.tb_frame.f_globals.get('__name__') if frame else '-',
                         frame.tb_lineno if frame else 0)
        return jsonify(ok=False,kind='internal',message='HTTP request failed; details redacted'),500
