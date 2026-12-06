from .common_tool_defs import MODELING_CONTEXT, TEXT, TURN_RESULT, AFTER, spec

TOOL = spec('assistant_turn','Диалог с нативным парсером; запись только после отдельного подтверждения.',
            {'text':TEXT,'max_turns':{'type':'integer','minimum':1,'maximum':32},
              'modeling':MODELING_CONTEXT,'graphics':MODELING_CONTEXT,'after':AFTER},['text'],TURN_RESULT)
