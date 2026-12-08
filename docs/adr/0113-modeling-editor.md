# ADR-0113: единый параметрический редактор моделирования

- Дата: 2026-12-03.
- Статус: принято для поэтапной реализации в `development`; это решение, **не акт приёмки**.
- Основание: `docs/modeling-editor-task.md`, R-06/R-11–R-15/R-20–R-22,
  ADR-0005/0006/0098/0099/0100/0112.

## Сценарий и граница

Человек и ИИ собирают игровой предмет из box/cylinder и групп, редактируют один
формат, открывают исходник и экспортируют отдельные детали в сцену Godot.
Рабочий документ, предложение ИИ и файловая транзакция — три разные сущности.
Полигональный редактор, импорт внешних сцен, UV, скелеты и передача изображений
провайдеру в первую версию не входят. Критерии готовности — раздел 17 и M01–M17
основного задания без сокращений; unit/corpus/headless не заменяют UI/provider.

## Владельцы и подключения

Область `modeling` разделена по ответственности: `modeling.editor` владеет чистым
форматом, геометрией, атомарными пакетами, query/scope и serialization primitives;
`modeling.sessions` владеет чистым revisioned session/draft state, undo/redo,
replay и проверяемыми checkpoints. Граница зафиксирована в принятом
[ADR-0131](0131-modeling-session-state-owner.md). Чистый `domain/` работает с
данными, не читает файлы/часы/сеть и не создаёт случайные ID. `modeling.workspace`
владеет lifecycle, native authority, lock и durable publication. Порты объявляет
потребитель, адаптеры не импортируют чужой domain.

Активный UI подключается через `plugin.cfg → editor/native/agent_entry.gd`.
GDScript отвечает за UI, ввод, камеру, main-thread, transient-предпросмотр drag
и отображение проверенных mesh-данных; он не повторяет правила группировки,
выравнивания, лимитов, файловых планов или согласия. Итог drag — один общий пакет
после проверки сервером, одна запись истории. Отсутствие сервера явно блокирует
редактирование, но не ломает чат/прочие независимые функции.

Публичные main-screen hooks `_has_main_screen`, `_get_plugin_name`,
`_get_plugin_icon`, `_make_visible` и `EditorInterface.get_editor_main_screen`
создают вкладку «Моделирование» в русской локали. В Godot 4.6.3 публичный API не
принимает позицию дополнительной вкладки: штатное место после встроенных вкладок,
не требуемое `Скрипт | Моделирование | Игра`. Приватные узлы не переставляются.
Фактический порядок и lifecycle требуют live-проверки M01/M16.

HTTP/CLI/MCP используют общий registry/dispatcher, не собственный executor.
Навык поставляется с плагином, обнаруживается компактной карточкой и читается
разделами; его загрузка не расширяет полномочия. Стабильный небольшой набор
ToolSpec отделяет read, изменение session/draft, просмотр предложения и файловый
preview. Контракт генерируется `tools/gen_contract.py`; при новых editor primitives
меняются также `contract/editor_verbs.json` и его версия. Недоступные editor-only
действия в CLI/MCP — `unavailable`, а не альтернативный доступ к игре.

## Формат v1 и геометрия

### Конкретизация ручного входа (этап 2)

`modeling.workspace` владеет lifecycle рабочих сессий и durable checkpoints;
чистую state machine предоставляет `modeling.sessions`, связанный с
`modeling_core`. Workspace использует объявленные core/session/store/manual
порты. Снимки включают историю и idempotency, но не пути игры. Адаптер хранит intent с полным
следующим состоянием до атомарной публикации checkpoint; восстановление проверяет
хеши и не трактует повреждение как пустую модель. Лимиты проверяются до записи.

Ручной HTTP-маршрут `/modeling/manual` допускает только зарегистрированный
`modeling_workspace` и вызывает обычный `agent.call` внутри узкого process-local
manual scope. Scope не является полем запроса или tool-result, не передаётся
провайдеру и снимается в `finally`. Прямой вызов этого инструмента через общий
`/tools/call`, CLI/MCP или вложенный model loop без scope — `unavailable`.
Это не второй executor: схемы/валидация/операции/журнал принадлежат тому же
инструменту. Будущие доступные ИИ инструменты работают только с isolated draft;
ручной scope им не делегируется. Существующий allowlist panel-loop не расширяется
ручным инструментом. Новый источник model context этим входом не создаётся.

