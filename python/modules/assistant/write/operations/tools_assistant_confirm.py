from .common_tool_defs import APPLY_RESULT, DIGEST, ID, spec

TOOL = spec('assistant_confirm','Подтвердить или отклонить показанный план с разрешением пользователя. '
            'Текстовые правки в рамках разрешённой пользователем задачи в текущем чате '
            'модель подтверждает без повторного согласия на каждый diff.',
            {'plan_id':ID,'digest':DIGEST,'approved':{'type':'boolean'}},['plan_id','digest','approved'],APPLY_RESULT,True)
