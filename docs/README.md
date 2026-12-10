# Сопровождение Godot Agent

Для установки и первого чата начните с [README проекта](../README.md). Этот указатель — для тех, кто исправляет агент и проверяет, что соседние функции продолжают работать.

| Что нужно сделать | Где искать |
|---|---|
| Найти работающую точку входа и владельца бага | [Карта архитектуры](architecture.md), [инструкция для агента](../AGENTS.md) |
| Изменить модуль, инструмент или запись | [Правила R-01…R-23](../RULES.md), [решения об архитектуре](adr/), [принятые отклонения](deviations.md) |
| Разработать функцию, подготовить релиз параллельно и выбрать проверки | [Разработка и приёмка: ветки, quick / patch / full / release](development.md) |
| Установить полный пакет или обновить аддон | [Релизы, обновления и bundled MCP](releases.md) |
| Проверить границу прав | [Модель угроз](security/threat-model.md), [инварианты с проверками](security/invariants.md), [ограничения браузерного режима](security/browser-stealth.md) |
| Разобрать конкретный ход | [Логи панели](panel-diagnostics.md), [сценарии ручной перепроверки](d137-retest.md) |
| Разобрать HTTP-отказ и восстановление после ошибки модели | [Поведение HTTP API](http-resilience.md) |
| Продолжить незавершённое | [Открытые проверки](PROGRESS.md) |
| Посмотреть идеи для следующих версий и практический отзыв о MCP | [Отзыв о MCP](mcp-user-feedback-2026-12-10.md), [планы развития](future.md) |
| Реализовать встроенный 3D-редактор и навык для ИИ | [Задание «Моделирование»: объём, этапы и критерии завершения](modeling-editor-task.md); [владельцы, формат и безопасность](adr/0113-modeling-editor.md); [владелец состояния сессий](adr/0131-modeling-session-state-owner.md); [блокировка и crash recovery](adr/0114-crash-safe-project-lock.md); [руководство промежуточной сборки](modeling-editor.md) — реализация и приёмка ещё не завершены |
| Пиксельная графика для 2D и текстуры для 3D | [План режима «Графика», сценарии и этапы G01–G08](graphics-editor-plan.md); [общая мастерская и владельцы](adr/0117-graphics-workspace.md); [запись графики/моделей без повторных вопросов](adr/0118-artwork-file-consent.md). Отдельная покадровая анимация, границы native/MCP и требования к независимой пробе — [руководство animation workspace](animation-workspace.md) и [ADR-0130](adr/0130-pixel-animation-workspace.md). |
| Поэтапное AI-рисование через браузер/API/MCP | [План, ограничения и фактическая приёмка](graphics-ai-plan.md); [единый workflow и отдельное pixel consent](adr/0119-staged-graphics-ai.md). Live-браузерная приёмка остаётся открытой; платный API не проверялся. |
| Воспроизвести вызов вне дока | [CLI, MCP и HTTP](clients.md), [схемы инструментов](../contract/capabilities/) |

## Проверка исправления

Для нового функционала, быстрого локального цикла и строгого допуска в `main`
или релиз используйте [разработку и приёмку](development.md)
([ADR-0106](adr/0106-staged-verification.md)). Например:

```powershell
python tools/verify.py quick --module assistant.write --test tests/py/panel_tf/test_model_command_feedback.py
```

Прямой `selfcheck` ниже остаётся диагностикой одного владельца; он не является
полным кроссплатформенным допуском в `main` или релиз.

Команды запускаются из корня аддона. Для тестов нужен `pytest`; для живых проверок — соответствующая среда (редактор Godot, собранный сервер или Chrome с совместимым ChromeDriver). Зависимости Python для сборки и их версии указаны в [рабочем процессе сборки](../.github/workflows/linux-server.yml). Например, для изменения в обработке чата:

```powershell
python -m pip install pytest
python tools/selfcheck.py assistant.write
```

`selfcheck` проверяет слои, размеры, контракт, безопасность, тесты и корпус выбранного модуля. Для диагностики отдельной причины: `python tools/lint_arch.py`, `python tools/check_limits.py`, `python tools/gen_contract.py --check`, `python tools/security_audit.py`. Воспроизведение одного вызова: `python tools/probe.py <tool> --project <project> --args-file <args.json>`.

Проверяйте тот путь, на котором был баг: для маршрута панели — `tests/py/panel_tf/`, для редактора и браузера — `tests/py/live/`. Локальная страница в настоящем Chrome проверяет разбор ответа; она не доказывает доступность сайта провайдера. Для записи проверяйте байты до согласия, после применения и после отката на временном проекте.

При изменении сервера соберите кандидат командой `python tools/build_http_exe.py --candidate --work <новый-внешний-каталог>`. Для `tests/py/live/test_installed_server_start.py` задайте `GODOT_AGENT_TEST_SERVER_EXE` (кандидат) и `GODOT_AGENT_GODOT_BIN` (редактор); запуску нужен свободный порт 5000. Переносите проверенный EXE в `python/dist/` только после проверки, сравните SHA256 и запустите установленный файл.

## Если нужен старый материал

Закрытые протоколы исправлений и сборок, ранее накопившиеся в `PROGRESS.md`, доступны в [снимке f62e1e5 перед этой очисткой](https://github.com/zzzlichzzz/Godot_agent/blob/f62e1e50676b006eb2f4f7e938eab14f74c4295f/docs/PROGRESS.md). Это история, не текущая очередь; незавершённое остаётся в [открытых проверках](PROGRESS.md).

[Карта старых тестов](tests-map.md) сохранена без удаления строк: это учёт покрытия, а не очередь задач. Планы, листы механик, прежние ADR и подробные журналы доступны в [снимке перед очисткой](https://github.com/zzzlichzzz/Godot_agent/tree/e0e0758bd58da147c0f8eca818fde26f3514fcca/docs). Почему повседневная работа больше не требует листа переноса — [ADR-0101](adr/0101-maintenance-documentation.md).