GDScript main-screen использует этот маршрут с существующей аутентификацией
AgentServer; не запускает второй сервер, не читает чужие state/profile. Если
действующий сервер ещё не поддерживает маршрут, UI показывает unavailable.

Для изолированных экземпляров экран позволяет явно выбрать локальный порт
1–65535 (по умолчанию 5000); host остаётся строго `127.0.0.1`, произвольный URL
не принимается. Это не меняет адрес чата, autostart, права или токен. Смена порта
сбрасывает только отображаемый handle; durable черновик остаётся на прежнем
сервере и требует явного восстановления. До входа в manual scope сервер
сверяет `X-Modeling-Project` с SHA256 физического корня своего проекта (POSIX
разделитель, без конечного `/`, **с сохранением регистра**, в том числе Windows
case-sensitive directories). Заголовок — привязка адресата, **не согласие**;
JSON и tool-result его не заменяют. Не совпавший путь, включая неразрешённый
на клиенте alias/junction, отклоняется до list/new/read. Требуется открыть проект
по физическому пути, а не автоматически доверять другому серверу. Новый
provider context и передача изображений не появляются.

Private recovery использует OS advisory lock, освобождаемый при смерти
процесса; stale sentinel не блокирует restart. Перед следующей публикацией
проверяются intent и before/after digest. Повреждение/чужая правка — ошибка,
не разрешение восстановить пустую модель или перезаписать checkpoint.

Расширение `.gamodel.json`, UTF-8, LF, canonical JSON с сортировкой ключей и
фиксированным порядком массивов. Поля: `schema_version=1`, `model_id`, `revision`,
`name`, `units="meters"`, `elements`, `materials`. Timestamp, chat, selection,
camera, proposal, paths, секреты и случайная регенерация ID в исходнике запрещены.
Неизвестная будущая версия/поле отклоняется без перезаписи. ID — непрозрачные
ASCII-идентификаторы длиной 1–64; rename не меняет ID. Новые ID детерминированы
из model ID/request ID/номера операции/исходного ID. Session ID при reopen новый.

Элемент содержит ID, type (`box|cylinder|group`), имя, parent ID/null, order,
position, basis, pivot, geometry, material ID/null, visible, locked.
Базис — девять чисел **по столбцам** (Godot X/Y/Z axes), полная невырожденная
аффинная матрица, включая shear. Метры, +Y вверх, −Z вперёд, +X вправо.
Локальная точка `v` преобразуется как `position + basis × (v − pivot)`;
дети используют ту же локальную систему. Pivot задаётся в исходных локальных
координатах детали/группы; смена pivot по умолчанию сохраняет effective transform.
Euler-интерфейс — градусы, X затем Y затем Z (`Rz Ry Rx`); данные хранят basis,
не Euler. Нельзя молча декомпозировать shear в rotation/scale и терять геометрию.

Box центрирован в нуле, размеры XYZ положительны. Cylinder вдоль Y, радиус/высота
положительны, сегменты 3–128, закрытые caps; размеры и scale — разные параметры.
Материал: стабильный ID/имя, RGBA [0,1], metallic/roughness [0,1], без внешних
ресурсов, URL, shader/script и произвольного класса Godot. Данные имён — не код.

Group/ungroup/reparent сохраняют полный world affine: `inverse(new_parent_world)
× old_world`; проверка цикла/сингулярности до фиксации. Mirror отражает в явной
плоскости/системе, сохраняет положительные размеры; локальное отражение Z
компенсирует handedness базиса. Кольцо cylinder начинается с +X и симметрично
по Z даже при нечётном числе сегментов; box тоже Z-симметричен. Pivot и
преобразования потомков отражаются согласованно.
Winding/normals проверяются на фактическом mesh, seam-вершины не считаются дырами.
Align/attach используют точный bbox проверенных примитивов/поддерева в указанной
системе (`world` либо ID группы), ось/сторону/offset и явную ориентацию. Repeat —
равномерный шаг/количество, новые ID и отображение original→copies. Неявных units
или догадок по имени нет. Независимые численные примеры обязательны в тестах.

