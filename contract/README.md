# Контракты Godot Agent

Для поиска владельца инструмента откройте `capabilities/<имя>.json` и найдите
`module_id`. Например, [`search`](capabilities/search.json) объявлен в
[`project_text.search`](../python/modules/project_text/search/).

Меняйте `ToolSpec` в модуле. [Схемы для клиентов](capabilities/) генерируются
из этих описаний. В корне репозитория выполните:

```sh
python tools/gen_contract.py --write
python tools/gen_contract.py --check
```

Остальные файлы ведутся отдельно:

- [`editor_verbs.json`](editor_verbs.json) описывает примитивы модульного моста.
  `--check` сверяет их с пометками `# verb:` в GDScript.
- [`errors.json`](errors.json) перечисляет виды ошибок. В Python их определяют
  `KINDS` и `AppError` в [`kernel/errors.py`](../python/kernel/errors.py).
- [`network_allow.json`](network_allow.json) и [`browser_stealth.json`](browser_stealth.json)
  участвуют в [статических проверках безопасности](../docs/security/invariants.md).

[Архитектура контракта](../docs/adr/0006-kontrakt-istochnik-i-artefakt.md) · [Примеры вызовов](../docs/clients.md)
