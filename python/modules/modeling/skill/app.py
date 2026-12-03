"""Public progressive discovery, with no project reads or authority escalation."""
from python.kernel.errors import AppError


def call(tool,args,ctx):
    if tool!='modeling_skill':
        raise AppError('unknown_tool','modeling.skill не владеет этим инструментом.')
    skill=ctx.port('modeling_skill')
    if args['command']=='discover' and set(args)=={'command'}:
        return skill.discover()
    if args['command']=='load' and set(args)=={'command','sections'}:
        return skill.load(args['sections'])
    raise AppError('invalid_input','discover не принимает sections; load требует sections.')