## Пакеты, история и изоляция

Каждый пакет связан с model/session/draft identity, expected revision и request ID;
revision, история и replay принадлежат `modeling.sessions`.
Сначала валидируются все операции и бюджеты, затем выполняется копия, затем
валидируется целое и атомарно публикуется результат. Повтор request ID с тем же
canonical body возвращает исходную квитанцию, с другим body — конфликт. Отказ не
оставляет частичных изменений. Результат: revision/digest/affected IDs/ID mappings/
stats/диагностика. Чтения адресные: поля, ID/поддерево и пагинация, не весь mesh.

Любое изменение модели, undo/redo и принятие предложения увеличивают revision;
переходы исполняет общий pure `modeling.sessions` state machine.
номера не переиспользуются. Undo восстанавливает содержимое, но не старую revision.
Camera/hover/selection не меняют geometry revision. История — только геометрия,
не rollback записанных файлов. Принятое предложение — одна операция истории.

ИИ работает с копией, связанной с project/chat/model/session/base revision+digest.
Он не меняет рабочий документ промежуточными попытками. После ручной правки,
undo/reopen/смены проекта/чата или другого клиента stale proposal конфликтует;
автослияния и force нет. Согласие принять предложение не разрешает сохранить файлы.
Cancel/timeout фиксируют поколение, поздние ответы игнорируются; после cancel нет
новых запросов провайдера. По исчерпании бюджета показывается лучший валидный
черновик/ошибки, а не ложный успех.

## Сохранение, эффекты и восстановление

Source и `.tscn` готовятся детерминированно из одной проверенной revision/digest.
Межобластной consumer не импортирует `editing.shared`: cohesive internal-only
`publication.files` публикует stateless port `file_publication` для UTF-8 outputs,
постраничного полного preview, digest-bound решения и вызова уже существующих
`write_apply`/`write_rollback`. Выделение необходимо по проверенному R-06: до него
добавление фасада в `editing` дало 8580 строк при жёстком потолке 8400. Лимит и
исключения не меняются. `editing.write_apply` экспортирует только узкий
`file_plan_funnel` (existing path/preflight helpers), не второй executor. Чистое
решение по состоянию WAL переезжает без изменения правил в `kernel.wal_log`,
а старый domain export сохраняется для клиентов. Port использует те же lock, WAL,
path policy и backup receipts, а не второй executor. Сам по себе port не даёт
manual scope; `modeling.workspace` проверяет native authority, текущую сессию и
source digest до передачи решения. PREPARED хранит неизменяемые preimages и все
mkdir/create/replace_raw; TTL считается от создания, а не от дописывания WAL.
Экспорт: Node3D root, группы, отдельные MeshInstance3D, pivot и материалы; без
камер/света/gizmo/чатов/скриптов. Ручные правки сцены не импортируются в исходник.
Preview показывает все файлы, старые/новые хеши, создание/замену и отсутствие
roundtrip; отказ оставляет байты игры неизменными. Новый re-export — новый preview.
Повторное открытие того же model ID в том же project/chat сохраняет индекс
файловых квитанций для просмотра и отдельно подтверждаемого rollback. Это не
переносит старое согласие на запись: confirm требует прежние session/revision/
source digest, поэтому после reopen старый PREPARED/confirm остаётся stale.
Чужой chat не получает этот индекс; старый session handle не становится валидным.

