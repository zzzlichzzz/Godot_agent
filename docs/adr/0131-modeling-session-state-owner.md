# ADR-0131: отдельный владелец состояния Modeling-сессий

- Дата: 2026-12-08.
- Статус: принято для реализации в `development`; это не приёмка и не разрешение
  на запись в проект пользователя.
- Контекст: проверенная оптимизация повторной валидации добавила двенадцать строк
  в `modeling.editor`, превысив R-06 ceiling. `ModelingCore` совмещал чистые
  document/geometry operations с revisioned session/history state. Поднимать
  ceiling, уплотнять код ради счётчика или выносить фиктивный helper запрещено.
  `modeling.workspace` отвечает за authority и durable IO, но та же чистая state
  machine используется private AI drafts.

## Решение

- `modeling.editor` остаётся владельцем canonical document, схем, полной
  валидации, геометрии, detached atomic batches, query/scope и публичной
  serialization. Он не зависит от session/state слоя.
- Новый внутренний модуль `modeling.sessions` владеет чистыми revisioned
  `Session`/`Draft`, undo/redo, request replay/idempotency, history и форматом
  проверяемого session checkpoint. Он зависит от публичного `modeling_core` port,
  не импортирует чужой `editor.domain`, не выполняет IO и не даёт полномочий.
- `modeling.workspace` владеет lifecycle рабочей сессии, native authority, lock,
  WAL/CAS и durable checkpoint publication. `modeling.ai` использует тот же
  `modeling.sessions` state machine для изолированных drafts. Оба потребителя
  связывают её с тем же core port; второго executor или формата модели нет.
- Перенос state machine и её unit-тестов к `modeling.sessions` не меняет
  checkpoint bytes/schema, identities, revisions, receipts, history budgets,
  validation, API errors, consent/deadlines, save ordering или rollback. Cross-
  module regression фиксирует composition через declared dependencies/ports.

R-06 применяется отдельно к каждому модулю с неизменным лимитом. Дальнейшая
ответственная часть, достигшая ceiling, требует следующего когезивного решения.
Повышение `MODULE_MAX`, per-file waivers, скрытое уплотнение, дублирование core
и ослабление gates запрещены.

## Проверка

Сохранить RED для отсутствующей session facade/composition; перенести state unit
tests к владельцу; прогнать checkpoint/replay/history/corruption/byte-limit и
cancellation regressions плюс owner-scoped quick. ADR не является native/full
acceptance, художественной приёмкой или публикацией пользовательских файлов.
