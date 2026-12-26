# Плагин редактора

При включении аддона Godot загружает [точку входа](native/agent_entry.gd),
указанную в [`plugin.cfg`](../plugin.cfg). Для ошибки в доке начните с
[диагностики панели](../docs/panel-diagnostics.md).

| Что проверить | Реализация в `native/` |
|---|---|
| Панель, сообщения и действия пользователя | [`agent_panel.gd`](native/agent_panel.gd) и `agent_panel_part*.gd` |
| Запуск сервера и соединение с ним | [`agent_server_link.gd`](native/agent_server_link.gd) |
| Предложение обновить аддон и установка | [`agent_update_offer.gd`](native/agent_update_offer.gd), [`agent_updater.gd`](native/agent_updater.gd) |
| Диалог настройки `AGENTS.md` | [`agent_instructions.gd`](native/agent_instructions.gd) |
| Обмен с запущенной игрой | [`agent_runtime_debugger.gd`](native/agent_runtime_debugger.gd), [`agent_runtime_bridge.gd`](native/agent_runtime_bridge.gd) |

[`plugin.gd`](../plugin.gd), [`core/lifecycle.gd`](core/lifecycle.gd) и
[`bridge/`](bridge/) образуют отдельный модульный мост. Его примитивы описаны
в [`editor_verbs.json`](../contract/editor_verbs.json). `ui/panel/agent_panel.gd`
и `core/updater.gd` — заготовки.

GDScript отвечает за интерфейс, транспорт и примитивы редактора. Разбор файлов,
проверка путей, планирование и решение о допустимости записи остаются на
[стороне Python](../docs/architecture.md).