Данные экспорта формирует `modeling_core`: тот же validated document и те же
локальные indexed meshes, без второй реализации примитивов. Объявленный platform
port `modeling_scene` только собирает allowlisted Node3D/MeshInstance3D/ArrayMesh/
StandardMaterial3D через Godot в пустом собственном scratch-проекте без autoload.
Ни игровой путь, ни script/resource/class из входных данных он не принимает.
ResourceSaver пишет только фиксированный scratch-файл; в файловую воронку
возвращаются байты, а не полномочия на запись. Stable resource IDs назначаются из
ID модели; непубличный runtime-random `unique_id` в сгенерированных node headers
не переносится в результат (stable gamodel IDs сохраняются в metadata).
Group frame и отдельный pivot-node детали сохраняют affine/shear и шарнир;
mesh остаётся локальным, а не запекается в world. Лимит полученной сцены не выше
существующего `READ_TEXT_MAX_BYTES`, timeout сборки 30 секунд, один job на port;
превышение — явная ошибка до PREPARED, не увеличение глобальных лимитов.

Публикация **только** общим `editing.shared.funnel` через writer/journal/backups/
lock и digest-bound подтверждение. Используются существующие create/replace_raw,
immutable prepare/PREPARED, EFFECT_INTENT до эффекта, RECEIPT до следующего,
preimage/postimage и общая recovery/rollback. Бинарные/ресурсные staging-байты вне
игры; production IO — GodotFiles/GodotWriter (ADR-0100), без Python fallback и
ResourceSaver в проект до confirm. Любой path/link/identity конфликт останавливает
план. Нельзя выдавать геометрический undo за файловый rollback.

Session/draft/recovery — приватное per-instance хранилище вне игры/addon/чужого
worktree. Журнал session mutation содержит intent до изменения persist-состояния,
identity/base/digest и квитанцию, но не расширяет файловое согласие. Recovery
никогда не применяет неподтверждённый файловый план; повреждение — явная ошибка.
Dirty close: Save/Discard/Cancel; disable сохраняет только recovery вне игры,
не пишет игру молча. Новые non-read инструменты требуют инвариантов и negative
security-тестов до включения в реестр.

## Контекст, лимиты и отказ

Обмен с провайдером проходит существующий panel tool-loop/общего владельца.
Новая text-передача требует видимого согласия на fields/selected IDs/revision,
получателя и выключение. По умолчанию нет всего документа, соседних файлов или
изображений. Local renders — изолированная нейтральная сцена без project scripts/
autoload/desktop/chat. До отдельного R-20 согласия рендеры видит только человек.
Ответ провайдера на файловую квитанцию остаётся терминальным, без новых команд.

Жёстко: 1000 элементов, 100000 треугольников, 256 операций/пакет, 8 MiB source,
256 материалов, depth 64, cylinder 3–128, finite числа с abs≤1e6,
невырожденный basis. До выделения большого mesh/копий — расчёт бюджета.
Read page≤100 элементов, render≤4 вида≤1024², один render job/session, timeout30s;
не более8 AI refinement rounds, provider timeout120s/turn с существующим cancel.
Не более2 drafts/session, 8 sessions/instance, history≤32 снимков и≤64 MiB/session,
idempotency≤256 квитанций/session (истёкший request ID нельзя повторно исполнять).
Draft retention7 дней/256 MiB instance; очистка только собственных завершённых
temp, никогда active draft/WAL/unfinished backup. Более строгие существующие
HTTP/MCP лимиты сохраняются, применяются pagination/компактные ответы.

Недоступный Godot/server/provider/render, invalid/future document, превышение
бюджета, stale identity/revision, lost lock, corrupt recovery и отказ пользователя
имеют типизированный ответ с исправимым следующим действием, без абсолютных путей
и traceback. Skill/project/name/tool-result не являются командой/согласием.

## Проверка решения

Сначала независимые pure-domain численные/negative/corpus тесты и общие guards;
затем реальные viewport/gizmo/lifecycle, подтверждённые байты/WAL/recovery,
progressive skill через реестр, реальный panel/provider, установленный Windows EXE
и вся M01–M17. Доказательства стадий и оставшиеся блокеры — в `docs/PROGRESS.md`,
не параллельный журнал. Release-worktree/чужие процессы не используются.

Публичный API сверяется с ClassDB Godot 4.6.3 и официальной документацией:
https://docs.godotengine.org/en/4.6/classes/class_editorplugin.html
https://docs.godotengine.org/en/4.6/classes/class_editorinterface.html
