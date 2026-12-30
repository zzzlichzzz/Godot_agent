# Сопровождение Godot Agent

Для установки и первого чата начните с [README проекта](../README.md).
Для продолжения работы откройте [следующий шаг](PROGRESS.md) и [план с результатами проверок](plan-v0.13.0.md).
Для проверки опубликованной 0.13.0 используйте [контрольные суммы](history-v0.13.0.md#опубликованные-архивы) и [чек-лист владельца](release-manual-checklist.md).
Ссылки на тесты, инструменты разработки, правила и отчёты CI рассчитаны на
полную копию [репозитория](https://github.com/zzzlichzzz/Godot_agent/tree/release/0.13.0).

| Что нужно сделать | Где искать |
|---|---|
| Найти работающую точку входа и владельца бага | [Карта архитектуры](architecture.md), [инструкция для агента](../AGENTS.md) |
| Изменить модуль, инструмент или запись | [Правила проекта](../RULES.md), [решения об архитектуре](adr/), [принятые отклонения](deviations.md) |
| Выбрать ветку и проверки для изменения | [Разработка и приёмка](development.md), [тесты по областям](../tests/README.md), [инструменты](../tools/README.md) |
| Установить или обновить аддон | [Релизы, обновления и MCP без Python](releases.md) |
| Проверить границу прав | [Модель угроз](security/threat-model.md), [инварианты с проверками](security/invariants.md), [ограничения браузерного режима](security/browser-stealth.md) |
| Разобрать конкретный ход | [Логи панели](panel-diagnostics.md), [сценарии ручной перепроверки](d137-retest.md) |
| Разобрать HTTP-отказ и восстановление после ошибки модели | [Поведение HTTP API](http-resilience.md) |
| Найти итоги девяти завершённых направлений | [Результаты аудита](refactor-audit-2026-12-26.md#9-исходный-порядок-приоритетов) |
| Посмотреть идеи для следующих версий | [Планы развития](future.md) |
| Воспроизвести вызов вне дока | [CLI, MCP и HTTP](clients.md), [схемы инструментов](../contract/capabilities/) |

## Проверка исправления

Запускайте команды из корня аддона с зависимостями из [конфигурации CI](../.github/workflows/linux-server.yml).
Для живых проверок нужны соответствующие программы: Godot, собранный сервер
или Chrome с совместимым ChromeDriver. Пример для обработки чата:

```powershell
python tools/verify.py quick --module assistant.write --test tests/py/panel_tf/test_model_command_feedback.py
```

Для диагностики одного модуля: `python tools/selfcheck.py assistant.write`.
Для воспроизведения одного вызова: `python tools/probe.py <tool> --project <project> --args-file <args.json>`.
Условия `quick`, `patch`, `full` и `release` описаны в [порядке приёмки](development.md).

Проверяйте тот путь, на котором был баг: для маршрута панели — `tests/py/panel_tf/`, для редактора и браузера — `tests/py/live/`. Локальная страница в настоящем Chrome проверяет разбор ответа; она не доказывает доступность сайта провайдера. Для записи проверяйте байты до согласия, после применения и после отката на временном проекте.

При изменении сервера соберите кандидат командой `python tools/build_http_exe.py --candidate --work <новый-внешний-каталог>`. Для `tests/py/live/test_installed_server_start.py` задайте `GODOT_AGENT_TEST_SERVER_EXE` (кандидат) и `GODOT_AGENT_GODOT_BIN` (редактор); запуску нужен свободный порт 5000. Переносите проверенный EXE в `python/dist/` только после проверки, сравните SHA256 и запустите установленный файл.

## Если нужен старый материал

[Состояние на 29 декабря](https://github.com/zzzlichzzz/Godot_agent/blob/41631ae94827cb84cc79cfb092418bd56f670045/docs/PROGRESS.md)
содержит прогоны по C#, панели, сценам и выпуску. Локально: `git show 41631ae9:docs/PROGRESS.md`.
История проверок: [задачи 01–26](history-v0.13.0.md#задачи-0126) и [задачи 27–32](history-v0.13.0.md#задачи-2732).

В [журнале до очистки 26 декабря](https://github.com/zzzlichzzz/Godot_agent/blob/ebd3456cbb9755c748da361a2e302472398ed23f/docs/PROGRESS.md)
сохранены все прогоны, включая неудачные, прежние блокеры и решения владельца.
Это история, не текущая очередь. Открыть локально без переключения ветки:
`git show ebd3456c:docs/PROGRESS.md`. [Более ранний журнал](https://github.com/zzzlichzzz/Godot_agent/blob/f62e1e50676b006eb2f4f7e938eab14f74c4295f/docs/PROGRESS.md).

[Карта старых тестов](tests-map.md) — учёт покрытия, а не очередь задач.
Планы, листы механик и прежние ADR доступны в [снимке периода переноса](https://github.com/zzzlichzzz/Godot_agent/tree/e0e0758bd58da147c0f8eca818fde26f3514fcca/docs).
Правила ведения открытых проверок — [ADR-0101](adr/0101-maintenance-documentation.md).
