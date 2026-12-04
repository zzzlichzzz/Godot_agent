from .common_tool_defs import MODELING_CONTEXT, TEXT, TURN_RESULT, spec

TOOL = spec('assistant_turn','Диалог с нативным парсером; запись только после отдельного подтверждения.',
            {'text':TEXT,'max_turns':{'type':'integer','minimum':1,'maximum':32},
              'modeling':MODELING_CONTEXT,'graphics':MODELING_CONTEXT},['text'],TURN_RESULT)
