# ADR-0115: явный Responses endpoint в существующем API-транспорте

Статус: принято для разработки 3 декабря 2026; live-приёмка отдельно.

## Контекст

Владелец выбрал Xingchi вместо недоступных сохранённых провайдеров. Его
конфигурация OpenCode явно использует Responses. Реальный сервис отклонил
`/v1/chat/completions` и потребовал `/v1/responses`. Это несовместимость wire
protocol, не повод маскировать клиента или вводить иной executor команд.

## Решение

Полный пользовательский endpoint, оканчивающийся `/responses`, явно выбирает
Responses; прежние base URL и Anthropic/Chat Completions не меняются. Получатель
в modeling consent содержит именно этот URL. Нет автоматического переключения
по домену, fallback на другой адрес или повторной отправки из-за ошибки протокола.

Небольшой адаптер в `substrate/llm/api` преобразует существующие текстовые messages
в Responses input и нормализует JSON/SSE в прежний результат API backend. Он
повторно использует существующие TLS/proxy/auth/error/cancel primitives. API test
и чат выбирают один протокол; список моделей использует соседний `/models`.
Отсутствие финального события, failed/incomplete/refusal и оборванный поток не
выдаются за успешный полный ответ. Ответы ограничены до накопления без границ.

`store=false`; нет images, tools, remote file IDs, предыдущего response ID или
новой передачи контекста. История, parser, ToolSpec, dispatcher, consent и
draft-only authority остаются у прежних владельцев. Loading skill не расширяет
полномочия. User-Agent остаётся настоящим Godot Agent; заголовки чужих клиентов
из OpenCode не копируются. Секреты не коммитятся и не печатаются. OpenCode и
глобальный Godot config не переписываются тестом.

## Проверка

Независимые payload/SSE/ошибки/отмена/budget tests; регрессия старого выбора
протокола; `/api/test` и native modeling/provider-loop на временном проекте;
свежий Windows candidate, SHA256 и отдельный installed-file run. Моки и наличие
ключа не подтверждают live приёмку. Лимиты и guards не ослабляются.
