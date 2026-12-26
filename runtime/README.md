# Связь с запущенной игрой

`probe.gd` и `report.gd` в этом каталоге — заготовки. Рабочий код обмена
через отладчик находится в `editor/native/`:

- в игре — [сбор состояния и выполнение проверок](../editor/native/agent_runtime_bridge.gd);
- в редакторе — [сеансы и получение результатов](../editor/native/agent_runtime_debugger.gd).

[Диагностика через MCP](../docs/clients.md#ошибки-и-предупреждения-запущенной-игры-godot-48)
включается отдельно в Godot и на стороне MCP. Для чтения нужен явный запрос
`context` с `sections: ["diagnostics"]`.
