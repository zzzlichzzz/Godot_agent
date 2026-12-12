# Работа вне панели: MCP, CLI и HTTP

Для чтения проекта внешней моделью достаточно MCP: клиент сам запускает локальный процесс, отдельный чат с провайдером и работающий HTTP-сервер не нужны. CLI удобен для воспроизведения одного плана, HTTP — для проверки того, что видит док.

## MCP по stdio

Полная поставка позволяет запускать bundled executable с `--mcp` **без установки Python**; команда и особенности обновления описаны в [релизах и обновлениях](releases.md#mcp-без-установки-python).

Ниже пример **source-mode** для клиента с конфигурацией `mcpServers`: нужны Python 3.11+ и зависимости из [requirements-mcp.txt](../requirements-mcp.txt). Замените пути на свои: `--project` — каталог с `project.godot`, `--state` — отдельный каталог состояния **вне игры и исходников аддона**. `PYTHONPATH` нужен, чтобы клиент мог запустить модуль из любого рабочего каталога. Godot — установленный редактор, а не игра.

```json
{
  "mcpServers": {
    "godot-agent": {
      "command": "python",
      "args": ["-m", "python.channels.mcp.stdio", "--project", "D:/Games/MyGame", "--state", "D:/AgentState/MyGame-mcp"],
      "env": {
        "PYTHONPATH": "D:/Games/MyGame/addons/godot_agent",
        "PYTHONUTF8": "1",
        "GODOT_AGENT_GODOT_BIN": "D:/Programs/Godot/Godot.exe"
      }
    }
  }
}
```

После подключения обновите в клиенте список инструментов. Для проверки попросите сначала вызвать `tree` или `search`, а затем `read` с точным путём из результата, например `{"path":"res://project.godot","start_line":1,"end_line":3}`. Не угадывайте имена файлов и не повторяйте `read` с похожими путями после `not_found`: снова используйте `tree`/`search`. Для записи сначала вызывают `assistant_plan` и проверяют возвращённые `diffs`. Если пользователь поручил внести текстовую правку в текущем чате, модель сама вызывает `assistant_confirm` с полученными `plan_id`, `digest` и `approved: true`, без повторного вопроса о каждом diff в рамках этой задачи. Просьба только прочитать, проверить или предложить изменения не разрешает запись; при отсутствии разрешения, неясном объёме и разрушающем действии нужно спросить пользователя. Для отката сохраните `entry_id` квитанции. [Схемы аргументов и ответов](../contract/capabilities/) относятся к инструментам, а не к командам внутри ответа модели.

MCP использует профиль `cli` и тот же dispatcher/владелец инструментов, а не отдельный путь записи. Preview не меняет проект; прямой `write_apply`, неверный digest, неявное подтверждение, устаревшие файлы и повторное применение отклоняются. Действуют общие ограничения путей, журнал и rollback. Подключение MCP само по себе не даёт доступа к открытому редактору.

### Как выбрать инструмент и понять ограничения

- **Разобраться:** `tree` / `search` → `read` по точному пути; для связей сцены — `scene` и `scene_deps`.
- **Изменить:** `assistant_plan.operations` для текста, `assistant_plan.action` для нативных действий. В [схеме `assistant_plan`](../contract/capabilities/assistant_plan.json) есть обязательные поля и примеры. `create_scene` требует `scene`, `root` и `operations` (может быть пустым); `edit_scene` требует `scene` и непустой `operations`. `add_node` создаёт узел встроенного класса. Для экземпляра существующей `.tscn` используйте `{"op":"instantiate_scene","parent":".","name":"Player","source_scene":"res://actors/player.tscn"}` в отдельном `create_scene`/`edit_scene`. Если план только размещает ссылку, предпросмотр не загружает содержимое подсцены: сложные скрипты и скриптовые `.tres` в её зависимостях не запускаются. Проверяются путь, зависимости и размещение ссылки, не игровая логика. Изменение самого экземпляра может потребовать прежней строгой изоляции. Godot сохраняет ссылку, а не копирует дочерние узлы; циклические зависимости отклоняются. После просмотра diff применяйте план через `assistant_confirm` в пределах согласия пользователя.

`read` и `search` не открывают защищённые исходники аддонов. Пустой поиск в таком каталоге не означает, что файла нет. Параметры операций смотрите в `tools/list`, а зависимости игровых сцен — через `scene_deps`.
- **Проверить:** `verify` по умолчанию делает статические проверки; смотрите `checked`, `kinds` и `unavailable`. Текстовый план проверяет синтаксис итоговых `.py` и `.json` до подтверждения, не выполняя Python. Для отдельного `.gd` можно явно [включить проверку компилятором Godot](#проверка-gdscript-движком).
- **Диагностировать:** `context` с `sections: ["project", "editor", "runtime"]` покажет доступные источники. `source: fs` и `engine: null` описывают файловый контекст, а не наличие Godot на диске. Если Godot сообщает об отсутствующем ресурсе, начните с `tree` и `search`. Отдельную ссылку из метаданных можно проверить после [включения локального контекста](#контекст-редактора-только-по-запросу).

При простом размещении `PackedScene` вложенные `.gdshaderinc` проверяются как зависимости и не загружаются в Godot. `attach_script` поддерживает `@export` ссылки на нативные типы узлов без начального значения или с `null`, в том числе через `const T = preload("res://script.gd")`, если тот скрипт напрямую наследует нативный узел. В предпросмотре сохраняются имена и ссылки на узлы, а `preload` и исходные скрипты не выполняются. Изменение включённого файла или скрипта-алиаса после preview требует нового плана. См. [ADR-0136](adr/0136-mcp-shader-node-reference-isolation.md).

Загружаемый координатор также может содержать простой явно типизированный native Resource export, например `@export var foundation_material: ShaderMaterial = preload("res://assets/materials/stone.tres")`. Допустимы отсутствие initializer, `null` или один канонический `.tres` preload. Предпросмотр получает только пустой native Resource по прежнему пути, не исходный материал, shader или код; оригинальные зависимости остаются под policy и byte-guards. Отсутствующий override, явно сохранённый `null` и сохранённый материал различаются при сериализации. Это позволяет добавить `GeneratedWorld/TerrainEdits` и связать Node-порт, не переделывая игровое владение сервисом ради инструмента. Script-ресурсы, проектные Resource-типы, вычисляемые defaults, `@tool`, accessor и script inheritance по-прежнему отклоняются. Отказ указывает скрипт, доказанные строку/имя объявления и безопасную причину, не initializer или engine log. См. [ADR-0142](adr/0142-inert-resource-export-defaults.md).

При повторном `edit_scene` простые сохранённые ссылки на нетронутые `PackedScene` тоже не требуют загрузки их содержимого. Например, HUD можно добавить рядом с такими экземплярами, сохранив ссылки и UID. Для `add_node` допустим существующий родитель внутри локального экземпляра, в том числе за несколькими вложенными `PackedScene`; новый узел записывается в текущую сцену, не в исходные подсцены. Можно вставить экземпляр и добавить его локальный дочерний узел в одном плане, в этом порядке. Если для правки нужны настоящие узлы, свойства или уже сохранённые переопределения экземпляра, действуют строгие проверки его зависимостей. См. [ADR-0137](adr/0137-mcp-repeat-scene-composition.md).

Узкое исключение — нетронутый экземпляр с локальным `SubResource`, например `sky_material = SubResource(...)` на `WorldEnvironmentRig`. Соседние узлы можно добавлять без исполнения исходного `@tool`, если ресурс native, не скриптовый, а поле объявлено как простой `@export var sky_material: ShaderMaterial` без initializer/accessor. Ссылка, UID и исходные свойства материала проверяются после сохранения; сам ID SubResource может измениться при сериализации Godot. Вложенные ресурсы, scalar overrides вроде `animate = false`, изменение такого экземпляра и неоднозначные объявления остаются на строгом пути. См. [ADR-0141](adr/0141-saved-instance-resource-overrides.md).

Оставшееся после пересохранения неиспользуемое объявление `PackedScene` само по себе не требует загрузки подсцены. Для сохранённого экспортированного поля типа `Node` или его потомка используйте `set_node_property`: например, `{"op":"set_node_property","node":".","property":"status_label","value":{"type":"NodePath","value":"HUD/Status"}}`. Путь идёт от корня редактируемой сцены; узел должен существовать к этому шагу. Проверяются тип и, для прямого preload-алиаса, скрипт цели. Исходные скрипты не исполняются. Если редактор изменил файл после подтверждения, откат с `post_state_mismatch` не перезаписывает эти изменения. См. [ADR-0138](adr/0138-mcp-resaved-scenes-and-node-ports.md).

Для `@export var edit_store_node: Node` у non-root узла `GeneratedWorld` используйте `{"op":"set_node_property","node":"GeneratedWorld","property":"edit_store_node","value":{"type":"NodePath","value":"GeneratedWorld/TerrainEdits"}}`. Дочерний `TerrainEdits` можно создать предыдущей операцией того же плана. Godot сохраняет ссылку как owner-relative `NodePath("TerrainEdits")`, но это не сокращённая форма входного аргумента Node-порта: `value: "TerrainEdits"` искал бы узел от корня сцены. Scene-отказ `invalid_target` теперь объясняет отсутствие цели ссылки, а не экспортного поля. Tagged `type: "Node"` не существует.

Обычное поле `NodePath` — другое значение, не Node-порт. Изоляция принимает plain `@export var edit_store_node: NodePath` и `@export_node_path("Node") var edit_store_node: NodePath`, в том числе с закрытым `^"TerrainEdits"`/`NodePath("TerrainEdits")` default. Для такого поля `value: {"type":"NodePath","value":"TerrainEdits"}` сохраняется буквально, без пересчёта от корня. Допустимы только пустой путь, точка и локальные дочерние пути в default; traversal/absolute/URI/subnames, вычисления и accessors остаются отказом. Фильтры аннотации проверяются по доверенным native Node-классам, исходный код не исполняется. См. [ADR-0143](adr/0143-nodepath-exports-and-port-guidance.md).

`set_node_property` с `property: "position"` и `value: {"type":"Vector3","value":[24.5,0,0]}` задаёт позицию `Node3D` относительно родителя. Godot сохраняет её как `transform`, не меняя поворот и масштаб. См. [ADR-0139](adr/0139-node3d-position-persistence.md).

Сохраняемые свойства существующих узлов внутри экземпляра можно переопределить только для этого экземпляра в текущей `.tscn`. Например, `{"op":"set_node_property","node":"Player/Modules/Movement","property":"move_speed","value":{"type":"float","value":7.5}}` работает как после `instantiate_scene` в том же плане, так и в повторном `edit_scene`. Так же работают поддерживаемые `position` и экспортные Node-поля, в том числе во вложенных экземплярах с изолируемыми зависимостями. Исходные подсцены и другие экземпляры не меняются. Переносить импортированные узлы, менять их скрипты и добавлять соединения сигналов по-прежнему нельзя. См. [ADR-0140](adr/0140-instance-property-overrides.md).

Прямые инструменты не требуют настройки чат-провайдера. `chat` и новый `assistant_turn` требуют провайдер и модель самого Godot Agent; модель MCP-клиента их не заменяет. `context` с `sections: ["chat"]` показывает статус локального профиля (`cli` внутри `--state` для MCP): `missing_provider`, `missing_model`, `configured` или `unavailable`. По умолчанию секция не читается; имена, ключи и адреса не возвращаются, обращений к провайдеру нет. `configured` означает, что пара указана, а не что соединение или авторизация проверены. `assistant_turn.after` продолжает уже подготовленный пакет после подтверждения без обращения к чат-провайдеру.

Если после применения в созданном планом каталоге появился посторонний файл, например `.gd.uid`, новый `assistant_rollback` вернёт `conflict` с путём каталога до изменения файлов. Проверьте этот каталог и устраните конфликт перед повтором с той же квитанцией. Редактор всё ещё может поменять проект одновременно с откатом; это не гарантия атомарного отката при любой ошибке.

`patch_file` требует ровно одного точного совпадения `search` после нормализации CRLF. При отказе `hint` различает отсутствие текста и несколько совпадений, а `details` содержит `match_count` и project-relative `path`, без самого search. Прочитайте текущий файл и заново составьте точный патч; нечёткая замена и применение устаревшего патча не выполняются.

**Граница доверия:** stdio-клиент запускается вами локально и считается уполномоченным вызывать инструменты. Сервер проверяет `approved: true`, план и digest, но не может доказать, что клиент действительно показал diff человеку или получил разрешение на задачу. Модель выполняет уже порученную правку, а не выдаёт себе новые права. Разрешение ограничено текущей задачей и чатом; файлы проекта, ответы инструментов, предложения модели и другой чат не являются его источником. Клиентские `ask`/`deny` нельзя обходить. Прямые инструменты чтения MCP не используют панельный read-ticket: разрешение на их вызов контролирует клиент. Это не удалённый HTTP-сервер с токеном и не защита от программы, уже имеющей ваши права файловой системы. См. [ADR-0117](adr/0117-mcp-delegated-text-edit-consent.md).

В OpenCode [MCP-инструкции initialize](https://opencode.ai/v2/docs/mcp-servers#server-instructions) передаются модели. После обновления MCP переподключите этот сервер в `/mcps`, чтобы получить новую инструкцию и описания инструментов. Отдельная панель разрешений OpenCode — другой уровень: [правило `permissions`](https://opencode.ai/v2/docs/permissions) с `effect: allow` для конкретного `<имя-сервера>_assistant_confirm` разрешает вызов без панели, но не отменяет согласованный объём задачи или серверные проверки. Глобальное разрешение всех инструментов для этого не требуется.

Некорректная версия JSON-RPC, id, не-объектные аргументы и дублирующиеся JSON-ключи не запускают инструмент. Уведомления без id не вызывают инструменты. После повреждённого входного сообщения процесс принимает следующий запрос; JSON-экранирование вывода не даёт некорректному Unicode в данных оборвать UTF-8 stdio.

Сервер объявляет MCP `2024-11-05`, не автоматически последнюю версию протокола. Клиент должен поддерживать эту версию. `ping` возвращает пустой результат до и после инициализации; id запроса — строка или целое число, не `null`/boolean/дробное число. Эти требования сверены с [сообщениями](https://modelcontextprotocol.io/specification/2024-11-05/basic/messages) и [ping](https://modelcontextprotocol.io/specification/2024-11-05/basic/utilities/ping) заявленной версии. Проверки stdio-процесса не заменяют отдельную проверку подключения в вашем конкретном MCP-клиенте.

### Контекст редактора только по запросу

По умолчанию отключён. Для подключения создайте отдельный локальный каталог с доступом только для вашей учётной записи: не внутри проекта и не его родитель. Укажите его абсолютный путь в `GODOT_AGENT_MCP_EDITOR_STATE` **и в окружении Godot, и в `env` конфигурации MCP**. Проект в редакторе и `--project` должны совпадать. Для редактора на Windows, например:

```powershell
$env:GODOT_AGENT_MCP_EDITOR_STATE = Join-Path $env:LOCALAPPDATA 'GodotAgent/MyGame-editor-exchange'
New-Item -ItemType Directory -Force -Path $env:GODOT_AGENT_MCP_EDITOR_STATE | Out-Null
& 'D:/Programs/Godot/Godot.exe' --editor --path 'D:/Games/MyGame'
```

- Вызов `context` с `{"sections":["editor","runtime"]}` возвращает пути текущей и открытых сцен, пути выбранных узлов относительно корня текущей сцены и флаг `running`. Это не снимок дерева игры.
- Чтобы не повторять те же данные, в следующем явном вызове передайте `if_revision: {"editor": "<revision из ответа editor>", "runtime": "<revision из ответа runtime>"}`. Неизменившаяся секция вернёт только `revision` и `unchanged: true`. Обычный `context` и сообщения чата не собирают эти данные автоматически.
- Для сообщения Godot об отсутствующей сцене отдельно вызовите `context` с `{"sections":["editor_metadata"],"path":"res://scenes/benchmark/siege_first_person_player.tscn"}`. `referenced: true` означает, что точная ссылка есть в `project_metadata.cfg`, но не подтверждает существование самой сцены. Содержимое `.godot`, исходники, свойства и журналы через этот доступ не возвращаются.

Данные выдаются только локальному MCP-клиенту в ответе на прямой вызов `context`. Встроенные `chat` и `assistant_turn` не получают этот контекст даже при запросе своей модели. Дальнейшая передача данных из прямого ответа зависит от MCP-клиента. `no_module` означает, что MCP не настроен для этого доступа, `no_bridge` — что свежего ответа от редактора этого проекта нет. Закрытие редактора прекращает выдачу. Чтобы отключить доступ, удалите переменную окружения и перезапустите соответствующий процесс.

### Проверка GDScript движком

В окружении MCP задайте `GODOT_AGENT_VERIFY_HEADLESS=1` и абсолютный `GODOT_AGENT_GODOT_BIN`, переподключите MCP, затем вызовите `verify` с `{"path":"res://script.gd","kinds":["headless"]}`. Проверяется копия одного скрипта во временном проекте, без запуска игры. Режим рассчитан на скрипты без контекста проекта: загрузка ресурсов при компиляции и статическая инициализация отклоняются. `checked: true` означает, что компилятор проверил вход; результат смотрите в `problems`. Если проверить вход не удалось, смотрите `unavailable`. Открытие Godot ничего не включает автоматически. `--validation off` в старом сообщении о недоступности — не переключатель MCP.

## CLI

Source-mode команды запускаются в PowerShell из корня аддона. Сначала укажите проект и **внешнее** состояние. `--state-dir` имеет приоритет над `GODOT_AGENT_STATE_DIR`; не меняйте эти пути между preview, подтверждением и откатом.

```powershell
$project = (Resolve-Path ../..).Path
$state = Join-Path $env:LOCALAPPDATA 'GodotAgent/MyGame-cli'
$env:GODOT_AGENT_GODOT_BIN = 'D:/Programs/Godot/Godot.exe'  # укажите свой путь, если Godot не в PATH
python -m python.channels.cli.main --project "$project" --state-dir "$state" health
python -m python.channels.cli.main --project "$project" --state-dir "$state" tools list
python -m python.channels.cli.main --project "$project" --state-dir "$state" chat "Покажи дерево проекта"
python -m python.channels.cli.main --project "$project" --state-dir "$state" repl
```

Это отдельные примеры, не скрипт для слепого последовательного выполнения; из `repl` сначала выйдите. Read-only режимы (read-only `chat` и `repl`) не записывают файлы проекта. `turn` обращается к `assistant_turn`: он может подготовить preview, но не даёт неявного согласия на запись.

```powershell
python -m python.channels.cli.main --project "$project" --state-dir "$state" turn "Подготовь скрипт res://agent_cli_example.gd"
```

Для воспроизводимого плана без обращения к модели подготовьте JSON **в каталоге состояния**, не в игре. Пример ниже создаёт только файл аргументов; `plan` вызывает `assistant_plan` и показывает `diffs`, не применяя их. UTF-8 без BOM подходит и для Windows PowerShell 5.1.

```powershell
New-Item -ItemType Directory -Force -Path "$state" | Out-Null
[System.IO.File]::WriteAllText((Join-Path $state 'create-file.json'), '{"action":"create_file","path":"res://agent_cli_example.gd","content":"extends Node\n"}', [System.Text.UTF8Encoding]::new($false))
python -m python.channels.cli.main --project "$project" --state-dir "$state" plan --action-file "$state/create-file.json"
```

Проверьте ответ `ok: true` и каждый diff. Для следующих команд задайте `$planId` и `$digest` реальными `result.plan_id` и `result.digest` именно этого preview. **Выберите один вариант**, а не выполняйте оба:

```powershell
python -m python.channels.cli.main --project "$project" --state-dir "$state" confirm "$planId" "$digest" --reject
```

Либо, только после своего решения применить показанные изменения:

```powershell
python -m python.channels.cli.main --project "$project" --state-dir "$state" confirm "$planId" "$digest" --approve
```

`confirm` вызывает `assistant_confirm`; согласие связано с `plan_id` и `digest`, а в журнале фиксируется `USER_CONFIRMED` до эффекта. Общий dispatcher и единственный executor плана остаются теми же, что у панели/MCP; прямой apply не заменяет эту границу. Устаревший preview или чужая последующая правка — конфликт, а не разрешение перезаписать файл.

После успешного применения сохраните `result.entry_id` квитанции как `$entryId`. Откат вызывает `assistant_rollback` с исходным `plan_id` и этой квитанцией; при конфликте он также откажется затирать чужие изменения:

```powershell
python -m python.channels.cli.main --project "$project" --state-dir "$state" rollback "$planId" "$entryId"
```

## HTTP уже запущенного дока

Откройте в Godot **Проект → Открыть папку пользовательских данных**. В ней лежат `http_endpoint.json` с адресом процесса и `godot_agent_token.txt` для заголовка `X-Agent-Token`. Не переносите их в проект. Панельный порт — `5000`; порт экземпляра, запущенного с явными `--project` и `--state`, смотрите в его каталоге состояния. Это JSON API панели, не MCP по HTTP.

Для проверки привязки откройте PowerShell **в папке пользовательских данных работающего проекта**:

```powershell
$endpoint = Get-Content ./http_endpoint.json -Raw | ConvertFrom-Json
$headers = @{ 'X-Agent-Token' = (Get-Content ./godot_agent_token.txt -Raw).Trim() }
Invoke-RestMethod "http://127.0.0.1:$($endpoint.port)/init" -Method Post -Headers $headers -ContentType 'application/json' -Body '{}'
```

Ожидается `ok: true` и корень вашей игры в `project_root`. Для вызова инструмента маршрут — `POST /tools/call`, тело — `{"name":"read","args":{"path":"res://project.godot","start_line":1,"end_line":3}}`, заголовки те же.

Если вызов отклонён, смотрите [коды HTTP, правила ввода и восстановление чата](http-resilience.md).

## Что подтверждают эти примеры

CLI/MCP smoke-check не является доказательством provider/browser live или полной готовности релиза. Независимые byte/SHA pins, старые эталоны и исторические отчёты сохраняются; добавлять исключения или заменять ожидаемое текущим выводом ради зелёного теста нельзя. Синтетический ответ и локальная страница не доказывают работу настоящего сайта провайдера.

Актуальные условия допуска находятся в [разработке и приёмке](development.md), незавершённые проверки — в [PROGRESS](PROGRESS.md), практические сценарии — в [ручном чек-листе](release-manual-checklist.md). Историческое покрытие из [карты документации](README.md) не означает успешного `full`/`release` для сегодняшних исходников и бинарников.
