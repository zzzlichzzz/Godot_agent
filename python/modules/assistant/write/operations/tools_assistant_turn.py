from .common_tool_defs import MODELING_CONTEXT, TEXT, TURN_RESULT, AFTER, spec

TOOL = spec('assistant_turn', 'Диалог с нативным парсером; новый диалог требует настроенных provider/model '
            'самого агента. В standalone MCP проверьте context с sections=["chat"]. '
            'Без настройки вызывайте инструменты напрямую. after продолжает уже подготовленный '
            'пакет локально. Запись только после отдельного подтверждения.',
            {'text':TEXT,'max_turns':{'type':'integer','minimum':1,'maximum':8},
              'modeling':MODELING_CONTEXT,'graphics':MODELING_CONTEXT,'after':AFTER},['text'],TURN_RESULT)
