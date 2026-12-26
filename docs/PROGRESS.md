# Открытые проверки

Здесь незавершённые проверки (воспроизведение, последний результат, блокер и следующее действие) и компактный регрессионный минимум. Порядок разработки и приёмки — в [development.md](development.md), идеи без воспроизведённого дефекта — в [future.md](future.md).

## 0.13.0 — продолжаем разработку, 26 декабря 2026

**Следующий шаг:** повторить `full` и приёмку свежих серверов после исправления
прав существующего `AGENTS.md` на Linux. `1c85dcf8` отложен: в Debian при
подтверждении `0644` изменялся на `0600`, откат восстанавливал только байты.
В повторную проверку входят `release` на установленных файлах в Git и
сопоставление байтов и прав на временных проектах из обеих пар ZIP.

[План, очередь задач и результаты](plan-v0.13.0.md). Исходная точка — `992de26f`.
Исправлен пропуск `Grid.cs` в `search`: полная сигнатура и фильтр `.cs` находят
объявление, без фильтра виден также вызов из GDScript. Проверено на Windows
через stdio MCP из исходников и тестового EXE. Прошли диалоги настройки
`AGENTS.md`, отказ, откат, числовые экспорты и запуск плагина. Для
[`4c09c246`](https://github.com/zzzlichzzz/Godot_agent/commit/4c09c2465bf843f8036a424c7043e5e2a17d5612)
локальный `quick` прошёл: 718 выбранных тестов без пропусков, проверки
`project_text.search` и `assistant.write`. В план внесены задачи 05–09 о
задержках и размере ответов, а также № 10: `tree` отклоняет `scripts/player/`,
хотя с `res://` находит оба скрипта. Повторено на исходниках и Windows EXE.
Для задач 01–03 [свежие сборки](https://github.com/zzzlichzzz/Godot_agent/actions/runs/51849717895)
прошли 766 выбранных сценариев Windows и 767 Linux без пропусков. [Сверка с Git](https://github.com/zzzlichzzz/Godot_agent/actions/runs/51851420460)
подтвердила оба файла `4cf6154c`. На Windows установленный EXE прошёл поиск C#,
два запуска редактора и 13 операций настройки с точным восстановлением.
Задачи 05–10 реализованы по [ADR-0151](adr/0151-mcp-navigation-views.md).
Для `scripts/player/` на временном проекте было 809 запросов каталогов на
12 чтений, стало 3 на те же 12. Медиана пяти повторов из OpenCode 2.4.3
снизилась с 1 117 до 29 мс. Сравнение, выбор текстового формата и границы
замера записаны в плане. Отдельный локальный тест symlink требует прав Windows
(`WinError 1314`); обязательны нативные CI.

## Отложенный кандидат `v0.12.2` — подготовка сцены с числовыми экспортами, 23 декабря 2026

Ветка `release/0.12.2` создана от `35dd157a` из `release/0.12.1`. На временной
копии проекта с Godot 4.8 Mono и сервером 0.12.1 даже один `add_node` и команда
`create_scene_component` получили `denied`. Устранение первого отказа на копии
выявило второй: сначала константа со смещением, затем маска физики в другом
скрипте. [ADR-0149](adr/0149-inert-numeric-exports.md) описывает допустимые
значения и отказ до запуска Godot. В исходниках прошли четыре сценария на
восстановленной сцене и один на текущей: preview без записи, confirm только
целевой сцены, после каждого rollback все 508 файлов совпали побайтово.

Обновлены подсказки `assistant_plan` и диагностика `plan.command`, `description`
и `checks` у структурного действия. Пределы 20 структурных и 30 текстовых
операций сохраняются. В шестом сценарии добавление внешней сцены и метки на
сервере 0.12.1 воспроизвело отказ, на исправленных исходниках после отката
совпали все 509 файлов. Первичная версия `e9130302` прошла `quick` (81 случай),
но дополнительная сверка в Godot 4.6.3 и 4.8 показала потерю точности при
преобразовании `1.46 - 1` в один литерал. После исправления на каждом движке
совпали значения и типы 191 числового поля. Состав и ограничения исправления —
в [заметках к кандидату](release-notes-v0.12.2.md).

**Проверки Windows и Linux.** На `5aa10040230b7dea6671b2805f2728997f29b589`
прошли локальный `quick` и [patch 51303494059](https://github.com/zzzlichzzz/Godot_agent/actions/runs/51303494059)
с `artifacts=both`. На каждой платформе прошли 383 случая из 14 файлов, 63
модульных теста `assistant.write` и 25 `editing.scene_ops`, без пропусков.
Обе сборки установлены в `python/dist/` в коммите
`d9cdb9be5e8b4823c07e6c031939272e43c70af6`. [Повторная проверка 51307149731](https://github.com/zzzlichzzz/Godot_agent/actions/runs/51307149731)
заново выполнила общие проверки и подтвердила совпадение окружений, состава
тестов, поведенческого отпечатка и SHA256 файлов в Git с первым запуском:

| Сервер | Git mode | SHA256 |
|---|---|---|
| Windows x86-64 | `100644` | `89b75f455ec65e67f8148fa835866d699deb93f368de562a5713e2fc23f3ce41` |
| Linux x86-64 | `100755` | `ecc08494eb6f59e553fdbe9136f85a0813b546d80420ca009862a58c081502cb` |

**Установленный сервер.** Windows 10 Pro 19045, Godot 4.8 Mono `6b1d9928d`.
Все шесть сценариев выше прошли через MCP на отдельных копиях. После отката
совпали 508 файлов в первых пяти и 509 в шестом. На синтетическом проекте
проверены отказ без записи, `stale_plan` при изменении константы, повторное
открытие с нулевыми переопределениями и откат после перезапуска с сохранением
UID. Из четырёх архивов `d9cdb9be` каждый повторно собран побайтово одинаково.
На Windows прошли 22 сценария MCP из ручной поставки, обновление и откат;
отдельно прошли четыре сценария HTTP с тем же EXE.

Для `992de26f` на обеих платформах прошли [full](https://github.com/zzzlichzzz/Godot_agent/actions/runs/51433124631)
и [release для файлов в Git](https://github.com/zzzlichzzz/Godot_agent/actions/runs/51839415763).
Владелец принимал риск пропуска личной проверки для прежнего состава;
ручная приёмка осталась открыта. Публикацию и перенос в `main` отложили.
Черновик на GitHub и архивы 0.12.2 не используются для поставки 0.13.0.

## Выпуск `v0.12.1` — patch/reuse и candidate validation прошли; опубликован по решению владельца — 21 декабря 2026

Кандидат находится в `release/0.12.1` и создан от проверенного `development`
commit `7c89f26f15c99fd818163f5a5b30340edbe0ac00`. Объём ограничен исправлениями
MCP: запросы `functions` с обязательным `path`, плоская публичная схема
`assistant_plan.action`, безопасный `ResourcePath` для `edit_scene` с проверкой
зависимости, естественный `value:null` для очистки nullable-свойств,
дедупликация структурных вариантов схемы, сохранение локальных пространственных
алиасов `Node3D` и lossless parent-first порядок после `reparent_node`. Это
исправления того же MCP/scene пути, не новые механики из `development`.

**Последняя проверка кандидата и committed-byte reuse.** [Cross-platform patch 50763391150](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50763391150)
прошёл на source commit `b76f01f9e9b4260849ef9e9d8edbcdf17a29636a` на Windows и
Linux; оба выбранных native patch job и агрегирующий job завершились успешно, без
ошибок и skips в выбранном наборе. [Committed-byte reuse 50768366472](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50768366472)
прошёл на точном binary commit `bc529e60c48cde71c86488b4f37e5db3a665c5c5`:
оба native job проверили committed server bytes и повторили patch selection. Это
patch gate, не `full`/`release`; соответствующие strict jobs и общий `quick` в
workflow намеренно skipped, поэтому такая проверка не заявляется как полная
приёмка. В `python/dist/` установлены точные проверенные кандидаты: Windows
`4c462d74c82b71efb7cfd7ac8acadfb79a4af6d10c61c039313cf5e78b8f48b1` (Git mode
`100644`), Linux
`f08bf5fb84e026d2766195b2f72f0e4a57f312fe604b3b92211c5cc6faaceb6d` (Git mode
`100755`). Актуальные run/artifact identities и финальные ZIP/SHA256 фиксируются в
[release evidence](../.github/release-evidence/v0.12.1.json).

**Попытка полного gate после публикации — отклонена до переноса в `main`.** Run
[50877875133](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50877875133)
на точном `3e2b2ab2236583574076022c48777b36b46a7ffa` завершился `failure` на
обеих платформах. Единственный offline failure —
`test_native_source_pin[node_refactor]`: после `64d93bad` текущий
`python/substrate/editing/node_refactor.py` имеет 46977 байт и SHA256
`70bf461769656da5dc2f34aa1365d5f0512c41f827a811a5bdac01acaf5e0b4e`, тогда как
fixture всё ещё ожидала прежние 46881 байт. Все остальные offline-тесты прошли;
native live также прошёл (Linux 246, Windows 247 случаев). Это stale test pin,
а не сбой MCP/продуктового поведения. Pin исходника и его self-hash обновлены;
локальные `test_native_tools.py` и `test_plan_path_capture.py` проходят. Повторный
[full 51006599986](https://github.com/zzzlichzzz/Godot_agent/actions/runs/51006599986)
на `35dd157a973fb9eb26be6ae49cadb83187e5e6b3` прошёл 22 декабря 2026: Windows,
Linux и Strict verification завершились успешно.

**Аудит установленного MCP в `mmorpg`.** Точная Windows manual поставка из
`bc529e60` установлена только во временную копию; однопроцессный MCP и два MCP с
общим state прошли read/preview/confirm/apply/rollback, конкурентный проигравший
confirm получил штатный `conflict`, ни один probe-файл не остался. Наблюдавшаяся
пара процессов соответствует PyInstaller onefile parent/child, а не двум MCP.
Pose smoke без Agent прошёл 538 checks. Shader `#include` tokenizer failure
воспроизведён и без Agent на пути voxel-atlas plugin с `CACHE_MODE_REPLACE`; это
не MCP/Agent дефект. Все сценарии выполнялись на disposable копиях проекта; итоговые
логи находятся вне репозитория в
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-chat-audit-20261221/`.

**Ранее проверенная spatial/reparent серия.** [Patch 50677241184](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50677241184)
прошёл на `64d93bad3463d90bf834f7490863600006c302ff` с модулями
`assistant.write`, `editing.scene_ops`, `scene_model.node_reparent`, восемью
выбранными тестовыми файлами и `artifacts=both`. Windows и Linux прошли по 14
checks и 155 выбранных случаев без ошибок/skips; общий поведенческий SHA256 —
`6448c1d41669130b84182b70a3ff9fc1c1704277cad6e4049825b1a30c8053f2`. Все четыре
официальных CI artifact digest и три job logs сверены. Точные native bytes
установлены в `python/dist/` и закоммичены в
`412766a6cb081d3c95a9f33e6bf42f1de9f4de9e`: Windows
`d2ab559407eb34361c8363c5dceb4f2de41380344b16528e56142eccf4699ebe`, Linux
`3fb83522fde6c6434b526103614312c008fa77470d3c64f0aa9f758bac1ea952` с Git mode
`100755`. [Committed-byte reuse 50681654591](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50681654591)
прошёл на этом commit с `reuse_run_id=50677241184`; selection, behavior fingerprint,
environment и native SHA совпали, обязательные guards запущены заново.

**Windows installation и архивы.** Точная committed Windows-кандидатура была
установлена на disposable project. Прошли 14 installed-MCP случаев: три прежние
проверки и 11 новых проверок spatial aliases и local/instance reparent. Проверены
отказ update helper без согласия, отсутствие эффектов до preview/confirm, approved
apply/rollback, сохранение пользовательских байтов и `plugin.gd.uid`, точное
восстановление snapshot. После обновления этого журнала четыре ZIP (Windows/Linux,
full/manual) были независимо собраны дважды с совпадающими архивами и sidecars;
payload сверен с Git blobs, manifest, ZIP/Git modes и UID. Для каждого архива
повторно проверены CRC, exact entries и canonical manifest. SHA256, точный
packaging commit и receipt итоговой проверки находятся в
[release evidence](../.github/release-evidence/v0.12.1.json). 21 декабря 2026
владелец явно разрешил публикацию patch-релиза, приняв риск непроведённой ручной
приёмки. Эти сценарии не выдаются за PASS; решение и границы зафиксированы в
release evidence. Релиз опубликован: [GitHub Release `v0.12.1`](https://github.com/zzzlichzzz/Godot_agent/releases/tag/v0.12.1),
annotated tag `v0.12.1` указывает на `326ec6c0b2e0f8c24d4ac3e48951db54a69f055a`.
После публикации все восемь ZIP/sidecar assets повторно сверены через GitHub API:
размеры и SHA256 совпадают с локальным receipt и release evidence.

**Локальные source-проверки.** Полный no-skip quick с Godot 4.6.3 и временным EXE
текущего source прошёл все guards и три модуля; 155 выбранных тестов без ошибок и
skips, включая 159 reparent unit и 32 corpus. Отчёт:
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-final-quick-stable-20261220.json`.
Первый полный профиль без `GODOT_AGENT_TEST_SERVER_EXE` завершился `needs_live` и
не принят. Предыдущий полный прогон с 155 успешными случаями был отклонён из-за
изменения release-документации во время проверки; повтор с неизменным worktree
прошёл.

**Исторический gate до этой серии.** [Patch 50657559120](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50657559120)
прошёл на `42c24447a367a62ebe06889f8b986f6b26f7ef5a`; его scope и native bytes не
включали исправления пространственных алиасов и порядка reparent. Он остаётся
историческим свидетельством и не заменяет свежие patch/reuse выше.

Ручной PASS владельца и provider acceptance не заявляются. Владелец отдельно
разрешил опубликованный patch-релиз с pending ручной приёмкой; waiver не считается
прохождением сценариев. Владелец отдельно разрешил перенос в `main`; до него
остаётся закрыть применимые пункты ручной приёмки. Прежние full/patch/reuse
ниже — исторические свидетельства.

**Повторный аудит чата.** Неизменяемый снимок `c9ded9829dce26cd06879ecc6c1c73e3dcd850f8ab9dc61305d8f425cdc516e2`
охватывает 2 725 видимых сообщений. Индекс содержит 213 подозрительных записей;
все классифицированы в
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-chat-audit-20261220/audit-classifications.json`:
95 invocation/harness, 39 project/test, 36 safeguard, 28 environment, 10
product, 4 provider и 1 unestablished. Дополнительно проверены 304 warning-bearing
tool parts, из них 166 не входили в исходный issue index. Цитаты кода и документации
отделены от реально исполненных предупреждений; намеренные negative tests,
disposable-copy warnings, UID fallback, Jolt/environment и последующие успешные
parkour/pose прогоны не выданы за новые дефекты. Единственный подтверждённый
новый product defect — потеря subtree при standalone reparent при native exit 0;
пространственные `rotation_degrees`/`scale` также воспроизводили `property_missing`.
Точный исторический `course_x` после повторения на disposable-копии не воспроизвёлся,
его причина остаётся неустановленной.

**Текущая серия.** Исправление JSON `null` вошло в
`a91a9d7837cec34e9dbcbaa3cd0fe989b0c6ace9`: `set_node_property` больше не
отклоняет очистку nullable-свойства до Godot как `Expected object`. Нормализация
переводит `null` в tagged `Nil` только в scene-операции. Формы
`{"type":"Material","value":null}`, отсутствующий `value` и nonnullable
`visible:null` остаются ошибкой. Регрессия проверяет десять путей
`material_override`, preview без записи, stale confirm, подтверждение, точный
rollback и контрольный tagged `Nil` через source и installed EXE.

В `499a3dc4be8702a9d4bcd67ed0c21a5130a6abb3` добавлены проверки `create_scene`:
пустая сцена, `add_node`, `instantiate_scene`, неполные операции и неизвестный
`op`. Валидные формы уже работали; нового production-исправления для создания
сцен нет. Публичный `assistant_plan.action` остаётся плоским; элементы scene
`operations` используют `op`. Сцены в проверках меняются только через
`edit_scene`/`create_scene`, текстовые файлы — через `transaction`.

**Harness и текущий source.** [Full run 50543510759](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50543510759)
на `499a3dc4` завершился failure: импортирующим `mcp` тестам был недоступен
`feedback_executable`, а collection guard смешивал независимую `RELEASE_0121`
ревизию с исторической replay-цепочкой. `f7de9dd4` перенёс fixture в live
`conftest.py` и восстановил границы source pin. Затем
[full 50553408200](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50553408200)
на `f7de9dd4` выявил ещё один исторический pin, ошибочно наложенный поверх более
позднего `v0.12.1` слоя. В `2e23c422` тест послойно снимает сначала `before_0121`,
затем `OVERLAY_TREE`; runtime, frozen manifest и эталоны не менялись.

В `2e23c422` strict `full`/`release` также получили независимый timeout 4500 s
на suite. Это учитывает прежний Windows live timeout, но само по себе не было
доказательством успеха.

**Исторический full gate.** [Full run 50586370009](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50586370009)
завершился **success** на точном `2e23c42245a11d05414241e3a86af96a2b4a2218`.
Оба native report имеют `status=ok`, `native_complete=true`; агрегирующий Strict
verification job также прошёл. Windows: 13 284 offline и 215 live; один штатно
deselected offline, без ошибок/skips. Linux: 13 270 offline и 214 live; штатно
deselected 14 offline и 3 live, без ошибок/skips. Поведенческий source SHA обоих
отчётов — `649209539fc620a9df1e1504c222f848c7a19ddc8375e09508f1ccebdd639134`.

SHA256 native reports: Windows `e12115be6f039833386167517641a56d678ad8604ec3665d6a0a245e43fd27e7`,
Linux `3d06ada529120839bd7df40b12cbab3a6cfe03ce8e8c70199e21d069b37d472e`.
CI candidate binaries совпали с hashes внутри reports: Windows
`913b51bec3e74cabe6ee4a3ed84feadbe04d487ad5bc6f72a1945085001e2b70`, Linux
`3a2f24e595970332a3e954c2765e6ebe6ae8bb13f12c0c52f91dc1735f21c127`. Локальная
копия обеих verification evidence и job logs:
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-full-50586370009/`.

**Исторический risk-scoped patch.** [Patch run 50592755928](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50592755928)
завершился **success** на `9b7b8e60ff09f958a30bc9aad975eba694642424` с
`artifacts=both`. Windows и Linux reports имеют одинаковые selection и
`patch_behavior_sha256=46a37cdbad3a986380ced9da4fe54960cdf6a0e03e1a2fc23e903558e967c274`;
в каждом `status=ok`, `patch_complete=true`, все 11 checks прошли, выбранные
тесты — 795 passed, 0 errors и 0 skips. Штатно пропущенные quick/full проверки
не входят в patch scope. Отчёты привязаны к source SHA
`72dd447922c4edf02df5951dc3c86eb3c1baf8ffa6e4fb225012bddc07fbd53d`.

SHA256 reports: Windows
`32e43f4a4af1dda32a123b94736122529aab875ad46d6d5dcc0c48ab889001af`, Linux
`b0e6eef6d67629f183a96766e71ca2c1a9be5b13102c08c5538fbf65fbc12e7c`. Windows
candidate SHA256 —
`fd68571b6c21e49b51932717071ff3d5c87c30a8cc584fb5151169bbe35435ee`; Linux —
`4fb7c1f4ba908e8b1814f65c8ea1e74d1a342a2e6bf257ed4b4e8b4f5efc018c`. Оба
candidate SHA совпали с report; Linux archive SHA256
`4fa5c75088168e71d889299226bd66a6e8cf2ad850d1425468882922b0318246`, извлечённый
файл имеет mode `755`. Локальные CI reports/logs и подтверждённые GitHub artifact
digests сохранены в `C:/Users/Lich/AppData/Local/Temp/opencode/v0121-patch-50592755928/`.
Точные candidate bytes установлены в `python/dist/`; их SHA совпадают с reports,
а Git modes сохранены: Windows `100644`, Linux `100755`. Первый patch проверил
собранные кандидаты; их committed bytes подтвердил следующий reuse run.

**Исторический committed-byte reuse.** [Reuse run 50594462371](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50594462371)
завершился **success** на `7e23dedab6acd8c1295f08e84e6be674e53962c7` с теми же
двумя модулями, семью тестами, `artifacts=both` и `reuse_run_id=50592755928`.
Windows и Linux reports имеют одинаковые selection и
`patch_behavior_sha256=46a37cdbad3a986380ced9da4fe54960cdf6a0e03e1a2fc23e903558e967c274`;
в каждом `status=ok`, `patch_complete=true`, все 11 checks прошли. Выбранные
795 случаев повторно зачтены из первого patch без ошибок и skips. Оба report
привязаны к source SHA `da20282ecec154c231b32bef4701a32ca6bda9a644df34053609232312b3c0ea`
и к первому patch `9b7b8e60ff09f958a30bc9aad975eba694642424`.

SHA256 reuse reports: Windows
`5b88a8f43675b4441c4424fc4ca4dc2da6a8f4416042df9df14a398a6a02d8fc`, Linux
`9b24b3b5231a4396722ffad7605a0f81b051062166148b0ce393052e0397f9b2`. Native
hashes в reports совпали с закоммиченными Windows `fd68571b6c21e49b51932717071ff3d5c87c30a8cc584fb5151169bbe35435ee`
и Linux `4fb7c1f4ba908e8b1814f65c8ea1e74d1a342a2e6bf257ed4b4e8b4f5efc018c`;
Git modes — `100644` и `100755`. Артефакты обоих report и три job logs
сохранены и проверены по официальным GitHub digest в
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-patch-reuse-50594462371/`.

**Исторические native bytes до spatial/reparent fixes.** Эти бинарники были
приняты прежними patch и committed-byte reuse, но не содержат текущих исправлений.
Run `50657559120` ниже подтверждает только свою тогдашнюю версию. После нового
patch run `50677241184` свежие кандидаты скопированы в рабочий `python/dist/`, но
ещё не committed и не подтверждены повторной проверкой committed bytes.

| Поставка | SHA256 | Git mode |
|---|---|---|
| `python/dist/godot_agent_server.exe` | `fd68571b6c21e49b51932717071ff3d5c87c30a8cc584fb5151169bbe35435ee` | `100644` |
| `python/dist/godot_agent_server` | `4fb7c1f4ba908e8b1814f65c8ea1e74d1a342a2e6bf257ed4b4e8b4f5efc018c` | `100755` |

Эти байты зафиксированы в `5bfcf8b494af8f7513bac8f77d8be4e6856f4c8b` и
подтверждены committed-binary path в reuse run `50594462371`.

**Предварительная упаковка.** Четыре ZIP и sidecars на `f7de9dd4` были
воспроизводимы и сверены с Git blobs, manifest, modes и UID, но это только
preflight. После изменения source эти байты устарели; старые package directories
и прежняя квитанция не являются финальными и не передаются владельцу.

**Найденная при ручной проверке schema-ошибка.** Клиент Code Mode отклонил один
`edit_scene` с четырьмя допустимыми `reparent_node`: в опубликованном
`assistant_plan.action.operations.items.oneOf` точные варианты операций сцены
повторялись из `create_scene` и `edit_scene`, поэтому клиент выдавал
`Expected exactly one member to match` ещё до вызова сервера. Дубликаты удалены
при объединении вариантов; `contract/capabilities/assistant_plan.json` пересоздан,
добавлен тест уникальности схемы. Четыре приведённые операции соответствуют
серверной форме; вызов со смешанным `plan`, `edit_scene` и `value` tagged bool
проходит локальную `packages.split`. `project_command` не входит в допустимые
шаги смешанного `plan` и должен вызываться отдельно. Исходный общий
`invalid_input` для смешанного пакета по переданному сокращённому фрагменту не
воспроизведён; если он повторится, нужен точный аргумент `assistant_plan`.

Точечный quick без `--module`: guards и 40 выбранных случаев прошли; отдельный
тест отсутствия дубликатов проходит, `gen_contract --check` проходит. Полный
`quick --module assistant.write` локально не завершён: пять module selfcheck
случаев не нашли Godot в этой среде. Поэтому он не считается успешным gate;
новый cross-platform patch с установленным Godot обязателен. Новый live regression
проверяет MCP schema и preview одного edit_scene с двумя reparent_node; статическая
регрессия проверяет уникальность всех вариантов `oneOf`. Предыдущие ZIP и
Desktop manual комплект были собраны до этой правки и больше не подходят для
ручной проверки.

**Архивы и ручная граница.** Четыре архива, ранее перечисленные в квитанции
`.github/release-evidence/v0.12.1.json`, проверены для прежнего source commit, но
теперь помечены как устаревшие после schema fix. Не устанавливайте старый Desktop
manual комплект. После patch и committed-byte reuse нужно заново собрать и
проверить четыре ZIP, sidecars, manifests, Git blobs, modes и UID, затем заменить
Desktop handoff только актуальными Windows manual ZIP, `.sha256` и инструкцией.
Ручной PASS владельца не получен; тег, GitHub Release и перенос в `main` не
выполнялись. Реальные игровые проекты не изменялись; provider acceptance и
публичный updater не заявляются как проверенные.

**Повтор после отказа `assistant_plan`.** Второй отказ воспроизведён на Godot 4.8:
`set_node_property(rotation)` для локального `Node3D` возвращал
`property_missing`, так как `rotation` не объявлен как сохраняемое поле сцены.
`scene_property_adapter.gd` теперь записывает `rotation`, `rotation_degrees` и
`scale` через сохранённый `transform`, сохраняя остальные компоненты basis и
position; неправильный tagged тип по-прежнему отклоняется до записи. Live-
регрессии используют независимый native Transform3D oracle и проверяют preview,
повторную загрузку PackedScene, неверный тип и rollback. Source native reference:
5/5 passed; старый установленный EXE до новой сборки остаётся RED.

Первый отказ `property_missing` на экспортируемом `course_x` сейчас не
воспроизводится: на отдельной копии MMORPG в `C:/Users/Lich/AppData/Local/Temp/opencode/`
использованы фактические `player_parkour_playground.tscn`, полный набор его
ресурсных зависимостей и `player_parkour_course_block.gd`. После подтверждения
того же создания трёх скриптовых блоков следующий вызов `assistant_plan` с теми
же 20 операциями `plan → edit_scene` сохранил `course_x` и остальные поля во всех
трёх узлах. Этот результат не устанавливает причину прежнего отказа; он остаётся
неподтверждённым на текущем кандидате. Отдельная live-регрессия сохраняет точный
сценарий добавления скриптовых блоков и проверки экспортов между планами.

Локальный профиль `quick --module editing.scene_ops` с двумя адресными live
тестами прошёл; связанные live-наборы composition, instance overrides и
inherited links — 18 passed. После исправления порядка standalone reparent
source-live сценарии для local и instance прошли с проверкой panel preview,
native hierarchy, stale confirmation, rollback conflict, source preservation и
точного rollback. Дополнительный связанный source-набор прошёл 21/21. Ещё один
прогон на точной временной копии полного MMORPG-сценария подтвердил сериализацию
трёх `course_x`. Первоначальный план `artifacts=none` отменён после проверки
installed-границы ниже; необходимы оба новых native binary. Ручной PASS владельца
остаётся ожидающим.

**Порядок standalone `reparent_node`.** Исторический вызов оставлял native exit
`0`, но Godot сообщал об исчезнувшем родителе и терял часть subtree. Общий
pure-format preparer теперь сохраняет неповреждённые существующие node spans,
ставит сериализованных родителей перед дочерними, учитывает ближайшего
сериализованного предка implicit instance children и не меняет финальный EOL.
Один и тот же ordering service подключён к panel/assistant/scene module; при
отсутствии composition injection planner отказывает `unavailable`, не делая
запись. RED/GREEN format, module и live evidence находятся в audit directory.

**Проверка поставляемой границы после source gate.** [Patch 50656066703](https://github.com/zzzlichzzz/Godot_agent/actions/runs/50656066703)
на `8a0e3b90700c2a7491b0bfa4a06d18d5f1cad4f9` прошёл на Windows и Linux:
`editing.scene_ops`, 25 unit и 8 выбранных source/live случаев, все 8 checks
успешны, без пропусков. Отпечаток поведения —
`0e59e3bcacbe69e9075b654bca3fec759444b3840721cee06ce6b6042afa3f9d`.
Однако этот узкий набор не проверял обновлённую схему через EXE. Отдельный
`test_scene_plan_schema_and_preview[installed-exe]` на Godot 4.8 воспроизвёл
прежний дефект: текущий committed EXE вернул два варианта `reparent_node`
вместо одного. Локальный RED и JUnit сохранены в
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-installed-schema-8a0e3b90/`.

Следовательно, `artifacts=none` недостаточно для совокупности schema/rotation
исправлений: изменение `native_schema.py` входит в оба native binary.
Адресные rotation/export live-регрессии теперь выбирают source и installed EXE.
Новый `patch` run `50677241184` на commit `64d93bad` прошёл с `artifacts=both`;
точные Windows/Linux кандидаты установлены в `python/dist/` в рабочем дереве.
Остались commit/push байтов, committed-byte reuse, installed validation и новая
финальная упаковка. Старые ZIP не передаются владельцу.
Обе новые installed-EXE composition-регрессии на прежнем EXE также дали RED
`property_missing`; это не устанавливает отдельную причину для `course_x`,
поскольку смешанный сценарий содержит и `rotation`.
После добавления параметризации source `quick --module editing.scene_ops`
снова прошёл: общие guards, 25 unit и обе адресные source/live регрессии, без
ошибок/skips. RED прежних installed binaries не засчитывается как gate успех.

**Последние принятые native bytes до spatial/reparent серии.** Patch `50657559120` использовал одинаковую
выборку на Windows/Linux:
`tests/py/live/test_mcp_feedback.py`,
`tests/py/live/test_mcp_scene_composition.py`,
`tests/py/channels_t1/test_mcp_edit_guidance.py`.
Поведенческий отпечаток —
`16767ddbd35c5998ceefaaa68cf1f490eaaba8db73cf300fa2af4ac1ae870e9e`.
SHA256 reports: Windows
`1f5f58220dbc33a8014ca81eb5489b45dc4145bcaf96c8109a482a71afc3ffc6`,
Linux `d7c2fa2815bc1e4c3971667fea1f1760348c838cde9d7623df27e80303b32873`.

| Предыдущая поставка до patch `50677241184` | SHA256 | Git mode |
|---|---|---|
| `python/dist/godot_agent_server.exe` | `87e9e713b584ec4410accfffd57e949be00ff83ed386004f74e27ed81d9e17ae` | `100644` |
| `python/dist/godot_agent_server` | `e41916c7a85a63f415e2061b1f552bf4c8c292e938290182b99c59ebc218e91b` | `100755` |

Локальные reports/logs и подтверждённые GitHub artifact digests:
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-native-schema-scene-42c24447/`.
До замены обе прежние поставки сохранены вне репозитория в
`C:/Users/Lich/AppData/Local/Temp/opencode/v0121-preserved-native-20261221/`.
Новые patch bytes стоят в `python/dist/`, но ещё не закоммичены. Для текущей серии
committed-byte reuse, installed validation и финальные архивы пока не подтверждены;
старые ZIP не использовать.

## Исправления MCP в `development` — 19 декабря 2026

1. **`functions`: исторический отказ при >5 элементах в `names`.** На текущем
   `development` этот лимит не воспроизводится: схема не содержит `maxItems`, а
   live MCP вызвал восемь имён после обязательного `path` и вернул все восемь.
   Описание теперь явно говорит, что `path` обязателен. Источник старого
   скриншота остаётся неустановленным; код текущего сервера под него не
   подгонялся.

2. **`assistant_plan.action`: Code Mode скрывал поля за верхним `oneOf`.**
   Публичная схема теперь отдаёт плоский объект с полем `action` и объединёнными
   полями вариантов. Внутренние `operations.items.oneOf` сохранены. Описание
   закрепляет два формата текстовых операций: верхнеуровневый
   `operations=[{"patch_file": {...}}]` и плоские элементы в
   `action.action="transaction"`.

3. **`edit_scene.set_node_property`: ResourcePath для ресурсов сцены.**
   `ResourcePath` проходит каноническую политику `res://`, containment и
   проверку существующего файла; изолированный Godot preview загружает ресурс
   и сверяет его с допустимыми классами свойства, включая несколько классов в
   `hint_string`. Такие зависимости входят в stale guard. Preview, confirm,
   rollback, отсутствующий ресурс, несовместимый `Resource` и изменение
   материала между preview и confirm проверены на временном проекте Godot 4.8.

Профильные проверки этой серии: `assistant.write` quick — ok (49 unit, 4
corpus, live сценарий); `code_intel.functions` quick — ok (34 unit, 17 corpus,
live сценарий); контрактные проверки — 59 passed; MCP/live
`test_mcp_feedback.py` — 16 passed; связанные scene/overlay/security проверки
— 85 passed, 2 skipped по обычным live условиям. Публикация и перенос в `main`
ещё не выполнялись.

## Выпуск `v0.12.0` — 16 декабря 2026

**Повторная проверка правого дока и UID.** Комплект `RC-ad0782ec` воспроизводил
дефект при замене TEST. Исправленный Windows manual ZIP со всеми 125 `.uid`
проверен на временном проекте и передан владельцу; SHA256:
`7b163a3d21f089e95f21aab65fdafdcb41c3da66184a851fdf02d6c3f87386ed`. Архив
обновлятора без `-manual` для ручной установки не подходит.

На временном проекте Godot 4.8 .NET загрузил скрипты TEST `f3cb9879` до включения
плагина. При замене файлов с сохранением времени из ZIP и повторном сканировании
он продолжил исполнять старые `agent_panel.gd` и `agent_chat_view.gd`. В правом
доке 564 px с длинным названием **другого** чата содержимое занимало 1190 px,
появлялся `invalid UID` для `AgentStatusBar.gd` даже с полным ручным ZIP.
Отдельно при отсутствии `plugin.gd.uid` редактор восстанавливал его из кэша.

Вместо общей для всех сборок даты упаковщик использует отпечаток манифеста.
В том же редакторе обе загруженные версии совпали с диском. Регрессия
`test_browser_chat_in_right_editor_dock` оставляет панель в настоящей вкладке:
с прежним ZIP её содержимое выходило за правый край, с исправленным при
686 → 564 → 241 → 564 → 241 px видны все кнопки и подсказка, предупреждений
UID нет. Снимки и журналы: `ga-0120-edge-zd6fh8pe/{redcase,greencase}/`.
Отдельная проверка в `test_addon_release_packaging.py` меняет только `.uid`,
затем сам скрипт и сравнивает время в готовых ZIP на обеих платформах.

**Результат.** Тег [`v0.12.0`](https://github.com/zzzlichzzz/Godot_agent/releases/tag/v0.12.0)
указывает на `1ea502b8afe38e8f00e1ee66d3a49ae5a42990a7`. PR
[#49](https://github.com/zzzlichzzz/Godot_agent/pull/49) перенёс то же дерево
в `main` merge-коммитом `31cce5a386bcbbfc0caa9f224dd7cce2191e5c3a`. Владелец
отдельно переносит проверенные исправления в `development`; новых механик из
этой ветки в выпуск не включали.

**Автоматические gate.** [Full run 49653621446](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49653621446)
прошёл на проверенном merge tree: Windows — 13 245 offline и 205 live, Linux —
13 231 offline и 204 live; без пропусков, JUnit подтвердил 21 случай dock и один
случай архива. [Release run 49653318125, попытка 2](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49653318125/attempts/2)
проверил именно committed binaries на обеих ОС: Windows EXE SHA256
`a0c2b329db405fa282b0a55f076b8e4351962ea67caffe1554e5f73a220a4114`, Linux ELF
SHA256 `c8f8495576b5a1c5d7eb1c66dca9a871d1a830d2dbbc2ab2d72a921273f98dc9`
(`100755`). Первая попытка release была неуспешна: Linux обнаружил зависимость
тестируемого A2 replay от порядка файловой системы. Сохранённые сравнения не
ослаблялись; повторная попытка на том же SHA прошла полный строгий gate.

**Архивы и публичное обновление.** Сборки побайтно воспроизведены и проверены
до публикации; все восемь публичных файлов (четыре ZIP и их `.sha256`) скачаны
повторно и совпали с проверенными байтами. SHA256 ZIP:

| Архив | SHA256 |
|---|---|
| Windows, ручной | `7b163a3d21f089e95f21aab65fdafdcb41c3da66184a851fdf02d6c3f87386ed` |
| Windows, обновление панели | `247655ec1d1ba77d20ab5acb00c82ff44ab9d07894bcbb12069516f1b37ca024` |
| Linux, ручной | `b428cfe2b33b74a8169a7f4eb4b31885ca978c5e6b523ded121bd01e8aa0899a` |
| Linux, обновление панели | `1e5953d607883bb20576a77d537c9745f89e9fa89026f4e5a7fb7ccbe14cd143` |

На двух одноразовых проектах старый updater `0.11.0` по публичному каталогу
выбрал правильные платформенные ZIP; на Windows проверены `check`, `prepare`,
отказ без подтверждения, утверждённое применение и оба варианта отката.
Обновлены 100 файлов; корневой UID и пользовательские байты сохранены,
утверждённый откат точно восстановил снимок. Отдельная чистая ручная установка
Windows загрузила плагин без предупреждений UID.

**Ручное подтверждение владельца.** Владелец сообщил, что прошли правый док и
UID после замены, настоящий чат Qwen, предпросмотр правки сцены, отказ без записи,
подтверждение и откат. Это owner-reported acceptance, а не результат отдельного
запуска этих provider-сценариев агентом; другие примеры ручного чеклиста здесь
не заявляются как проверенные.

Первый дефект правого дока и решение с отпечатком манифеста описаны выше как
история воспроизведения. Полный состав и ограничения версии — в
[описании опубликованного релиза](release-notes-v0.12.0.md), инструкции — в
[руководстве по установке](releases.md).

**Проверка выборки API.** На `6fd75357` [push CI](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49166903774)
упал на `131 == 128` (1 failed, 3643 passed, 9 deselected). Локально тот же
`tests/py/tools/test_selfcheck_unit_selector.py` дал 1 failed, 70 passed.
После явной проверки трёх новых случаев ADR-0145 при тех же четырёх целях
и прежних 128 случаях — 71 passed (Windows, Python 3.11.16). Профиль `quick`
на 4.8 .NET: 131 unit, 26 случаев корпуса, 153 выбранных теста без пропусков,
36 контрактов, слои и безопасность прошли (`ga-0120-wintest-evj16m6h/quick.json`).

**Сборка для владельца.** [Push на `f3cb9879`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49168027954)
прошёл. На рабочем столе — `Godot-Agent-0.12.0-Windows-TEST-f3cb9879.zip`,
SHA256 `3f155b0e194f3ba1f28dd8ba9efcefce3fe293b54620b077b62072e8c19b1545`,
контрольная сумма и инструкция. Повторная упаковка дала те же байты; кроме
отдельно собранного EXE файлы сверены с Git. Чистая установка, панель и 28
сценариев с установленным EXE прошли (4.8, 4.8 .NET, ClassDB также на 4.6.3).
На временном проекте updater из опубликованной `0.11.0` потребовал согласие,
изменил 79 файлов, после проверки запуска и MCP точно восстановил исходные
байты. Закрытие локального предложения и перезапуск оставили проект без
изменений. Для замены TEST другой сборкой той же версии нужна ручная установка
с сохранением имеющегося `plugin.gd.uid`. Свидетельства: `ga-0120-wintest-evj16m6h/`.

**Первый полный прогон.** [Full на `f3cb9879`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49168160453)
не прошёл. На обеих ОС `test_followup_pins.py` не смог восстановить исторический
`test_verify.py` после ADR-0145. Windows за 90 минут не закончил live: на него
осталось около 50 минут. Linux прошёл 201 live-случай, но не offline. Бинарники
этого запуска не приняты.

**Локальная проверка исправлений.** `test_followup_pins.py`: 1 failed, 5 passed
до исправления. Обратный шаг только для трёх изменений `c0105711` проверяет
длины и SHA256 обеих версий. Эталоны D130/D119/D81 и текущие проверки ClassDB
сохранены. У [двух обязательных наборов](adr/0106-staged-verification.md) теперь
разные профили и JUnit, общий и индивидуальные лимиты прежние. До исправления
оба теста пересечения дали `BrokenBarrierError`; после него 206 адресных тестов
прошли, включая действующий `tests/py/integration/test_verify.py`. Выборочный
запуск с настоящим Godot 4.8: `test_bound_rename.py` (5) и
`test_mcp_isolated_names.py` (1) прошли одновременно в отдельных процессах
(`ga-0120-ci-hg6hc3c2/overlap.json`). Длительность на CI приведена ниже.

**После ручной проверки TEST.** В доке шириной 270 px с длинным названием
кнопка отправки заканчивалась на x=916. На 4.8 после исправления при повторном
сжатии 1000 → 270 px и на 250 px видимые элементы помещаются, текст переносится.
До сканирования Godot не знал UID уже поставляемых скриптов карточек. Загрузчик
регистрирует отсутствующие привязки, отказывает при чужой. Для чистой установки
добавлен ручной ZIP со всеми `.uid`; [замена аддона](releases.md) сохраняет
`plugin.gd.uid` проекта. Старый updater требует отдельный штатный формат.

**OpenCode 2.4.3.** На исходниках и TEST `search` с `include_rel_prefixes: ["."]`
давал `invalid_input`. После исправления выдача совпадает с поиском без префикса.
С локальным провайдером в Code Mode два ошибочных обращения к полям дали
`reading 'map'`; правильная обработка вернула восемь `result.names`, `not_found`
для отсутствующего файла и текст соседнего. Исходный JavaScript со снимков
неизвестен. См. [формы ответов](clients.md#чтение-через-opencode-code-mode).

**Проверки на базе `098351d2`.** На 4.6.3 прошли 6 проверок панели и сцен.
Первый `quick` не принят: 800 passed, 1 skipped (символьные ссылки, WinError 1314;
нужен Linux). Адресный `quick` на 4.8 .NET с проверкой чтения через stdio:
100 unit, 68 случаев корпуса, 845 выбранных тестов без пропусков, 36 контрактов,
слои и безопасность прошли (`ga-0120-retest-r22vyes5/quick2.json`).

**Выданный ручной TEST `7b737c60`.** `Godot-Agent-0.12.0-Windows-TEST-7b737c60.zip`
на рабочем столе, SHA256 `ac03d3516a431a6082ba2aa087a7c771cad94b77fdee0e6176576582cbe573a5`.
Два прохода упаковки совпали. Проверены 125 UID, 29 сценариев установленного EXE,
пять установок и замен с повторным сужением дока на 4.8, 4.8 .NET и 4.6.3,
MCP SDK и OpenCode с локальным провайдером. Updater `0.11.0` с отдельным ZIP
после согласия заменил 100 файлов, сохранил UID проекта и выполнил точный
откат. Свидетельства: `ga-0120-retest-r22vyes5/{desktop,external,upgrade-ok}.json`.

**[Full на `7b737c60`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49307197215)**
завершился в пределах лимита (Windows 50:05, Linux 54:53). Обе ОС отклонили
offline: `test_script_fact_scope.py` не учёл новый загрузчик карточек. Теперь
сверяются шесть отдельных фактов дока, прежние 36 и исторический пин сохранены.
Linux прошёл 203 live-случая. На Windows 203 прошли, один отказ на третьем
`/chats/new` после закрытия последнего окна Chrome. Бинарники не приняты.

**Воспроизведение Windows.** После реального закрытия и пустой список окон,
и ответ CDP без страниц воспроизвели 503: тест требовал подтверждение выхода
процесса даже при втором допустимом основании замены (SEC-T1-LOCAL-04).
Журнал CI не различает эти два порядка. Теперь только тест задержанного выхода
моделирует потерю обоих ответов. В обоих прогонах с Chrome 159 новый браузер
создан после доказанного выхода с задержкой 3,5 с (`ga-0120-exit-_0kavzgp/`).
Немедленная замена при подтверждённом отсутствии страниц проверяется отдельно.
`quick` на Windows 4.6.3: 78 unit, 14 случаев корпуса, 478 выбранных тестов
без пропусков, 36 контрактов, слои и безопасность прошли (`ga-0120-native-1myjnng6/quick.json`).

**[Full на `2e2b4df8`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49328400712) прошёл.**
Windows (63:40): 13 245 offline и 204 live; Linux (51:01): 13 231 offline и
203 live. Обязательные наборы прошли без пропусков. На Linux проверены также
21 случай запуска и дока, установка архива с откатом и пакет Mint. Для всех
четырёх артефактов сверены контрольные суммы GitHub. Установленные в `python/dist/`
серверы совпали с полными отчётами для одного и того же исходного коммита:

- Windows EXE: `a0c2b329db405fa282b0a55f076b8e4351962ea67caffe1554e5f73a220a4114`.
- Linux ELF (`100755`): `c8f8495576b5a1c5d7eb1c66dca9a871d1a830d2dbbc2ab2d72a921273f98dc9`.

**Установленный Windows EXE из этого full.** На временных проектах прошёл
31 случай без пропусков: запуск и установка, чтение через MCP, диагностика
GDScript и C#, ClassDB на Godot 4.8 и 4.6.3, сцены и изоляция компилятора.
Имена случаев в JUnit совпали с предварительной выборкой. При одном холодном
старте на 4.8 .NET вызов запуска занял 11,345 мс, самый долгий кадр — 12,846 мс,
сервер был готов через 17,13 с. Свидетельство:
`ga-0120-native-1myjnng6/full-2e2b4df8/installed-live/verified.json`.

**[Release на `ad0782ec`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49346466988) прошёл.**
SHA256 обоих серверов из коммита совпали с указанными выше. На Windows прошли
13 245 offline и 204 live, на Linux — 13 231 offline и 203 live, без пропусков.
Две упаковки каждого ZIP дали одинаковые байты; файлы сверены с Git. В ручных
архивах проверены 125 `.uid`, 11 UID сцен и 8 ссылок на скрипты. От штатного
набора файлов каждой платформы ручной отличается только `plugin.gd.uid`.

| ZIP кандидата | SHA256 |
|---|---|
| Windows, ручной | `b5c5f196cdfc972225b853f2bbe0655e577d83f4745f1ff3e9da9c68dee8eee7` |
| Windows, обновление | `171336eb471cfd07f31108b41173f6315447db14f09a19cebe3887db085d6b04` |
| Linux, ручной | `fb022a385751631c53c9e7c793190a6e2ae2c683574a589ac2fe32169be8bcc0` |
| Linux, обновление | `efffa51b7413a61b0b5bb4fd66d2055bdf127b366e4746bcf66a834f2facc9ae` |

**Проверка выданной сборки.** На Windows прошли чистая установка на Godot 4.8
и три замены TEST: `f3cb9879` на 4.8, `7b737c60` на 4.8 .NET и 4.6.3. Во всех
трёх заменах сохранён прежний корневой UID. На ширинах 747 → 270 → 250 → 420 →
1000 → 270 px нет выхода за границы дока и предупреждений UID. При первом
графическом запуске .NET после headless-импорта редактор дописал настройки
в `project.godot`; это воспроизведено и без плагинов. После графического открытия
TEST повторная проверка RC прошла с побайтным сравнением, включая `project.godot`.
На Linux установка и откат проверены в нативном CI; итоговый сжатый ZIP
отдельно на Linux не запускали.

MCP SDK (22 запроса) и OpenCode 2.4.3 с локальным провайдером подтвердили поиск
с `["."]`, восемь списков функций и успешное чтение соседнего файла при `not_found`.
Обновлятор `0.11.0` выбрал штатные ZIP обеих платформ из локального каталога.
На временном проекте Windows после согласия он изменил 100 файлов, сохранил
UID проекта и выполнил побайтный откат. Отдельно проверен конфликт с последующей
ручной правкой. Свидетельства: `ga-0120-native-1myjnng6/final-ad0782ec/` —
`receipt.json`, `regression/summary.json`, `published-helper-ok.json`, `handoff.json`.

## Исправления агента в `release/0.12.0` — 13 декабря 2026

Порядок исправлений по аудиту, устранять причину, а не маскировать симптомы:

1. **Цикл диагностики MCP — исправлено.** `initialize` описывает двусторонний
   opt-in и прямой `context(sections=["diagnostics"])`, разрешённый исходник,
   `engine_version`, источник, `runtime.status`, `dropped`, `dotnet_build`, повторную
   проверку в редакторе и остановку при блокере или двух неудачах. Исправлена
   ошибочная рекомендация: связи сцены со скриптами/ресурсами показывает `scene`,
   неподключённые `_on_*` — `scene_deps`. Диагностика остаётся недоверенными
   данными; автоматической отправки в `chat` или `assistant_turn` нет.
2. **Свежесть — исправлено (RED → GREEN).** Два F5 с одинаковой ошибкой и две
   Debug-сборки с тем же CS0117 возвращали одинаковую `revision`: в публичную
   проекцию не попадали ни смена запуска, ни смена проверенного отчёта. Теперь
   независимый `runtime.run_id` сохраняется при Stop, новый запуск меняет его.
   `dotnet_build_revision` — HMAC метаданных проверенного CSV, стабилен в одном
   сеансе MCP; после переподключения нужна новая точка отсчёта. Повторное чтение
   того же снимка даёт `unchanged`. Сама смена ревизии не доказывает успех.
3. **Настройка моста — проверено.** `tools/list` даёт действия для `no_module`,
   `no_bridge`, `editor_state_unavailable`, `diagnostics_disabled`, `unsupported_engine`
   и недоступного отчёта .NET. Форма `unavailable` сохранена. Проверены чужой
   проект и второй профиль MCP: runtime текущего проекта виден при согласии,
   чужой CSV — нет. Отказ без Logger проверен на уровне адаптера.
4. **Проверка проекта.** Исправлены сверка API с установленным Godot и выводы
   изолированного компилятора о проектных именах. Для ссылочных экземпляров
   исправлены потеря типа наследуемого корня и отказ на простых сохранённых
   скалярах. Границы правки сложных сцен и отказы описаны ниже.
5. **Путь пользователя — проверен на временных проектах.** Автотест .NET через
   stdio: `read` → preview → подтверждение → устаревший отчёт отвергнут → сборка
   и запуск → CS1030 без CS0117 и исключения → побайтный откат. Отдельно модель
   текущей сессии через Python MCP ClientSession 2.2.0 и обычный Godot 4.8
   разобрала реальный `script_error` на `main.gd:5`: в `score.gd` два обязательных
   параметра, передавался один. После `scene`/`read`, preview и подтверждения
   `score.calculate_score(5, 3)` новый запуск вернул `capturing`, новый `run_id`,
   контрольное предупреждение и ожидаемое значение 15 (локальная проверка).
   Откат восстановил байты до preview. В отдельном постоянном `ClientSession`
   модель проверила вызовы `score` и `submit` по исходникам, последовательно
   подтвердила два точных diff и после каждого получила новый снимок в редакторе
   (три разных `run_id` и `revision`, `dropped=0`). Оставшийся блокер — не выбран
   турнир. Третьей правки не было, два отката вернули исходный SHA256
   (`ga-0120-retry-cq4xyogg/events.jsonl`). Это поведение текущей модели через
   SDK, не серверный лимит и не проверка отдельного автономного приложения.
   Подключение других получателей требует согласия владельца.

**Проверка диагностики, Windows:** `tools/verify.py quick`, Godot 4.8 .NET,
`context.gather`, `context.local_editor`, `project_text.read`, `scene_model.scene_deps`:
35 + 25 + 38 + 176 unit, 78 случаев корпуса, 101 выбранный тест без пропусков,
36 контрактов, слои и безопасность прошли (`ga-0120-mcp-45a58f7407e541619fa75fe12485d042.json`).
На обычном Godot 4.6.3 прошли оба live-режима default-off/opt-in. Это проверка
исходников.

**API, RED → GREEN от `ac13a5d7` ([ADR-0145](adr/0145-installed-classdb.md)).**
`api_check` терял единственную строку в `get_node(".")` и считал завершающую
запятую аргументом. Экспортёр не учитывал `METHOD_FLAG_VARARG`. `api` при 4.8
брал снимок 4.6.3 без `Label.get_rendered_font_size`. Исправлены подсчёт,
экспорт и чтение старых сигнатур. Приоритеты источников и `cache_version`
проверены через stdio и настоящий док, включая отказ движка и старый снимок.
Восстановлена цепочка проверки исторических исходников диагностики и ClassDB
без переписывания пинов. Windows, 4.8 .NET, `quick` для `engine_kb.class_api`,
`verification.api_check`, `verification.check`: 131 + 213 + 191 unit, 26 + 52 + 75
случаев корпуса, 1107 выбранных тестов без пропусков, 36 контрактов, слои и
безопасность прошли (`ga-0120-classdb-7d3e1992cd614f8d85ab32f0fe65f384.json`).
На 4.6.3 прошли живой док и обе сверки stdio с выбранным движком.

**Зависимые GDScript, RED → GREEN от `c0105711`.** Одноразовый проект с
`class_name Score` и autoload `UserGlobal` вычисляет 15. Раньше `verify` с явным
`headless` на отдельной копии объявлял `extends Score`, тип и обращения к этим
именам ошибками проекта. Теперь неоднозначное имя (включая возможную опечатку)
даёт `unresolved_in_isolation`, без загрузки игры. Синтаксис, несовместимый тип
и вызов отсутствующего метода остаются замечаниями. Проверены смешанный запрос,
неизменность проекта и отсутствие запуска autoload. Windows, 4.8 .NET, `quick`
для `verification.check`: 191 unit, 75 случаев корпуса, 134 выбранных теста без
пропусков, 36 контрактов, слои и безопасность прошли
(`ga-0120-isolated-2b171b0cabdf49c3a01d2e0097738d8b.json`). На 4.6.3 прошли оба
живых сценария изолированной компиляции.

**Сцены, RED → GREEN от `8ee2796a` ([ADR-0146](adr/0146-inherited-scene-links.md)).**
У корня без `type` подставлялся `Node`, привязка к `unit: Node3D` давала
`property_type`. Тип теперь определяется по захваченным базам. При добавлении
соседнего HUD сохранённые `speed = 7.5`, `enabled = false` отправляли нетронутый
экземпляр на загрузку с отказом `tool`. Проверены проекция простых `@export`
без исполнения исходника, сохранность разных наборов значений, UID и прямых
детей простой базы, повторная правка, блокировка устаревшего плана и откаты.
Собственный материал базы не мешает локальному `ShaderMaterial` экземпляра.
`assistant.write`, Windows, 4.8 .NET, `quick`: 49 unit, 4 случая корпуса, 326
выбранных тестов без пропусков, слои, безопасность и 36 контрактов прошли
(`ga-0120-scene-f71f297307984c399d840cab6c5c8451.json`). На обычном 4.6.3 прошли
8 живых сценариев наследования, строгих переопределений и материала. На копиях
playground (107 файлов) в 4.8 и 4.6.3 проверены параметры шейдера, terrain,
collision, порты, повторный preview, отказ и побайтный откат через stdio MCP.

**Ограничения.** На копии 164 файлов пяти сложных сцен подтверждён отказ с
источником и строкой, а не возможность правки (15 запросов, три `PYTHONHASHSEED`,
`ga-0120-recheck-pq_0d_b6/result.json`). `surface_live_world`, `surface_stream_candidates`
и `section_comparison` остановлены на `scripted_resource` в `voxel_texture_catalog.tres:1`,
`mipmap_ab_benchmark` — `loaded_shader_include` в `voxel_atlas.gdshader:12`,
`rebuild_comparison` — `unsupported_shader` в `rebuild_target.tscn:19`.
Удалять зависимости или поля ради прохождения preview нельзя.

**Временный редактор, RED → GREEN от `8adc00a3` ([ADR-0147](adr/0147-overlay-editor-tree.md)).**
На пустом проекте `--editor --script` оставлял второе `SceneTree`, `Window`, RID
и 205 объектов даже при коде выхода 0. После отдельного импорта и сверки входов
доверенный `EditorPlugin` теперь работает на штатном дереве; живая проверка
`test_overlay_editor_releases_its_tree_after_preview` больше не видит этих утечек.
Проверены изоляция пользовательских плагинов, восстановление CRLF-секции настроек,
повтор без diff, отказ при подмене входов, запись и побайтный откат. Windows,
4.8 .NET, `quick` для `assistant.write`: 49 unit, 4 случая корпуса, 993 выбранных
теста без пропусков, 36 контрактов, слои и безопасность прошли
(`ga-0120-overlay-tree-d91c96bcbe82482b8e1d467aa7e36c0d.json`). На 4.6.3 прошли
три живые проверки: завершение редактора, настройки со сторонними плагинами и
материал. Проверялись исходники.

**Падение при импорте, RED → GREEN от `e5f5584f` ([ADR-0148](adr/0148-overlay-editor-profile.md)).**
Причина отдельного сбоя `0xc0000005` на Windows — общий профиль редактора.
На тех же 12 файлах без плагина обычный Godot 4.8 и 4.8 .NET завершали `--import`
с собственным кешем. Перенос только `editor_doc_cache-4.8.res` другой сборки
воспроизвёл падение в обоих направлениях (`ga-0120-cache-only-zy5cw59p`).
Через stdio MCP до исправления оба сценария материала меняли родительский кеш
и возвращали `unavailable` на `phase=import` (`ga-0120-mcp-switch-c0no9ghw`).

Теперь у импорта и подготовки отдельные пустые профили вне проекта. Повтор
с чужими кешами прошёл на обеих сборках: preview, подтверждение, повторная
правка и побайтные откаты; оба родительских кеша сохранились без изменений
(`ga-0120-mcp-switch-7jn2c72a`). Self-contained редактор игнорирует перенаправление
профиля, поэтому агент возвращает `self_contained_editor` до запуска. На 4.6.3
прошли три живые проверки профилей, настроек с плагинами и материала.
Windows, Python 3.14.6, 4.8 .NET, `quick` для `assistant.write`: 49 unit, 4 случая
корпуса, 996 выбранных тестов без пропусков, 36 контрактов, слои и безопасность
прошли (`ga-0120-profile-b26960ab5198428394eeed266dffd07b.json`).

**Следующее действие по ограничениям сцен:** на временной копии `surface_live_world`
отделить использование `voxel_texture_catalog.tres` как ссылки от операций,
которым нужна загрузка скриптового ресурса. До доказательства сохранности
ссылок и значений при повторном сохранении оставлять отказ `scripted_resource`.

## История исходного исправления C# на базе `0.11.1`, 13 декабря 2026

На `018238dc` в Godot 4.8 .NET `tests/py/live/dotnet_mcp_diagnostics.py`
получал через MCP только PushWarning/PushError, пропуская исключение и CS0117
при неудачной сборке (`ga-0111-cs-red-9842bc26`). После исправления тот же
сценарий на временном проекте видит исключение с `Probe.cs:7`, CS0117 на
строке 4 и после исправления CS1030 без прежних ошибок. См. [ADR-0144](adr/0144-opt-in-mcp-diagnostics.md).

Windows, `tools/verify.py quick` для `context.gather` и `context.local_editor`
с явным включением .NET-сценария: 35 + 23 unit, 3 случая корпуса, 75 выбранных
проверок без пропусков, 36 контрактов (`ga-0111-cs-quick-30fc1fb5.json`).
С отдельным EXE из чистой среды Python 3.11 — 4 проверки .NET и bundled MCP/update
(`ga-0111-cs-frozen-4cf37a09`); обычный Godot 4.6.3 — оба режима диагностики
(`ga-0111-cs-463-939c5e0f`). Приёмка остаётся на паузе, дальнейшие шаги — ниже.

## История приостановки подготовки версии 0.11.1 — 13 декабря 2026

По последнему указанию владельца приоритет — доработки агента в переименованной
ветке `release/0.12.0`; исходная работа была начата в `release/0.11.1` и
сохранена в `018238dc`. На Windows с Godot 4.8 прошла
локальная репетиция обновления с опубликованной 0.11.0: 49 файлов, подтверждение,
сохранение UID и пользовательского файла, встроенный MCP на паузе и точный откат
(`ga-up0111-2g0ct2x_`). Закрытие предложения и перезапуск оставили файлы без
изменений (`ga-review0111-k0790zfu`). Это не приёмка финальных сборок.

GitHub подтвердил отмену `full` [49114273085](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49114273085).
Принятого отчёта нет. Только после нового указания владельца сверить актуальный SHA
и продолжить с проверки обеих платформ. Установка кандидатов, выпуск и
перенос в `main` отложены.

## Подготовка обновления 0.11.0 → 0.11.1 возобновлена — 13 декабря 2026

По уточнению владельца работаем в `release/0.11.1` над диагностикой Godot
через MCP ([ADR-0144](adr/0144-opt-in-mcp-diagnostics.md)). Предыдущая пауза
ниже — история: GitHub подтвердил `completed/cancelled` для `49101058646`.
На исходном `aa3ee6c7` live-фикстура не могла вызвать отсутствующий у базового
плагина `_run_scene`. На паузе отладчика перед parse error одного Logger
недостаточно: в 4.8 ошибка может поступить в него только после продолжения.
На временном проекте stdio MCP получил `Parser Error:` в `res://broken.gd:2`
ещё на паузе, а также предупреждения редактора и игры и ошибку вызова
отсутствующего метода. Проверены смена сцены, остановка, переполнение,
изоляция проектов/сессий, запрет специальных запусков, неизменность исходных
файлов, отключение и повтор запроса с ревизией.

- Windows, Godot 4.8 mono: `pytest` live диагностики и проекции — 17 passed
  (`ga-0111-48-af859234` до расширения маскирования).
- Первый `quick` отклонил импорт чужого domain в тесте (`ga-0111-mcp-quick-d7423a51.json`).
  Проверку запроса перенесли к `context.gather`; добавили регрессии маскирования
  Basic, токенов, незакрытой кавычки и путей с пробелами.
- Windows, Godot 4.6.3: повторный `python tools/verify.py quick` для
  `context.gather` и `context.local_editor` прошёл: 35 + 22 unit, 3 corpus,
  42 проверки без пропусков. Выбор `--test`: `tests/py/{security/test_mcp_diagnostics,live/test_mcp_diagnostics,live/test_mcp_local_editor,transfer_t1/test_turn,contract/test_context_contract,security/test_addon_release_packaging,final_t1/test_final_package_docs}.py`.
  Отчёт `%TEMP%/opencode/ga-0111-mcp-quick-fa5888c7.json`. Контракты синхронны (36).

Далее: для точного отправленного коммита проверить существующий dispatch и
получить новый `full` Windows/Linux. После проверки кандидатов сверить SHA256
установленных файлов, проверить финальные архивы, обновление с `v0.11.0`,
сохранение `plugin.gd.uid`, запуск встроенного MCP и откат. Допуска к выпуску
по результатам `quick` нет.

## Пауза проверки и выпуска по запросу владельца — 13 декабря 2026

Владелец попросил остановить проверку и перейти к обсуждению новых возможностей.
Подготовка `0.11.1`, установка кандидатов, перенос в `main` и публикация
приостановлены; прежнее разрешение на выпуск не означает продолжать его сейчас.

Для full точного `aa3ee6c7ffca08a92392a3415eeb5965755bbed3`
([run 49101058646](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49101058646))
отправлена отмена. Локальный observe-only процесс больше не найден; исходный
TLS failure и незавершённое наблюдение сохранены. Принятого full receipt нет,
новые native-кандидаты не установлены; committed-byte release и финальная
приёмка архивов/провайдеров не выполнялись. Это **пауза, не успешный gate**.
Квитанция запроса отмены —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-paused-by-owner-20261213T115713181232Z`.

Подготовленные внешние helpers и предыдущие результаты сохранены. Успешный
self-test упаковочного harness относится только к опубликованному `0.11.0`,
не к кандидату `0.11.1`. Исходники поведения и поставляемые binaries не менялись.
Другие worktree, рабочая игра и старые Desktop ZIP не затронуты.

**Следующее действие:** получить от владельца первый сценарий новой возможности
и согласовать его наблюдаемый результат; разработку вести в `development`, не
добавляя функции в `release/0.11.1`. Проверку/выпуск возобновлять только после
нового указания, с проверкой фактического статуса и точных source/native bytes.

## Подготовка 0.11.1: Godot 4.8 и MCP — 12 декабря 2026

По запросу владельца создана отдельная `release/0.11.1` от актуальной
`release/0.11.0`, база — `d44948d97c7e9ffa75ed3b2343ef8e9126181f7c`.
Рабочая папка — `C:/Users/Lich/AppData/Local/Temp/opencode/godot-agent-release-0.11.1`.
Исходные release/development-worktree и `main` не изменялись. По отдельному
запросу владельца рабочая версия в `plugin.cfg` обновлена до `0.11.1`.
База — готовая опубликованная `0.11.0`; её перенос в `main` пока не выполнен.
Первоначальная правка меняла только номер версии и документацию, без runtime
и binaries. Последующее исправление сохранённого Resource ниже меняет общий
Python runtime; Windows EXE пересобран и установлен, Linux остаётся прежним.
Смена номера и scoped-проверки сами по
себе не являются релизным допуском.

Проверка смены версии: `tools/verify.py quick` с
`tests/py/final_t1/test_final_package_docs.py` и
`tests/py/security/test_addon_release_packaging.py` — **ok**, 9 тестов без
ошибок и пропусков; layers/contract/security — ok, limits — ok с одним
прежним предупреждением. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-version-20261212-ic95ruih/quick-version-final.json`.
Это проверка метаданных и документации, не новый native/patch/full/release gate.

### Полная unattended-проверка 8cf03df4 — 13 декабря 2026

По разрешению владельца запущены полный локальный Windows gate с Godot 4.8
и cross-platform CI `full` точного `8cf03df41f2d36ec6efa0f2a4a4b8dde167f7ace`:
[run 49036375323](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49036375323).
Оба результата — **fail**, не релизный допуск. Источники и установленный EXE
не менялись до окончания локального прогона; merge/tag/publication не выполнялись.
Полные логи/отчёты сохранены во внешнем
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-full-8cf03df4-20261213`.

В Windows CI static/module/corpus прошли, offline — **13023 passed, 1 failed**,
native live — **184 passed**. Linux остановился до сборки на той же ошибке
`test_feedback_then_new_proposal_still_needs_consent`: counted zero-match hint
сообщал число, но потерял правило «ровно один раз». Сохранённый исходный тест
воспроизведён RED локально; исправлена подсказка у владельца `proposal.py`,
а не ослаблен тест. Для обоих counted-путей добавлено неизменное правило exact
match; count bounds, no-content-leak, consent и отсутствие fuzzy patch сохранены.
Панельный feedback и counted security после исправления — **37 passed**.
Профиль `quick --module assistant.write` — **ok**: общие стражи, **49 unit**,
**4 corpus**, те же **37 выбранных pytest**, без ошибок/пропусков. Шесть
in-memory мутаций (0/2/max count × standalone/transaction) подтвердили, что
потеря правила роняет новые assertions; bytes исходника не менялись.
CI receipt/digests/logs сохранены в `ci-evidence/receipt.json` и `ci-job-logs/`;
скачанные артефакты не устанавливались и не исполнялись. CI Windows candidate
отличается от поставленных bytes, поэтому его live-успех не приписан Desktop EXE.

Локальный `full` с установленным EXE и 4.8: offline — **13013 passed, 8 failed,
3 skipped**, native live — **164 passed, 20 failed**. Помимо общей подсказки,
отдельно расследуются addon-wide scan, path-string bootstrap assertions,
Windows update rollback и dock/bridge сценарии. Недоступные symlink privileges
(`WinError 1314`) — открытое ограничение среды, не PASS. В corpus file-refactor
сохранён неожиданный `FileNotFoundError` на `new/ONLY.IMPORT.tmp` при точной
сверке inverse. Изолированный normal corpus затем прошёл **52 cases + 30 повторов**
проблемного случая; это не отменяет failed full. Фильтры tmp, ослабление rollback,
замена pins/корпуса и новые platform exclusions не добавлялись.

Точечная диагностика сохранила underlying `FileNotFoundError(errno=2)` при
обходе постороннего GUID-каталога: эти два policy-теста вычисляют проект как
`ROOT.parents[1]`, что для данного plain worktree означает общий Windows Temp,
а не изолированный Godot-проект. Неуспех не скрыт; общий обход не ослаблялся.
Bootstrap с нормализованным Windows engine path и повтор update-image rollback
прошли; исходные path-string/WinError 5 full failures сохранены. Dock fixture
не содержит bundled updater: авто-проверка попадает на отсутствующий EXE.
Кэширование только этой посторонней проверки убирает engine error и проводит
Qwen turn, но Arena startup всё ещё не готов; это не объявлено исправлением 4.8.

Для исправленной подсказки собран новый external Windows candidate на прежнем
Python 3.11.18/CI-пинах. Реальные panel/standalone и direct-child Node-port MCP —
**2 passed**, без ошибок/пропусков. Проверенные bytes установлены в `python/dist/`,
candidate/installed SHA256 совпал:
`90eb0856c99ee9e0bd198a48e03771b48db3f09f1fffbc31ce83e7bd2254abc6`.
Отдельный smoke установленного файла — **1 passed**, без ошибок/пропусков:
panel/standalone launch, shutdown и освобождение lease. Desktop архив
`8cf03df4` остаётся прежним и содержит предыдущую подсказку; его не перезаписывали.

Реальное windowed rendering/gameplay проверено на **4.6.3 и 4.8** в отдельных
копиях игры с изолированным user data: edit-store **31 checks**, playground
**95 checks**, main gameplay **169 terrain rays**, без ошибок. Для каждого
прогона сверены **188 исходных inputs**, изменений нет. По четыре viewport capture
и engine reports находятся в `game48-complete-copy/` и `game463-complete-copy/`.
Это functional render/terrain-edit/persistence/readiness evidence, не FPS benchmark
и не все субъективные/manual/provider-site проверки. Первый `game48/` import
не принят: collector не захватил относительный preload. Ошибка внешнего harness
исправлена, прежний failed evidence сохранён; игра не исправлялась ради теста.

Этот failed-прогон не заменяется последующими успехами. Исправленная подсказка
отправлена в `78e9a3b2`; результат повторного full и классификация локальных
сбоев — ниже. Существующие Desktop ZIP не перезаписывались.

### Повторный cross-platform full 78e9a3b2 и изоляция тестов — 13 декабря 2026

По прежнему разрешению владельца выполнен `full` точного
`78e9a3b230eaccef4f97ba650a9324375b36dba2`:
[run 49046546786](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49046546786)
— **success**. Windows, Linux и `Strict verification` завершились успешно.
Обе платформы использовали Godot 4.6.3, свежесобранные и установленные в CI
native-кандидаты; scope `full/all` без выбранного поднабора. Static guards,
discovery, все реализованные module/corpus проверки — **ok**; прежнее одно
предупреждение limits сохранено.

| Платформа | Полный offline | Полный native live |
|---|---:|---:|
| Windows | 13030, без ошибок/пропусков | 184, без ошибок/пропусков |
| Linux | 13016, без ошибок/пропусков | 183, без ошибок/пропусков |

Дополнительно приняты Linux dock/browser JUnit (**21 case**), установка полного
архива и точный rollback (**1 case**), pinned Mint Docker package gate. Это не
означает, что 13 явно planned scaffold-модулей реализованы или проверены как
реализованные возможности. Фиксированные platform exclusions не расширялись.

Внешняя квитанция —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-full-78e9a3b2-20261213/ci-evidence/receipt.json`.
Проверены точные workflow/ref/SHA, четыре artifact digests и безопасная распаковка,
совпадение source/behavior fingerprint, native SHA256, обязательные Linux JUnit
и job steps. Source SHA256:
`624624133d3b9bea32258bb2792813613b58e69550284486df9af862d3047c07`;
behavior SHA256:
`cb8f86c34ff4871f11855752040e17f1c847e6189546b25f16e1c64c9f2eab88`.
Все четыре ожидаемых артефакта сохранены: Windows/Linux verification evidence
и оба native server candidates. Windows candidate SHA256:
`4d5531fd728d392e3ade3dd0efd6653ce2873d0ed7c4a35e8a64434246e7243d`;
Linux ELF SHA256:
`8710c6bfc1b9acf5ebfdc096b2051908af97053787018a1d958b27929e6b59f6`, mode `100755`.
Скачанные native candidates не устанавливались и не исполнялись на этом ПК.

**Граница приёмки:** cross-platform automated full принят именно для указанных
source/CI-кандидатов. Committed/установленный Windows EXE имеет другой SHA256
`90eb0856c99ee9e0bd198a48e03771b48db3f09f1fffbc31ce83e7bd2254abc6`;
его scoped installed smoke выше не превращается в full-проверку этих bytes.
Committed Linux остаётся прежним. Новый Desktop test ZIP
`C:/Users/Lich/Desktop/godot-agent-v0.11.1-windows-x86_64-test-78e9a3b2.zip`
содержит этот committed Windows EXE, ZIP SHA256
`2a1a8a086a8d1b17b38f2874b13bb3323b62491f0d9eb591c28813583231e3b7`.
Manifest/current/committed bytes сверены; старые архивы сохранены. Merge, tag,
публикация и release/patch допуск поставленных committed bytes не выполнялись.
Реальные provider-site и применимые субъективные проверки остаются отдельными.

Локальные 4.8 отказы разобраны без изменения production/editor/bootstrap:

- Split-policy тесты ошибочно брали общий Windows Temp как проект. Неизменные
  assertions проходят в отдельном `project/addons/godot_agent`; production policy
  и ошибки IO не ослаблены. Тесты теперь копируют frozen donor под `tmp_path`
  и связывают только test deployment через `bootstrap.AGENT_DIR`.
- Arena trace показал `busy=true`, `pending=api_export` при idle link: ранний
  запрос нового чата не дошёл до HTTP. Все **18** прежних dock failures проходят
  после ожидания idle panel HTTP и кэширования только постороннего optional
  updater в source-only fixture без EXE. ClassDB refresh не отключён; принудительные
  updater missing-helper/cancel/apply/disposal assertions сохранены.
- Два modular bridge теста больше не принимают первоначальную пустую сцену:
  readiness требует ровно одну активную сцену с ожидаемым `SCENE_RES`.
  Новые проверки ловят blank/wrong/inactive/multiple state и сохраняют timeout.
- Четыре launcher теста проходят при сравнении с нормализованным Windows path;
  в ожиданиях используется `str(Path(editor))`, identity validation не изменена.
  **10** неизменных busy-image apply/rollback повторов прошли; исходный WinError 5
  остаётся сохранённым непринятым full-сбоем, причина транзиента не установлена.
- Необъяснённый `ONLY.IMPORT.tmp` и локальный symlink `WinError 1314` также
  сохранены; успешный CI не превращает прежний локальный full в PASS.

Изменения сначала проверены в отдельной копии из **6771** tracked nonbinary
inputs. Изменены только десять test setup/readiness файлов и добавлен
`tests/py/tools/test_native_fixture_readiness.py`; live/split behavioral assert
AST, goldens, policy, rollback и platform exclusions сохранены. Offline —
**127 passed**, native selection — по **32 passed на 4.8 и 4.6.3**, без
ошибок/пропусков; named startup-cache/ClassDB/forced-updater/bridge cases сверены.
Три in-memory мутации преждевременной bridge readiness обнаружены, source hashes
не менялись. Static guards копии — **ok**. Evidence —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-native-fixtures-20261213/`:
`fixture-evidence.json`, `native-fixture-review-receipt.json`,
`native-fixture463-review-receipt.json`. Первый concurrent запуск test-copy не
принят: exclusive materialization checkout fixture завершилась `FileExistsError`
до сбора live tests. Live повторён отдельно после подготовки; hash/link/conflict
стражи не ослаблялись. После завершения exact-SHA CI collection рассмотренные
test-only изменения перенесены в согласованный release-worktree.

Перенесённый test-набор проверен в согласованном worktree на Godot 4.8:
`tools/verify.py quick` — **ok**, общие стражи и **159 pytest**, без ошибок и
пропусков. Один Linux-only case исключён штатным Windows scope, новых исключений
нет. Отчёт — `worktree-quick.json`, квитанция — `worktree-quick-receipt.json`
в указанном внешнем evidence-каталоге. Сверены hashes всех десяти перенесённых
файлов и нового readiness-теста, прежние live/split assertions и неизменённый
EXE. Behavior SHA256 этого выбора:
`f10996e59aeeb2818be4037d553233e7d1cbddbff61c6e6e0ce946eedc99aae2`.
Это scoped evidence нового test fingerprint, не ещё один full. Пересборка
бинарных файлов для test-only правки не выполнялась и не требуется.

Проверенная test-only серия отправлена в
`dd1735eca277a36b8ddd8f9c026f2ab1115a4215`; её отдельный full и оставшийся
локальный отказ описаны ниже. Full выше относится к `78e9a3b2`, а не
автоматически к новому test fingerprint.

### Full test-only dd1735ec и оставшийся локальный отказ — 13 декабря 2026

Точный `dd1735eca277a36b8ddd8f9c026f2ab1115a4215`, `release/0.11.1`,
[run 49055061246, attempt 2](https://github.com/zzzlichzzz/Godot_agent/actions/runs/49055061246/attempts/2)
— **success**. Приняты Windows, Linux и агрегат `Strict verification`.
Обе native-платформы проверены на Godot 4.6.3 со свежими CI-кандидатами;
`full/all`, без выбранного поднабора, все module/corpus и общие стражи — **ok**.

| Платформа | Полный offline | Полный native live |
|---|---:|---:|
| Windows | 13038, без ошибок/пропусков | 184, без ошибок/пропусков |
| Linux | 13024, без ошибок/пропусков | 183, без ошибок/пропусков |

Linux dock/browser (**21 case**), установка/rollback полного архива (**1 case**)
и pinned Mint Docker package gate также приняты. Существующие platform exclusions
не расширялись, обязательные skip/xfail не засчитывались.

Evidence root —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-full-fixtures-dd1735ec-20261213`.
Строгая квитанция — `windows-rerun-attempt2/ci-evidence/receipt.json`:
`cross_platform_full_accepted=true`, оба `native_complete=true`. Проверены точные
workflow/ref/SHA, четыре artifact digests, безопасная распаковка, source/behavior
fingerprint, native SHA256 и mandatory Linux JUnit/steps. Source SHA256:
`482d4fb9f6c50ed526019e82ce8cd85446aef826b42354c53fc102894c335bd4`;
behavior SHA256:
`f10996e59aeeb2818be4037d553233e7d1cbddbff61c6e6e0ce946eedc99aae2`.
Windows CI candidate SHA256:
`0735cee4f27d068280a88c116a6555e3c7ff194cd4afb9e669b0ba8bbbb43cec`;
Linux ELF SHA256:
`e6ad6c6e9a3cc4cf55fe8f0096cf0fe512acd95db1ac04ee215dbbdfb4159e68`, mode `100755`.
Скачанные candidates не устанавливались и не исполнялись на этом ПК.

Первая попытка сохранена непринятой: Windows прошёл offline, но был прерван
в native live внешним 90-минутным job budget. GitHub annotation прямо сообщает
`The job has exceeded the maximum execution time of 1h30m0s`;
`cancelled-attempt-logs/` сохраняет log/check/annotations. Повторён только
Windows job с зависимым агрегатом, без изменения workflow/test limits и source.
Успешный Linux не пересчитывался: GitHub перенёс его в attempt 2 с новым job ID.
`windows-rerun-attempt2/linux-carried-forward-provenance.json` сверяет исходные
время исполнения, шаги, runner fields и неизменные Linux artifact IDs/digests.
Первый watcher ошибочно требовал прежний job ID и остановился до collection;
этот сбой внешнего harness сохранён. Exact metadata восстановлены read-only,
затем выполнена прежняя строгая artifact/report проверка; результаты CI не
переписывались и дополнительные jobs ради восстановления metadata не запускались.

**Проверка поставленных Windows bytes — отдельно.** Локальный `full/all` на
Godot 4.8 с committed/установленным EXE
`90eb0856c99ee9e0bd198a48e03771b48db3f09f1fffbc31ce83e7bd2254abc6`
завершён **fail**, `native_complete=false`: static/module/corpus — **ok**,
offline — **13035 passed, 3 skipped**, native live — **183 passed, 1 failed**.
Три symlink cases не выполнены из-за `WinError 1314`, права ОС не менялись.
Полный source/native identity до и после совпал. Отчёт и лог сохранены в
`local-win48-delivered/`; CI-кандидат с иным SHA256 этот failed result не заменяет.

Единственный live-отказ —
`test_owned_tab_recovery.py::test_new_chat_after_closing_monitored_tab_then_last_window`:
третий `/chats/new` после закрытия последнего своего окна Chrome получил **503**
«Потеряно соединение с браузером агента». Это synthetic Arena document,
не проверка настоящего провайдера. Первые **5** неизменных изолированных повторов
прошли, но observer был привязан к модулю до test-generation isolation и не
получил вызовов (`liveness=[]`); они не объясняют исходный отказ.

Observer перенесён после isolation только во внешнем harness. Во всех **10**
наблюдаемых повторах отказ воспроизведён: WebDriver/CDP уже недоступны, собственный
Chrome ещё жив при истечении двухсекундного grace в `chat_navigation.prepare_window`,
затем штатно завершается с кодом 0 в пределах следующих пяти секунд. Observer
не меняет решение; дополнительное ожидание происходит только после отказа.
Source/test SHA256 не менялись. Evidence —
`owned-tab-recovery-instrumented/evidence.json`, отдельные JUnit и retained copies;
первый набор повторов — `owned-tab-recovery-diagnostic/evidence.json`.
Задержка завершения подтверждена, но её внешний источник не установлен;
производственное исправление и новый GREEN не заявляются. Браузерные flags,
ownership/личные профили, policy, assertions и timeout-стражи не ослаблялись.

**Следующее действие:** добавить регрессию для уже недоступных WebDriver/CDP
и собственного процесса, который завершается после grace; исправлять recovery
у владельца, не перезапуская браузер без доказательства завершения/отсутствия
страниц и не трогая чужие процессы. Затем проверить тот же live-сценарий,
ownership guards и затронутые native bytes. До этого локальный delivered-byte
full остаётся непринятым. Для `main`/выпуска дополнительно нужны актуальные
committed native bytes (Linux всё ещё прежний) и применимая ручная приёмка;
публикация не разрешена. Desktop ZIP `78e9a3b2` не заменён, рабочая игра и
development не изменялись. Эта запись меняет только документацию и не требует
пересборки или нового полного прогона неизменного поведения. Проверка записи —
`tools/verify.py quick --test tests/py/final_t1/test_final_package_docs.py`:
общие стражи **ok**, **7 passed**, без ошибок/пропусков; отчёт —
`documentation-quick.json` в evidence root выше. Это не новый full/release gate.

### Подготовка выпуска: завершение собственного Chrome — 13 декабря 2026

Владелец отдельно поручил подготовить релиз и перенос в `main`. Ранее принятый
CI не подменяет failed проверку других поставляемых bytes; публикация ожидает
закрытия блокеров и проверки точных Windows/Linux артефактов.

Регрессия добавлена до исправления: новый real-Chrome test с задержкой только
положительного process-exit proof воспроизвёл тот же третий `/chats/new` **503**.
Исходный `test_owned_tab_recovery.py` не менялся. Новый детерминированный набор
проверяет задержку процесса, исчерпание времени, живые страницы, отказ CDP и
отсутствие полномочия на replacement по мёртвому transport.

Исправление в `chat_navigation` / `InteractiveGateway` использует оставшийся
monotonic deadline уже запрошенной навигации вместо отдельного двухсекундного
grace. После положительного доказательства выхода/отсутствия страниц cleanup
и replacement не получают новый полный timeout. Принудительное завершение,
новые flags/профили, foreign adoption, ownership и provider parsers не менялись.
Новые unit/ownership/seam/autodetect — **51 passed**; исходный и delayed-proof
live — **2 passed**, без ошибок/пропусков. Это ещё не новый full/release gate.
Evidence — `C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-browser-recovery-20261213`.

Финальный `quick` для `assistant.chat` и `assistant.write` — **ok**: общие стражи,
**78 owner-unit**, **14 corpus**, **101 выбранный pytest**, без ошибок/пропусков.
Отчёт — `quick.json` в том же evidence root. Три in-memory мутации обнаружены:
возврат прежнего двухсекундного grace, replacement без положительного proof и
новый полный timeout после recovery. Source SHA256 не менялись; квитанция —
`mutation/evidence.json`. Native/editor/bootstrap, browser flags и provider
parsers не менялись; текущие committed binaries ещё не содержат это исправление.
Подготовлены release notes `0.11.1`; проверка связанных инструкций/упаковки —
общие стражи **ok**, **9 passed**, без ошибок/пропусков (`docs-quick.json`).

**Следующее действие:** точные свежие Windows/Linux candidate builds и оба full
gate, затем committed-byte release проверка и финальные platform
ZIP/install/update/rollback. Владелец разрешил подготовку выпуска и перенос в
`main`; до принятия обязательных gate эти действия не выполняются. Старые failed
попытки выше сохранены, development переносит сам владелец.

### TerrainEdits: Node-порт, NodePath и диагностика цели (scoped evidence)

Установленный EXE `b1b97118` на Godot **4.6.3 и 4.8** воспроизвёл отказ
`invalid_target` для Node-порта `GeneratedWorld.edit_store_node`, когда входной
tagged NodePath равен `TerrainEdits`. Полный `GeneratedWorld/TerrainEdits`
проходит, сохраняется owner-relative как `NodePath("TerrainEdits")` и откатывается
побайтово. Нативная привязка соответствует ADR-0138; дефекты — общий текст про
пропавшее поле, неполная подсказка пути и отказ корректного `@export_node_path`.
Evidence — `C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-node-port-repro-1_y_kpt5/evidence.json`.

[ADR-0143](adr/0143-nodepath-exports-and-port-guidance.md) сохраняет контракт:
Node-порт получает цель от корня, обычный NodePath — буквальное значение, tagged
`Node` не вводится. Closed local NodePath exports и native фильтры
`@export_node_path` получают фиксированный инертный интерфейс; прежние строгие
отказы, script guards, consent/WAL и rollback сохранены. Scene `invalid_target`
теперь указывает на цель ссылки и правильный путь; resource-смысл не меняется.
Схема, MCP initialize и панельная подсказка различают оба значения NodePath.

RED→GREEN: **124 security/guidance cases**, включая прежние isolation/Resource
сценарии, и по **3 source MCP cases** на **4.6.3 и 4.8** — ok. Дополнительный
приёмочный сценарий создаёт прямого ребёнка и назначает точное поле
`edit_store_node` (Node, plain/annotated NodePath) в одном плане, затем повторяет
HUD-правку и два rollback; все три варианта включены в финальный scoped quick.
Отдельный RED для orphaned `@export_node_path` закрыт: каждая такая аннотация
обязана соответствовать однозначно разобранному экспортному полю, иначе отказ.

**Финальный scoped quick:** `assistant.write`, новые и прежние isolation/security,
guidance, overlay/reference, неизменённый bootstrap proof и семь явных source
MCP cases — **ok**: static guards, selfcheck, **49 unit**, **4 corpus**, **179
выбранных pytest**, без ошибок/пропусков. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-nodepaths-quick-20261212.json`.
Четыре in-memory мутации обнаружены: исходный код в scratch, недоверенный фильтр,
traversal default и прежняя вводящая в заблуждение диагностика. Исходные bytes
сверены и не менялись; evidence — `ga-0111-nodepaths-mutation-evidence.json`.

Replay **112 текущих файлов игры** на **4.6.3 и 4.8** — **ok**. Поскольку игра
уже убрала исторический export, ровно `@export var edit_store_node: Node`
восстановлен только во временных копиях. Проверены ошибочная/правильная цель,
owner-relative save, sky/default, preview/отказ, target-only confirm, посторонний
HUD edit и два побайтовых rollback. Оригинальные inputs сверены и не изменились.
Evidence —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-node-port-game-replay-hkcf0h89/evidence.json`.

`Get-Command godot4,godot` проверял только PATH. В конфигурации игры задан
существующий `GODOT_AGENT_GODOT_BIN` (Godot 4.6); это не подтверждение отсутствия
Godot. Статический `verify(kinds=["gd"])`, bridge `no_module` и успешная
сериализация не доказывают render/F6. Текущая игра уже заменяет исторический
export ручным child lookup; оригинал не менялся в этой работе.

Свежий Windows-кандидат собран на Python 3.11.18 с CI-пинами/PyInstaller 6.21.0
во внешнем `ga-0111-nodepaths-win-build-20261212`. Шесть явных installed-exe
MCP cases и реальный запуск панели/standalone HTTP на 4.8 — **7 passed**, без
ошибок/пропусков, включая shutdown/lease cleanup. JUnit —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-nodepaths-candidate-smoke-20261212.xml`.
Проверенные bytes установлены в `python/dist/godot_agent_server.exe`, SHA256
совпал с candidate:
`a73fbd388c467aedb3b10f6f516c235db67937d85d2b0ff94706998c66d65255`.
Replay установленным EXE на **4.6.3 и 4.8** — **ok**, включая полную сверку
**112 исходных файлов** после прогона. Проверены точное поле `edit_store_node`,
ошибочная/правильная цель, owner-relative save, sky/default, preview/отказ,
target-only confirm, повторная HUD-правка и два побайтовых rollback. Evidence —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-node-port-game-replay-bu__3ixq/evidence.json`.

Предыдущий installed replay `ga-0111-node-port-game-replay-w80mg7zx` **не принят**:
оба сценария на копиях прошли, но финальная сверка обнаружила изменение пяти
исходных игровых скриптов за время прогона. Эти изменения не восстанавливались;
новый прогон захватил актуальные inputs и подтвердил их неизменность. Исходная
игра этим harness не записывается; failed evidence сохранён отдельно в
`failed-original-consistency.json` внутри каталога непринятого прогона.

**Следующее действие:** установить свежий Windows test ZIP в копию проекта,
перезапустить Godot/MCP и вручную проверить F6/render/edit-store. Архив содержит
только аддон и не возвращает удалённый игрой исторический export. Linux и
patch/full/release этими scoped-проверками не подтверждены.

### TerrainEdits: Resource default и диагностика exact patch (предыдущая серия)

**Воспроизведение:** текущий `playground_generated_world.gd` содержит корректный
`@export var foundation_material: ShaderMaterial = preload("res://…tres")`.
Прежний инертный интерфейс не поддерживал Resource defaults и блокировал даже
постороннюю HUD-правку; общий отказ ошибочно ссылался на accessor/`@tool`.
Добавление TerrainEdits и его порта воспроизведено RED через stdio MCP.
Отдельные RED-тесты показали потерю числа совпадений `patch_file` и отсутствие
контекста объявления в isolation-ошибке. Архитектура игры не изменялась ради
ограничения инструмента.

[ADR-0142](adr/0142-inert-resource-export-defaults.md): загружаемый интерфейс
допускает plain typed native non-Script Resource без initializer, с `null` или
каноническим `.tres` preload. В scratch создаётся пустой native Resource по
прежнему пути/UID; оригинальный материал, shader/includes остаются reference-only
под policy/guards. Уже загруженные strict inputs не подменяются. Live-тест
сохраняет различие между отсутствующим default override, явным `null` и
локальным материалом, проверяет canary, отказ, stale `.tres`/include,
target-only confirm, повторный HUD и точный rollback — **ok на 4.6.3 и 4.8**.
Source isolation-набор с прежними строгими случаями — **99 passed** до двух
дополнительных boundary-тестов; финальный scoped quick включает и их.

Новый replay **112 файлов текущей игры** на обеих версиях добавляет
`GeneratedWorld/TerrainEdits`, прикрепляет настоящий C18 edit-store и связывает
порт; сохраняет sky material/link и отсутствие material override, затем меняет
существующий HUD и выполняет два точных rollback. Оригинал сверён и не изменён.
Evidence — `C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-terrain-edits-replay-o_h4n9pf/evidence.json`.

Exact patch всё ещё требует ровно одного совпадения после нормализации CRLF.
Исторические класс/текст ошибки сохранены; безопасные `hint/details` различают
0/несколько совпадений без выдачи search. NativePlanner, transaction judge и
подсказка модели используют эти данные. Source-proof и public-J1 extension
принимают только точно рассмотренное изменение, не меняя старые pins/JSON,
native judge, bootstrap или editor. **41 compatibility/security tests passed**;
обычный assistant.judge corpus — **74/74** при явном Godot 4.8. Первый запуск
этого corpus без Godot был отказом среды, не успешной проверкой.

**Финальный scoped quick:** `assistant.write` и `assistant.judge`, новые и прежние
isolation/security cases, overlay/reference, точные source/public-envelope proofs
и явный source MCP case — **ok**: static guards, оба selfcheck, **57 unit**, **78
corpus**, **172 выбранных pytest**, без ошибок/пропусков. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-resource-defaults-quick-20261212.json`.
Четыре in-memory мутации обнаружены: исходный скрипт в scratch, подмена preload
на null, допуск непроверенного default Resource и потеря count metadata. Исходные
байты не менялись; evidence — `ga-0111-resource-defaults-mutation-evidence.json`
в том же внешнем каталоге.

Свежий Windows-кандидат собран на Python 3.11.18 с CI-пинами/PyInstaller 6.21.0
во внешнем `ga-0111-resource-defaults-win-build-20261212`. Candidate MCP + реальный
запуск панели/standalone HTTP на 4.8 — **2 passed**, без ошибок/пропусков,
включая shutdown/lease cleanup. JUnit —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-resource-defaults-candidate-smoke-20261212.xml`.
Проверенные bytes установлены в `python/dist/godot_agent_server.exe`, SHA256
совпал с candidate:
`f9fa14f61874220a3161f97c8caeadd3e692ee4cec0731f27d0f57722d85acf2`.
Уже **установленный** EXE повторил replay 112 файлов на **4.6.3 и 4.8**:
TerrainEdits/порт, absent default, sky material/link, preview/отказ,
target-only confirm, посторонняя HUD-правка и два побайтовых rollback — **ok**.
Оригинальные 112 файлов игры сверены и не изменились. Evidence —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-terrain-edits-replay-snoswiuf/evidence.json`.

Windows test-кандидат `b1b97118` доставлен на Desktop; архив предшествующей серии
`9fe9f73a` содержит только ADR-0141. **Следующее действие этой серии:** ручное
продолжение в копии проекта с новым аддоном/MCP, включая F6 playground и edit-store.
F6/игровая логика, Linux и patch/full/release этими проверками не подтверждаются.

### Сохранённый материал WorldEnvironmentRig (предыдущая серия)

**Воспроизведение:** MCP `assistant_plan` → `edit_scene` для
`flat_destruction_playground.tscn` отказывал на существующем
`sky_material = SubResource("ShaderMaterial_g22g8")`: загружаемый путь требовал
интерфейс исходного `@tool` с accessor. Новый live-тест воспроизвёл этот RED
до исправления; пустая заглушка без экспортного поля теряла материал при save.

[ADR-0141](adr/0141-saved-instance-resource-overrides.md) разрешает только
нетронутую ссылку с проверенным локальным native Resource и простым export-полем.
Godot получает инертный слот с прежним путём скрипта, не его код. После save
проверяются link path/UID/node unique_id и все исходные свойства материала.
Строгая изоляция загружаемого/изменяемого экземпляра, scalar overrides,
согласие, guards, WAL и откат не ослаблены.

На Godot **4.6.3 и 4.8** source stdio-регрессия проходит материал/canary,
preview/отказ без эффектов, stale dependency, подтверждение, повторную правку
и точный откат. Security-набор вместе с прежними strict-isolation тестами —
**70 passed**, без ошибок/пропусков. Отдельный replay **107 файлов** реальной
игры на обеих версиях добавляет GeneratedTerrain, collision-enabled
TerrainFoundation и скриптовый GeneratedWorld с портами; сохраняет ссылку
WorldEnvironmentRig и все исходные shader parameters, меняет только сцену
и откатывает её побайтово. Оригинальные файлы игры сверены и не изменились.
Evidence — `C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-playground-replay-9sxa1dpp/evidence.json`.
Godot 4.6.3 перенумеровывает локальный material ID, 4.8 сохраняет его;
это не потеря содержимого. Игровая логика/F5/F6 этим replay не проверяется.

**Scoped quick:** `assistant.write`, новые/прежние isolation-тесты,
overlay/reference и явный source MCP case — **ok**: static guards, selfcheck,
49 unit, 4 corpus, 94 выбранных pytest, без ошибок/пропусков. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-saved-resource-quick-20261212.json`.
Две in-memory мутации (отключение post-save retention и перенос исходного кода
вместо инертных слотов) обнаружены тестами, исходные байты не менялись;
`ga-0111-resource-mutation-evidence.json` — в том же внешнем каталоге.

Свежий Windows-кандидат собран из текущих production-исходников на Python 3.11.18
с CI-пинами и PyInstaller 6.21.0; проверенные байты установлены в
`python/dist/godot_agent_server.exe`, SHA256:
`670618adcf4289b408dbe0bb41999164fa9eff29a943a0137ea9b4c2bbbb0150`.
Candidate MCP + настоящий запуск панели/standalone HTTP на 4.8 — **2 passed**,
без ошибок/пропусков, включая shutdown/lease cleanup. JUnit —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-candidate-smoke-20261212.xml`.
Уже **установленный** EXE повторил replay 107 файлов игры на **4.6.3 и 4.8**:
материал/ссылка, terrain/collision/ports, preview, target-only confirm,
повторная правка/отказ и точный rollback — **ok**. Оригинал игры не изменился.
Evidence — `C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-playground-replay-0kvnoocj/evidence.json`.

Исходники и установленный Windows EXE готовы для Desktop **test ZIP**.
**Следующее действие:** ручное продолжение в Godot, включая F6 playground,
игровую логику и оставшиеся ошибки; структурный replay их не доказывает.
Linux ещё не пересобран/не проверен; patch/full/release не запускались.
Отдельно остаются строгие отказы для
inherited-root сцен `surface_live_world.tscn`, `surface_stream_candidates.tscn`,
`mipmap_ab_benchmark.tscn` и scalar `animate = false` в `rebuild_comparison.tscn`
и `section_comparison.tscn`; это наблюдения, не исправления этой серии.

**Воспроизведение:** явный MCP `context` с `sections: ["project", "editor", "runtime"]`
вернул файловый проект, `engine: null` и `no_module` для editor/runtime.
Подключение указывало на старый временный проект
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-mcp-unattended-r2-20261204/project`,
а не на нужный открытый игровой проект. `source: fs` и `engine: null` не
означают отсутствия установленного Godot. Для существующего локального моста
нужны совпадающий корень проекта и одинаковый `GODOT_AGENT_MCP_EDITOR_STATE`
в окружении MCP и Godot; пользовательская конфигурация пока не менялась.

**Проверка текущей границы на 4.8:** установленный
`Godot_v4.8-stable_win64_console.exe --version` возвращает
`4.8.stable.official.6b1d9928d`. С этим движком живой stdio/headless-editor тест
`tests/py/live/test_mcp_local_editor.py` — **1 passed**, без пропусков.
На временном проекте проверены настоящая точка входа, открытая сцена, выделение,
`running: false`, ревизии, точная metadata-ссылка, отказ для другого проекта
и очистка обмена. JUnit —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0111-godot48-mcp-96081595ffb84e5d9fb486ff781ca5d6/junit.xml`.
Это не проверка GUI F5/F6, установленного EXE, Linux или полной совместимости 4.8.

Проверка документации:
`python -B tools/verify.py quick --test tests/py/final_t1/test_final_package_docs.py`
— **ok**, 7 тестов без ошибок и пропусков; layers/contract/security — ok,
limits — ok с одним предупреждением. Отчёт — `quick-docs.json` рядом с JUnit.
`git diff --check` — без ошибок. Это scoped quick, не patch/full/release gate.

**Блокер получения ошибок:** [ADR-0134](adr/0134-opt-in-mcp-editor-context.md)
разрешает только пути сцен/выделения, флаг запуска и отдельный boolean metadata.
Тексты ошибок редактора и F5/F6 не передаются даже при работающем мосте.
Такое расширение требует отдельного согласования состава, получателя и отключения;
оно пока не реализовано. Следующее действие — уточнить целевой игровой проект
и согласовать границу диагностики ошибок, затем настроить и проверить именно его
подключение, не останавливая чужие процессы.

## Подготовка 0.11.0 — 11 декабря 2026 (унаследованная история)

Владелец разрешил подготовку и выпуск `0.11.0`, переименование
`release/0.10.4` в `release/0.11.0` и подготовку к переносу в `main`.
Сам перенос в `main` и учёт исправлений в `development` остаются у владельца.
Зафиксированный функциональный кандидат — `d7536fa865df7e45fa4fe0da78feccef448ade65`
поверх опубликованного `v0.10.3`. [Описание 0.11.0](release-notes-v0.11.0.md)
содержит только полученные улучшения, без журнала подготовки.

Кандидат прошёл целевой `quick`: **103 pytest**, **49 owner-unit** и **4 corpus**,
без пропусков. Свежий Windows test ZIP `d7536fa8` проверен на реальном Godot
4.6.3: создание, повторная правка и локальные переопределения связанных сцен,
типизированные Node-ссылки, конфликты зависимостей и побайтовый откат на копиях
37 файлов игры. Браузерный/API-путь панели проверен с подставленными ответами
модели, без сайтов и настоящих ключей. Это не полный native/release допуск.

**Устранённый блокер:** push-run
[`48820677262`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48820677262)
дал **10 failed / 3567 passed**: старые source-proof/capture слои не
учитывали согласованные MCP-изменения `bootstrap.py`, `scene_actions.py`,
`agent_entry.gd` и `scene_property_adapter.gd`. Те же 10 отказов воспроизведены
локально. Добавлены отдельный точный обратимый внешний слой, независимые факты
трёх текущих GDScript-исходников и fail-closed мутационные проверки; прежние
эталоны, пины и ограничения сохранены. Единственное намеренное A2-расхождение —
список допустимых операций в диагностике неизвестной операции — проверяется
точно и обратимо, без изменения других полей или эффектов. Исторические
proof-слои по-прежнему принимают только свои точные промежуточные bytes.

Расширенный source-proof `quick` — **821 passed**, без ошибок и пропусков;
layers/limits/contract/security — `ok` (прежнее предупреждение размера editing).
Отчёт: `C:/Users/Lich/AppData/Local/Temp/opencode/ga-0110-source-proof-quick-20261211-v2.json`.
Сбор полного offline-набора после восстановления checkout fixtures проходит;
evidence — `ga-0110-offline-collection-20261211-v2.txt` в том же внешнем каталоге.
Production runtime этой серией не менялся; версия поставки — `0.11.0`.

**История первого неуспешного полного gate:**
[`48828761759`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48828761759)
для точного source `17b84597dbcc7117ee5f04497923356b2259eaa4` завершился отказом.
Windows: **9 failed / 12844 passed / 1 deselected** offline и **13 failed /
155 passed** native; Linux: **5 failed / 16 passed** в раннем launch/dock/browser
наборе, до полного Linux gate дело не дошло. Эти binaries не приняты для выпуска.
Диагностика сохранена во внешнем `ga-0110-full-failure-48828761759-1e38a4c898a94db9a4e2f881fae16df8`.

Общая причина resource/panel/MCP отказов воспроизведена локально: scene-only
анализ ссылок получал списковый `target` ресурсной операции. Исправление у владельца
`overlay_links.reference_sources` ограничивает этот анализ действиями сцен;
проверки зависимостей, изоляции и устаревших планов сохранены. Исторический
`_capture`-тест переведён на действующий интерфейс с проверкой точного графа;
input-hint mutation проверяет свой промежуточный endpoint, не более поздний MCP
слой. Пины, эталоны и отдельные MCP-мутации не менялись.

Дополнительный отказ selfcheck `context.local_editor` воспроизведён отдельно:
CLI-only модуль ошибочно собирался с профилем `test`. Проверка использует
объявленное окружение и настоящий lazy opt-in порт с временным внешним mailbox,
не меняя пользовательское окружение или правила активации.

Для Linux установлен порядок cleanup: endpoint удаляется до закрытия gateway
и освобождения runtime lease. Детерминированная регрессия подтверждает, что
исчезновение endpoint само по себе не даёт права обновлять установку. Native-тест
теперь ограниченно ждёт PID фактического сервера, отсутствие endpoint и реальную
доступность exclusive lease, сохраняя проверку отказа во время работы сервера.
Production shutdown/locking не менялись; ожидание затем прошло на настоящем
Linux в full `48852842919`. Это не восстанавливает исходный CI-таймлайн и не
объявляет его причину доказанной.

Целевой stabilization `quick` — **196 pytest / 51 owner-unit / 4 corpus**, без
ошибок и пропусков, общие guards `ok` (прежнее предупреждение размера editing).
Отчёт — `ga-0110-stabilization-quick-20261211.json` во внешнем каталоге opencode.
Дополнительный tooling `quick` — **715 passed**, без ошибок и пропусков;
проверены все `tests/py/tools` и интеграционные потребители resource selfcheck,
guards `ok`. Отчёт — `ga-0110-stabilization-tooling-quick-20261211.json`.
Свежий Windows EXE собран отдельно от поставляемых `python/dist/`; профильные
native-проверки исходного и собранного путей прошли на временных проектах:
**14 passed**, без ошибок и пропусков. Проверены материалы, три варианта имени
addon, source/installed MCP, structural scope, шесть replayed-site матриц и
panel/standalone запуск с наблюдением фактического PID и освобождения lease.
Это не проверка настоящих провайдеров и не Linux-допуск. JUnit —
`ga-0110-stabilization-native-20261211.xml`. SHA256 свежего test EXE —
`221bfd940bff759fa4eaea53d71246891497c35eb77b76a4361e0311d39324e3`.

Стабилизация зафиксирована и отправлена как `de5477d31dfe1f7b91c674984f843e4c24528d9f`.
Свежий test ZIP `godot-agent-v0.11.0-windows-x86_64-test-de5477d3.zip` сохранён
на Desktop без замены старых архивов; SHA256 —
`f2dba5b7ff8db9d688936102b2d465dad400a9f77101bff0686abe36bbed9ba6`.
Для этого точного source был запущен full
[`48847739595`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48847739595).
Он отменён следующим dispatch: оба native job имеют `conclusion=cancelled`,
Strict отказал из-за отменённых зависимостей. Это не новый подтверждённый отказ
тестов и не допуск последующего исправления transport ниже.

Установленный test ZIP проходит импорт и настоящий plugin readiness на путях с
пробелами/кириллицей, re-edit с четырьмя точными откатами и восемь packaged
scene-port/position/override регрессий. Старый dynamic authoring smoke **не прошёл**:
текущая сохранённая сцена игры содержит override, требующий загрузки `@tool`
скрипта с accessor. ADR-0113 требует отказа до Godot; на идентичных 37 файлах
старый `d7536fa8` и новый EXE возвращают тот же отказ без эффектов. Отдельный
положительный сценарий на неизменённых копиях assets проходит создание и
повторную правку поддерживаемой композиции, typed bindings/local overrides,
отказ без согласия и два точных обратных отката. Это не успешное редактирование
неподдерживаемой сохранённой сцены. Evidence — `runtime-smoke/followup-receipt.json`
в `ga-0110-stabilization-package-de5477d3-10d075fb71c84fc6a0e534fb6862a8b6`.

### Исправление public updater transport

Исторический timeout воспроизведён настоящим product adapter: metadata проходит,
DNS/TCP/TLS и передача archive request завершаются, но headers от `github.com`
не приходят за 20 секунд. Независимые однофакторные curl-контроли получают `302`
без `Connection: close`, а с ним — timeout; изменение Accept/Accept-Encoding
само по себе симптом не устраняет. Эксперимент с опущенным forced-close проходит
штатную redirect-policy и проверяет все **32 661 883 bytes** опубликованного
`0.10.3`, SHA256 `614eba9794af52aba114714538b8735c5e70fb7dc47889662a08d478062fccfb`.

Исправление остаётся в `substrate/deployment/releases.py`: стандартные urllib
TLS, redirect validation и одноразовый cleanup сохранены; убран только
принудительный header. Пулы, новые origin, увеличенные timeout или ослабление
size/length/SHA256/atomic publication не добавлены. Новая wire-регрессия дала
RED на прежнем запросе и GREEN после исправления; восстановление forced-close
в памяти процесса снова обнаруживается. Проверены запрещённые redirects,
закрытие соединений/потоков, сохранение прежнего архива при hash/idle отказах
и SSLContext без удалённого в Python 3.12 private hostname-switch. Exact-byte
security approval добавлен только для reviewed adapter SHA256
`61972f01d5eb5148112383715032b6c214b0a808be8098c0f436f836d7b1583f`;
исторические approvals и запрет drift/sibling сохранены.

Product adapter без experimental override уже загрузил и проверил настоящий
публичный `0.10.3`, не оставив partial files; evidence —
`ga-0110-fixed-updater-product-ttt4fk4d/receipt.json`. Целевой `quick` после
последней runtime-правки — **26 pytest / 2 owner-unit / 6 corpus**, без ошибок
и пропусков, guards `ok`; отчёт — `ga-0110-updater-transport-final-quick-20261211.json`.
После финального review дополнительно проходят **36 pytest / 2 owner-unit / 6 corpus**,
включая security-audit и документационные guards; отчёт —
`ga-0110-updater-transport-final-reviewed-quick-20261211.json`.
Свежая Windows-сборка последнего runtime —
`ga-0110-transport-final-build-a156933978c349cf910755b19f995608/dist/godot_agent_server.exe`,
SHA256 `628ff7563b090295fccff1df57bf583587c984b32959b5eef76068fce881fd56`.
Настоящий frozen helper без monkeypatch прошёл public check/download/prepare,
отказ apply без согласия, approved apply **921 files** и точный rollback на
disposable-установке с пробелами/кириллицей; пользовательские bytes/root UID
сохранены. Evidence — `ga-0110-frozen-updater-e0a821ff39f64a4cb218b54fa97128da/receipt.json`.
Здесь использована явно синтетическая prior-version `0.10.2`: это доказательство
публичного frozen transport и installation guards, не upgrade настоящего `0.10.3`
в ещё не опубликованный `0.11.0`. Отдельные **4 packaged live tests** проходят
helper/MCP/lease и настоящий panel/standalone запуск с освобождением установки;
JUnit — `ga-0110-transport-final-native-20261211.xml`. Ошибок и пропусков нет.

Transport-fix отправлен как `d1909c090ad62cc58d76257e66363978a86d96c6`.
Новый Desktop test ZIP `godot-agent-v0.11.0-windows-x86_64-test-d1909c09.zip`
сохранён рядом с прежними; SHA256 —
`3776f2ea2e2a372586101dce6bc52ffa616d914ae0054822ed8e10905f17af07`.
Установленный test ZIP проходит настоящий plugin startup в переименованной
папке на путях с пробелами/кириллицей, copied-game re-edit, поддерживаемые
создание/повторную правку и все восемь packaged регрессий с точными откатами.
Неподдерживаемая сохранённая сцена остаётся отдельным отказом без эффектов,
старый dynamic smoke не переименован в успешный. Evidence —
`ga-0110-transport-package-d1909c09-e3e0ce4e25324e03adb912ffb1c486a5/runtime-smoke/receipt.json`.

### Успешный full и установка проверенных binaries

Exact-source full
[`48852842919`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48852842919)
для `d1909c090ad62cc58d76257e66363978a86d96c6` прошёл: Windows, Linux и общий
Strict verification — `success`. Windows — **12 890 offline / 168 native live**,
Linux — **12 876 offline / 167 native live**, без ошибок и пропусков. Linux
также прошёл **21 dock-case**, установку/откат полного архива и native Mint-helper.

Внешний collector сверил dispatch/ref/SHA, все job, digest четырёх GitHub artifacts,
оба `full/all/ok` отчёта с `native_complete=true`, каждый check `ok`, prepared
local source/behavior fingerprints, PE/ELF, Linux tar checksum/member/mode и
точные JUnit identities. Receipt —
`C:/Users/Lich/AppData/Local/Temp/opencode/ga-0110-full-48852842919-sj2906h3/receipt.json`.
Source SHA256 — `8837fc004366df13a871ccbbb1bd8961be1d35706a7621b1d79a3a7cb2462457`,
behavior SHA256 — `317c4418ac49c8bf0ad6d57a7204d264fc42e030ec8122ca8549db0fc535fa99`.

Именно скачанные проверенные bytes установлены в `python/dist/`, без пересборки:

- Windows: **30 854 519 bytes**, SHA256
  `fa5855a3d72e98a873ce473ba2e0ac8c13192d91d978064a389e79645b7a5330`.
- Linux: **41 201 664 bytes**, SHA256
  `336192f789754562fe39eaa4385525cf1298b93afb6189f4ae4e70f094ffd304`;
  Git mode остаётся `100755`.

Прежние поставляемые binaries сохранены только как внешний backup; их SHA256
и точные новые identities записаны в `installation-receipt.json` рядом с full
receipt. Локальный тяжёлый full не запускался. После установки scoped `quick`
прошёл **43 pytest / 2 owner-unit / 6 corpus**, без ошибок/пропусков, guards `ok`;
отчёт — `ga-0110-ci-installed-quick-20261211.json`. Установленный CI EXE прошёл
**4 packaged live tests**, без ошибок/пропусков: panel/standalone запуск,
реальное завершение PID и освобождение lease, MCP, helper/apply/rollback и
исключение updater во время MCP. JUnit — `ga-0110-ci-installed-20261211.xml`.

Именно этот EXE без experimental override прошёл настоящий public
check/download/prepare `0.10.3`, отказ apply без согласия, approved apply
**921 files** и точный rollback, сохранив пользовательские bytes/root UID.
Receipt — `ga-0110-ci-frozen-updater-76ebf71aa9434ca3bc5787d8c6a2effc/receipt.json`.
Как и прежний transport-стенд, это synthetic prior-version `0.10.2`, не
подмена финальной проверки настоящего upgrade `0.10.3 → 0.11.0`.
После обновления инструкций поставки docs/packaging/workflow `quick` прошёл
**30 pytest**, без ошибок/пропусков, guards `ok`; отчёт —
`ga-0110-shipping-docs-quick-20261211.json`. Behavior fingerprint после только
binary/prose-правок совпадает с успешным full; исходники runtime не менялись.

**Следующее действие:** зафиксировать проверенные binaries и документацию в
`release/0.11.0`, затем запустить `release` для committed bytes и финальную
архивную приёмку. После их успеха — публикация и post-upload asset/updater
checks. `full` не подменяет эти шаги; тег,
GitHub Release и перенос в `main` пока не выполнены. Перенос в `main` и учёт
исправлений в `development` по-прежнему выполняет владелец.

## Выпуск 0.10.3 — 11 декабря 2026

Владелец проверил тестовый ZIP на своём проекте, сообщил, что поломок не заметил,
и явно разрешил публикацию `v0.10.3` и перенос в `main` без повторных тестов.
Повторные pytest/native gate не запускаются. Используются full evidence run
`48689291265` и точные проверенные Windows/Linux binaries из записи ниже.
Релизная правка меняет только `plugin.cfg` на `0.10.3` и документацию, без
пересборки или изменения поведения. Финальные ZIP проверяются по составу,
manifest и SHA256; опубликованные старые версии сохраняются. Известный сетевой
timeout остаётся ограничением, а не объявляется исправленным публикацией.

Перенос выполняется обычным merge без force-push в отдельной временной worktree.
Два конфликтующих tooling-теста в старом `main` сохраняют уже проверенные
release-версии; итоговое дерево сверяется с релизной веткой до переноса.

## Подготовка 0.10.3: прогресс и занятая установка обновления — 10 декабря 2026

**Итог полной приёмки — 11 декабря 2026:** GitHub Actions run
[`48689291265`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48689291265)
для source commit `2e7d7a650251a1b1ec07acebf1de1b44e1d68337` завершился успешно:
Windows, Linux и общий Strict verification — `success`. Windows прошёл **12 763
offline / 142 native live**, Linux — **12 749 offline / 141 native live** тестов,
без ошибок и пропусков. Linux также прошёл prerequisites, сборку, 21 dock-case,
архивную установку/откат и Mint package-helper.
Оба отчёта фиксируют source SHA256
`5e1f9746cd3801941f01106e5e5ba6a26149be295fbcfb069c64ebcfd8735d4c` и behavior
fingerprint `d156ec97604b2438a839dc1d11ebe0c54b831610c7aa7b370f3e306ea8574d92`.
После run изменена только эта запись `docs/PROGRESS.md`; исполняемые и тестовые
исходники не менялись.

Все четыре CI artifacts скачаны и проверены внешним collector; отчёты обеих ОС
имеют `full/all/ok`, `native_complete=true`, совпадающие source/behavior
fingerprints, а каждая проверка имеет статус `ok`. Проверены digest ZIP artifacts,
SHA256 серверов против native reports, ELF/PE сигнатуры, Linux tar checksum,
единственный архивный member с mode `755` и JUnit identities dock/archive.
Receipt: `C:/Users/Lich/AppData/Local/Temp/opencode/updater-native-48689291265-vt5na49y/receipt.json`.

По явному запросу владельца полный набор после этого не повторялся. Релизный
commit `1591f0bb` меняет только версию `plugin.cfg` с `0.10.2` на `0.10.3` и
релизную документацию; server binaries и поведенческий код совпадают с прошедшим
full. Следовательно, CI full привязан к указанному выше предрелизному source
commit, а не заявляется как запуск на метаданных `0.10.3`.

Именно эти байты установлены в `python/dist/`:

- Windows `godot_agent_server.exe`: **30 773 746 bytes**, SHA256
  `f0fea732c43b727250e42b36032afc2c3c9078105b425ac8f6b43da26fd01b0c`.
- Linux `godot_agent_server`: **41 119 344 bytes**, SHA256
  `a22cbd8a3e7b17717fd58f6920d0b44f3c7954c26ec08f45c899bb1b10091e72`;
  Git executable mode сохранён как `100755`.

Финальная упаковка версии `0.10.3` собирается отдельно после установки номера
версии. Архивы содержат 921 manifest-listed file каждый; весь состав, размер,
SHA256 каждого файла, платформенный сервер и checksum ZIP проверяются напрямую.

Установленный Windows EXE дополнительно прошёл **4 packaged live tests** на
временных проектах с Godot 4.6.3: внешний helper/apply/rollback, bundled MCP,
ожидание закрытия MCP до первой записи и запуск сервера через Godot/standalone.
JUnit: `C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-installed-20261211.xml`.
Локальный тяжёлый full не запускался; Linux runtime проверен нативно в CI.

Это завершает автоматическую full-приёмку и проверку установленных поставляемых
артефактов для указанного commit. Это не публикация релиза, перенос в `main` или
`development` и не доказательство успешной загрузки GitHub asset из этой машины:
реальный helper probe здесь ранее завершался intermittent timeout до получения
байтов, поэтому пользовательский сетевой симптом остаётся отдельно неразрешённым.
Прошлые RED full runs и локальные неуспешные диагностики ниже являются историей,
не текущим результатом.

### История диагностики и исправления стендов до успешного full

Владелец разрешил продолжить 11 декабря после остановки локального прогона,
чтобы освободить ПК. Прерванный `full --phase offline` не засчитан; тяжёлый
локальный full повторно не запускался. Ранее fixture-focused `quick` прошёл
**1453 pytest**, guards зелёные, без ошибок/skip; одна Linux-only identity
исключена штатным Windows scope. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-fixtures-quick-20261210.json`.
Три ранее падавших live-стенда также прошли на настоящем Godot.

Старый push-CI выявил пять workflow-тестов с ожиданиями до ADR-0116; тесты
обновлены без изменения workflow, условий gate или security guard. Их `quick`
прошёл **139 pytest**, без ошибок/skip: `release-0.10.3-updater-workflow-fixtures-quick-20261211.json`.

Два ранних full runs повторили два отказа MCP в runtime-lease тесте на обеих ОС.
Создание временных project/state каталогов не помогло. Короткая последовательность
выявила настоящий источник: cold-import test очищал `sys.modules`, но оставлял
новый `runtime.bootstrap` в родительском package. Исправлена изоляция обеих
import-cache bindings без ослабления lazy-import или lease assertions; короткий
набор дал **24 passed**, последующий профильный quick — **41 passed**, без
ошибок/skip. Production runtime, workflow, security pins и lease assertions
не менялись. Final full выше прошёл после этой коррекции.

Сценарий владельца: панель сообщает о загрузке без видимого трафика, а работающий
сервер может мешать замене файлов. На disposable-проекте настоящий Godot **4.6.3**
воспроизвёл преждевременный `Downloading (0%)` до запуска helper и сохранение
этой надписи при ожидании редактора. Windows handle без delete-sharing подтвердил
вход в частичную установку до отказа на EXE; прежний rollback восстановил точные
байты. Причина отсутствия трафика в исходном пользовательском случае не установлена.

[ADR-0118](adr/0118-update-progress-and-runtime-exclusion.md) сохраняет внешний
доверенный helper, проверку SHA256, preview/approval, WAL/конфликт/откат. Теперь
подготовка helper, metadata, соединение, полученные байты, проверка и ожидания —
разные состояния; неизвестный размер не даёт фиктивный процент. Потоковая загрузка
публикует архив только после проверки, ограничивает idle/общий timeout и удаляет
неполный temporary file. Сервер остаётся доступен во время подготовки. Только
после согласия идёт асинхронный authenticated shutdown с проверкой ответа.
HTTP/MCP/CLI держат shared kernel lease установки; apply/rollback требуют exclusive
lease, а занятые EXE старых runtime проверяются до WAL и первой замены. Помощник
ограниченно ждёт закрытия редактора/runtime и не убивает чужие процессы.

Повторный профильный `quick` — **ok**: общие guards, **2 owner-unit / 6 corpus /
51 выбранный pytest**, без ошибок и пропусков. Есть реальные Godot progress/shutdown,
проверки streaming failure/cleanup, source HTTP/MCP/CLI lifetime, crash release,
WAL/rollback и Windows busy-EXE. Отдельное отключение preflight/exclusive lease
в памяти процесса даёт ожидаемый RED соответствующих регрессий. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-quick-20261210-v2.json`,
база `37cd694b4e47bc2cdd2399752998f0a4cd62142a` с этой серией,
behavior SHA256 `9f27d8788f1e019313053f88d66de71a1c420ec3222db70260f55f5c00b30345`.
Это **не full**: `patch_complete=false`, `native_complete=false`.

Первый свежий Windows-кандидат на отдельном полном Python **3.11.18** /
PyInstaller **6.21.0** прошёл **4 packaged случая** (внешний helper, живой MCP,
ожидание до записи, точный rollback и установленный HTTP с двумя запусками).
Проверена совместимость старой `msvcrt`-блокировки и новой `LockFileEx` в обе
стороны. Дополнительный настоящий запущенный Windows EXE показал, что DELETE
access сам по себе не исключает mapped image: новая регрессия дала RED на
`a1a7007c`. Preflight теперь запрашивает WRITE+DELETE без записи байтов; та же
регрессия и storage-набор дают **20 passed**. Свежая v3-сборка с уточнением
прошла те же **4 packaged случая**. Первый `full` run `48611086749` отменён
как superseded, не засчитан.

В последующем локальном quick один rollback после успешного apply отказал с
`WinError 5` при замене восстановительного EXE (51 passed / 1 failed, отчёт
`release-0.10.3-updater-quick-20261210-v3.json`). Причина не установлена:
наблюдающий rename/Restart Manager probe на **10 диагностических повторах**
storage/lease-набора отказ не воспроизвёл. Ни тест, ни atomic/WAL не ослаблены,
автоматический retry записи не добавлен; этот неуспешный прогон не засчитывается.

Повторный `quick` с неизменёнными проверками и внешним наблюдателем rename —
**ok: 2 owner-unit / 6 corpus / 52 pytest**, без ошибок/пропусков. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-quick-20261210-v4-observed.json`,
база `a1a7007ce22dce43ca41183b88982c3b31617905` с mapped-image уточнением,
behavior SHA256 `14f866c31e1dda97d8d1bc0a32cb342663c4737cd87cb54b058ccfedfa1c788b`.
Этот диагностический успех не объясняет прежний `WinError 5` и не заменяет
чистые native full gate. SHA256 локального v3-кандидата —
`d63b1d8e93a879b5933a4b151af262e049ed7ca2b3f46b9b8d1e054b658a77c9`.

Реальный public-release prepare внешним packaged helper остановился на metadata:
`checking_release → failed`, `TimeoutError: The read operation timed out`, до
скачивания архива. Параллельный bundled MCP успешно выполнил **24 read**. Проверка
после отказа подтвердила точные исходные байты disposable-проекта, отсутствие
архива и WAL. Это подтверждает один сетевой отказ в текущей среде, но не причину
исходного пользовательского случая; успешная реальная загрузка пока не доказана.
Evidence: `C:/Users/Lich/AppData/Local/Temp/opencode/updater-live-download-gxsmzxue/`.
Свежий v4 helper повторил отказ уже после metadata на `connecting`, также без
полученных байтов: **25 read** MCP, проект неизменён, WAL отсутствует.
Evidence: `C:/Users/Lich/AppData/Local/Temp/opencode/updater-live-download-q4xyjzmn/`.
Отдельные source metadata и HEAD архива затем ответили успешно; это не является
успешным updater download/prepare и не объясняет непостоянный timeout.

Дополнительно IO отказ необязательного `progress.json` дал RED четырём новым
регрессиям: мог прервать apply, скрыть настоящий отказ или объявить ошибкой уже
успешный эффект. Теперь только IO этого presentation-record подавляется с
сохранением throttling; plan/WAL/result и валидация прогресса не ослаблены.
Новые случаи и storage/lease-набор дают **27 passed**. Нужен native full
на этой последней ревизии. Полный run `48613050205` относится к
предшествующему `4b62d9d3`, а не этому уточнению.

Чистый профильный quick последнего уточнения — **ok: 2 owner-unit / 6 corpus /
57 pytest**, без ошибок/пропусков; отчёт
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-quick-20261210-v5.json`,
база `4b62d9d301fe726da333db4608aed3ae05943b3e` с progress-IO исправлением,
behavior SHA256 `b64b56f4289f23472265015d4caa54252b54f94a9a1fdb90c78afa98fb2b42a3`.
Свежий v4 Windows-кандидат прошёл **4 packaged случая**, без skip/failure;
SHA256 `7f2121a5cde09f4e2b522cf86c34c31bf0b23936158275fabe2eaba6effd4dfd`.
Это по-прежнему не полный допуск: `patch_complete=false`, `native_complete=false`.

Linux artifact prerequisites для `4b62d9d3` выявили дефект нового preflight:
`test_preview_approval_replay_rollback_and_preservation` и
`test_foreign_change_not_overwritten_by_rollback` отказали на `PermissionError`
постороннего `/proc/951/exe`. Полный run `48613050205` не принят: Linux prerequisites
**fail**, Windows позднее отменён superseding dispatch. Run `48615244263` на
`c0056356` ещё содержит тот же `/proc`-алгоритм и не покрывает это исправление.
Не подавляем ошибки доступа и не исключаем тесты: Linux проверка заменена на
write-open самого executable без создания/truncate/write. Ядро отказывает с
`ETXTBSY` для исполняемого inode; прочие IO ошибки остаются обычным отказом.
ADR-0118 дополнен до production-правки. Четыре переносимых регрессии — RED→GREEN;
они вместе с lease/storage/command-набором дают **31 passed**. Реальная проверка
запущенного Linux executable остаётся в native `test_update_runtime_lease.py`;
локально WSL/Linux недоступен. Quick v6 для Linux-правки — **2 owner-unit / 6 corpus /
61 pytest**, без ошибок/пропусков; report
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-quick-20261210-v6.json`.
Затем registry `check_native_junit.py` расширен ровно новым bundled-MCP lease
сценарием: workflow уже собирает его из выбранного файла, и gate обязан требовать
именно этот identity. Прежние 20 обязательных dock identities сохранены, новый
тест запрещает отсутствие/дублирование lease-сценария (RED до registry-правки).
Tooling quick — **98 pytest**, guards PASS, без ошибок/пропусков; report
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-native-registry-quick-20261210.json`.
Для Linux runtime-регрессии копируется только доверенный системный `/bin/cat`
(удержание owned stdin → нормальное EOF), без зависимости от переноса Python home
или `libpython`; Windows-проверки mapped image и handle неизменны.
Итоговый объединённый quick v7 — **2 owner-unit / 6 corpus / 159 pytest**, без
ошибок/пропусков, все guards PASS; report
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-updater-quick-20261210-v7.json`,
behavior SHA256 `15421e9f3fcaab3c903c5a986f6f2e097daf880b3163964946ff548daf72b22e`.
Это не full/native допуск. Серия отправлена как `ddbbcd56`; полный run
[`48617256010`](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48617256010)
на этой точной ревизии завершился **fail на обеих платформах**, не принят.
Linux prerequisites, сборка, **21 dock case**, archive install/rollback и Mint
package-helper прошли. Общий offline pytest не собрался из-за отсутствующего
внешнего proof-слоя для изменённых updater/locale/part4/worker. В native live
отказали startup instrumentation (вставка стала попадать в другую вложенность)
и оба secondary-surfaces mock (`shutdown_server -> void` вместо `bool`).
Эти три live-отказа и collection failure воспроизведены локально до исправления.

Добавлен отдельный точный обратимый updater-слой и независимые текущие script
facts, снятые прежним закреплённым native extractor. Все старые manifests/pins
сохранены; endpoint/hunk/preimage mutations и восстановление без Git ancestry
обязательны. Live-стенды используют проверяемые whole-line anchors замеров и
актуальную transport mock signature; бюджеты времени, UI/approval assertions,
доверенный helper и production GDScript не меняются. Исторические/current
facts и capture-proof проверки — **450 passed**, без ошибок/пропусков.

На этой стадии оставались незавершёнными native gates и установка артефактов;
они теперь закрыты успешным run `48689291265` и установленными SHA256, указанными
в итоговой записи выше. Локальный Windows по-прежнему не имеет symlink privileges;
это не подменялось skip — полный набор прошёл на поддерживаемых native runners.
`main`, `development`, `0.10.2`, теги и публикация релиза не затронуты.

## Подготовка 0.10.3: точные пути MCP read — 9 декабря 2026

Сообщённый сценарий: модель повторяла `read` для отсутствующих или угаданных
путей с большими `max_chars`; на скриншоте путь в `not_found` отличался от
аргумента вызова. Ожидается чтение точного пути из запроса, `tree` или `search`,
переход к поиску после отсутствующего файла и соответствие JSON-RPC `id` каждому
ответу.

В `release/0.10.3` усилены initialize-инструкция и публичное описание `read`:
не угадывать пути, после `not_found` использовать `tree`/`search`, большие файлы
читать диапазонами или страницами. Владелец `project_text.read` теперь возвращает
безопасные `details`: точный `path`, `retryable: false`,
`discover_with: ["tree", "search"]`; это относится и к исчезновению файла перед
чтением. Совместимый предел `max_chars=200000` и значение по умолчанию `50000`
сохранены. Инструкция и подсказка не гарантируют, что модель прекратит повторы.

Повторный профильный `quick` после расширения последовательности
`hero.gd → missing.gd → level.tscn` прошёл на настоящем Godot **4.6.3**:
общие guards, **38 unit / 35 corpus / 26 выбранных pytest**, без ошибок и
пропусков; `patch_complete=false`, `native_complete=false`.
Отчёт — `C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-mcp-read-quick-20261209-v2.json`,
исходная база `61942d21192b2bfe7c3ab1cfa980c75e0018a498` с этой серией правок,
behavior SHA256 `aaf73aafc584946501a606e496802c0eed7da4bcc22d07797f79f738de398b83`.
Generated contract также совпадает с исходной схемой.

**Открыто:** transport mismatch не воспроизведён. Настоящий source stdio и
Godot-файловый адаптер сопоставляют ответы с запрошенными путями; из этого
нельзя заключить, что причина находится в клиенте. Прежний установленный EXE
прошёл отдельный bundled MCP smoke, но новых правок не содержит. По указанию
владельца новая сборка не выполняется; development и 0.10.2 не изменяются.

Следующее действие — получить полные аргументы, JSON-RPC IDs и ответы соседних
вызовов из проблемного клиента без секретов, а также способ запуска MCP
(EXE или Python), затем повторить именно эту последовательность. До этого
исходное расхождение путей и поведение настоящей модели остаются непроверенными.

## Подготовка 0.10.3: MCP без повторного вопроса о каждом diff — 9 декабря 2026

Работа идёт только в `release/0.10.3`, в отдельной ручной папке
`D:/vajno/Godot/godot-agent-release-0.10.3-test/addons/godot_agent`.
База — точный `release/0.10.2` / `v0.10.2`, commit `85acbe885694e6139de9eed6aee89ef1612e5690`.
Development и рабочая копия 0.10.2 не изменялись.

По запросу владельца [ADR-0117](adr/0117-mcp-delegated-text-edit-consent.md)
уточняет существующее согласие: порученная текстовая задача в текущем MCP-чате
не требует нового вопроса человеку для каждого diff. Модель проверяет preview
и подтверждает каждый точный план сама. Исправлены initialize-инструкция и оба
публичных описания инструментов; схемы, исполнитель, политика путей,
WAL/конфликт/откат и панельное согласие не менялись. Чтение и предложения не
разрешают запись; неясный объём и разрушающие действия требуют вопроса.
Project/tool/model data и session metadata не дают новых прав и не обходят
клиентские `ask`/`deny`.

Независимый RED инструкции — **8 failed / 1 passed**; настоящее source stdio
и прежний установленный EXE также отдельно отвергли новую initialize-регрессию.
После исправления первые адресные проверки — **11 passed**. Свежий Windows
кандидат на Python **3.11.16**, PyInstaller **6.21.0** и Godot **4.6.3** прошёл
**2 packaged cases**. Он установлен в `python/dist/godot_agent_server.exe`,
candidate/installed SHA256 — `6641b11b5fe8b2770cc791e64c449219df141b867f72e481cae10bc8bcdffac6`;
прежний файл и installation receipt сохранены вне checkout в
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-mcp-candidate-20261209-v1`.

Последующий `quick` именно установленного файла — **ok**: общие guards,
**118 owner-unit / 24 corpus / 68 выбранных pytest**, без ошибок и skips.
Проверены настоящий source/bundled stdio, две записи без диалога с человеком,
отказы без approved и с неверным digest, stale/reject/replay, порядок WAL и
побайтовый rollback. Отчёт —
`C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.3-mcp-quick-green.json`.
Первый quick с ошибочным несуществующим `editing.write_rollback` был **fail**
и не засчитан; повтор использует настоящего владельца `editing.rollback`.

Отдельная правка UID-предупреждения `AgentStatusBar.tscn` также подготовлена:
из `ext_resource` удалён только недействительный optional `uid`, путь, resource
ID и sidecar `AgentStatusBar.gd.uid` сохранены. Фокусированный unit-тест,
`test_ui_bugs_live.py` и live-проверка панели прошли; чистый disposable
`release-0.10.3-uid-repro` на Godot **4.6.3** завершился с exit code 0 без
`invalid UID` и `SCRIPT ERROR`. Это не требует новой сборки сервера.

UID-правка зафиксирована отдельным коммитом `4deb570913eda2067ec7f720e7b6c9f29da4ca7a`.
Ветка `release/0.10.3` отправлена в `origin` и локальный HEAD совпадает с
удалённым. Native `patch`, установка новых Windows/Linux CI bytes,
`reuse_run_id`, `main`, тег и публикация релиза пока не требуются и не
выполняются. Настройки OpenCode не менялись; после обновления нужно
переподключить MCP в `/mcps` и вручную проверить поведение настоящей модели.

## История подготовки 0.10.1

**Ближайший шаг:** зафиксировать проверенные native Windows/Linux сборки, повторить `release` для точных committed файлов и подготовить финальные platform ZIP/manifest/SHA256. Полный native `full` для `cf25703` прошёл обе платформы. Ручной сценарий создания игры одним запросом владелец подтвердил; это не закрывает остальные обязательные ручные сценарии. Работа только в `release/0.10.1`, без переноса в `main`, тега или публикации.

## Полная нативная проверка и синхронизация сборок — 6 декабря 2026

Verification `profile=full`, [run 47665861808](https://github.com/zzzlichzzz/Godot_agent/actions/runs/47665861808), для точного `cf25703caf9a2f47cf1f6ae1a93b6dba96301fee` завершился **success**: Windows, Linux и итоговый **Strict verification**. Автоматический push-run `47665666471` также прошёл. Исходные JSON-отчёты скачаны вместе с CI artifacts, ZIP bytes сверены с GitHub artifact digests; оба отчёта имеют `status=ok`, `profile=full`, `phase=all`, `native_complete=true`, тот же commit и одинаковый source SHA256. На Windows — **12 622 offline / 135 live**, на Linux — **12 609 offline / 134 live**, без ошибок и skips; все 76 проверок каждого отчёта прошли. Linux дополнительно прошёл точные 20 dock/browser cases, полный archive/install/rollback и закреплённый Mint gate. Прежние неуспешные runs этим не переписаны; это новый успешный native допуск исходников.

У обеих CI-сборок независимо сверены все **738** встроенных production Python/GDScript/contract/API-cache файлов с текущими исходниками. Из проверенного Linux artifact извлечён только обычный `python/dist/godot_agent_server` с исходным mode **0755**, проверены также checksum tarball и исходные именованные JUnit. Проверенные файлы установлены в согласованный checkout, SHA256 совпали с native full reports:

- Windows `python/dist/godot_agent_server.exe`: **30 755 494 байта**, SHA256 `005687A800243DDFA36456868FE082118218623273896C814FDB37BE4F938E8E`.
- Linux `python/dist/godot_agent_server`: **41 101 784 байта**, SHA256 `2C369BBE75AACCE084E01CB039815CF099A2B0C0FC369C624BD934C96F317A10`.

Runtime source и ограничения агента при синхронизации не менялись. Прежние файлы сохранены вне checkout в `release-preparation-cf25703-native-artifacts-20261206/backups`; два чужих сервера оставлены работающими. Все **120** чужих UID-файлов сохранили прежние SHA256. Отчёты, artifact metadata, проверка встроенных исходников и installation receipt находятся в `C:/Users/Lich/AppData/Local/Temp/opencode/release-preparation-cf25703-native-artifacts-20261206`.

Отдельный чистый offline snapshot до этого дал **2 failed / 12 608 passed / 3 skipped**: split-сканирование в плоской временной копии принимало весь Windows Temp за проект. Оба исходных случая без изменения кода прошли в согласованном checkout (**2 passed**) и чистой копии с правильным `addons/godot_agent` layout (**2 passed**). Локальные symlink skips из-за WinError 1314 не засчитаны как успех; новый полный native CI не имеет skips. Чужие UID и production path/owner guards ради локального прогона не менялись.

Независимый quick именно установленного Windows CI-файла **прошёл** на Godot 4.6.3: общие guards, **49 + 2 unit / 4 + 6 corpus / 5 installed/archive cases**, без skips; `native_complete=false`. Проверены настоящий onefile restart, сохранение/конфликт/откат, раздельный и смешанный scripted-scene workflow и полный архив. Отчёт — `C:/Users/Lich/AppData/Local/Temp/opencode/release-preparation-ci-native-installed-quick-20261206.json`. Это дополнительная проверка поставленного файла, не замена уже успешному полному native CI.

Обе сборки должны войти в release commit, а `Verification/profile=release` — повторно проверить эти committed bytes на обеих native ОС. Финальные platform ZIP/SHA256 и оставшийся настоящий provider/manual checklist ещё не приняты; подготовка не разрешает `main`, тег или публикацию и не изменяет опубликованный v0.10.0. Результаты последующего release-прогона и финальные artifact identities сохраняются отдельно, чтобы запись итогов не меняла уже проверенные пакеты. Ниже сохранён исторический ход подготовки и прежние результаты.

## Подготовка v0.10.1 к GitHub Releases — 6 декабря 2026

После исправления `9cca804cebad9d32189a26b84cf8c1d25f4a1c8c` владелец сообщил: «наконец то работает создание игр одним запросом». Для этого сценария прежний ручной FAIL закрыт пользовательским подтверждением. Принятая владельцем Windows-сборка имела SHA256 `F2ADC2ABDED9C1D284B7A7D3AD25A87FD8E40C7461083CBAE52B1B1D6A2EEAA8`; последующие изменения парсера этим сообщением вручную не приняты. Версию Godot и прочие пункты release checklist это сообщение отдельно не удостоверяет.

По запросу владельца начата подготовка 0.10.1, не публикация. Release notes дополнены фактическими исправлениями смешанных пакетов, компактного продолжения, DeepSeek и изолированного scene preview с явными ограничениями. На GitHub опубликован только v0.10.0; его assets не изменяются. Полный/release допуск, Linux-кандидат и финальные архивы пока не подтверждены.

Push-run Verification `47645379133` для `9cca804` выявил два блокера тестовой инфраструктуры. Проверка native scope ещё ожидала 12 Windows-идентичностей после добавления трёх Windows-only startup cases: локальный RED **1 failed / 235 passed**. Теперь проверяется точный полный состав, отсутствие дубликатов и реальный collection всех объявленных случаев, включая параметризованные; сами platform exclusions не расширялись. Второй блокер — `legacy parent already bound: minilich`: project replay восстанавливал `sys.modules`, но оставлял дочерние модули в package attributes. После cold replay следующий from-import использовал старую генерацию регистрации. Новый независимый RED дал **3 failed**, включая точное исключение CI и обычный/аварийный выход. Helper теперь восстанавливает только управляемые module-valued caches; production registry и проверки конфликтов не менялись. Начальный GREEN вместе с прежними binding/context/native-scope регрессиями — **27 passed**. Новые project-scope и прежние conflict tests добавлены в push lane; отдельная проверка отсутствия targets сначала дала RED.

Полный release-HEAD checkout восстановлен вместо sparse набора, без переключения ветки или заимствования development; хеши всех 122 ранее изменённых файлов сохранены (120 UID и два документа). Для дальнейшего gate загружен предписанный Godot **4.6.3.stable.official.7d41c59c4**, SHA256 архива совпал с закреплённым workflow. Профильный tooling/test-helper `quick` — **ok**: общие guards и **275 pytest**, без ошибок/skips; отчёт `C:/Users/Lich/AppData/Local/Temp/opencode/release-preparation-ci-repair-tests-quick-20261206.json`, `native_complete=false`. Первый вызов с ошибочным несуществующим `project.read` не засчитан; корректный повтор выполнен без фиктивного module_id, production-код не менялся. Оба полных native gate и точный release gate ещё предстоят; исправленные тесты и успешная ручная игра не являются допуском к публикации.

Для `8eb62db303caf98b56f1d50e6064aecb22fb6ba1` явно запущен `Verification/profile=full`, run `47650417277`; автоматический push-run — `47650341026`. Оба завершились неуспешно: push дал **757 failed / 2732 passed** с `legacy parent already bound`, Linux full остановился до сборки на двух SEC-05 fixture assertions. Windows full также не прошёл: offline collection остановился на неоформленной outer source revision, live suite — **12 failed / 117 passed** на прежнем report-only контракте тестов. Логи сохранены вне checkout в `release-preparation-8eb62db-ci-failures-20261206`; неуспешный gate не засчитан.

Трассировка полного push-prefix установила первый discarded package после `context/test_index_capture.py::test_reference_model_does_not_replace_stdlib`: context replay удалял новую генерацию из `sys.modules`, но оставлял целые `llm/context/editing` packages на прежнем `python.substrate`. Исправление project-helper само по себе этот более ранний источник не закрывало. Новый cold/interrupted RED — **2 failed**; context-helper теперь восстанавливает также эти module-valued caches, не расширяя набор изолируемых модулей и не меняя production registration/conflict rules. SEC-05 RED локально повторён — **2 failed / 7 passed**: fixture копировала только старый одиночный native source, а действующий exact permission требует пару launcher/worker. Fixture теперь содержит обе точные пары; дополнительные проверки требуют отказа оставшегося/обоих источников при удалении/изменении любого участника. Сам security checker, SHA/byte pins и native sources не менялись. Начальный общий GREEN — **86 passed**; cold-scope и paired-proof suites добавлены в push lane через отдельный retention RED.

Полный локальный push quick после этих двух исправлений всё ещё дал **758 failed / 2764 passed**: каскад `minilich` остался, поэтому адресный GREEN не засчитан как готовность серии. Следующая трассировка установила другой источник после `browser/test_browser_runtime_owner.py::test_ready_owner_returns_exact_driver_and_no_extra_launch`: browser replay также восстанавливал только `sys.modules`, оставляя старые `runtime_bindings/runtime_parent` на packages. Независимый cold/packages/registered и interrupted RED — **5 failed / 2 passed**, включая точное исключение CI при последующем project replay. Browser helper теперь восстанавливает module-valued caches существующих packages после выхода из прежнего scope, не меняя production bindings. Адресный общий GREEN — **86 passed**. Новый browser-scope test добавлен в push lane через отдельный retention RED.

После browser-коррекции повторён весь точный упорядоченный push-набор из workflow: **61 файл, 3530 passed**, без ошибок и skips (два прежних JUnit record_property warnings). Общие guards прошли, профиль `quick=ok`, `native_complete=false`; отчёт `C:/Users/Lich/AppData/Local/Temp/opencode/release-preparation-browser-full-push-quick-20261206.json`. Это закрывает воспроизведённый каскад тестовой регистрации, но не полный native gate. Следующая серия должна сохранить старые source pins через точную обратимую outer revision для уже принятых release-изменений и проверить актуальное compact continuation вместе с оставшимся legacy summary-only путём. Production source и серверные сборки этой тестовой серией не менялись.

Отдельный Windows artifact `quick --module deployment.updates` с Godot **4.6.3** прошёл общие guards, **2 unit**, **6 corpus**, **5 installed/archive tests**, без skips; `native_complete=false`, отчёт `release-preparation-windows-artifacts-quick-20261206.json`. Проверены именно установленный EXE, отдельный/смешанный workflow с Label, restart/conflicts/rollback и полный platform archive с consent/preservation/rollback. Это не полный Windows gate, не Linux приёмка и не финальные GitHub assets. Поставляемый EXE не менялся: новые правки затрагивают только тестовую инфраструктуру.

Серия исправления test replay отправлена как `ea1355c535500e23affc67f8376f9986f52d3aef`, локальный/remote HEAD совпали. Следующий source-proof RED независимо подтвердил обе отсутствовавшие outer revisions — **2 failed**. Для `structural_overlay.gd` и `agent_panel_part2.gd` добавлена точная обратимая внешняя ревизия к прежним release-base байтам; прежние цепочки, пины и goldens не заменены. Новый воспроизводимый capture использует закреплённый исторический extractor, отдельно принимает фактическую семантику двух текущих исходников и нового `scene_property_adapter.gd`. Проверены отказы на drift/hunks/preimage и воспроизводимость: вместе со всеми прежними proof/extraction suites — **808 passed**.

Post-write тесты разделены на текущий compact continuation и существующий legacy summary-only режим. Сохранены настоящий commit до follow-up, привязка к provider conversation, warnings/конфиденциальность, отказ повторного ticket, read consent, отсутствие неявной записи и exact rollback. Прогон выявил реальный дефект `panel_frame`: DONE перед DOM-карточкой терялся при канонизации, placeholder попадал в видимый текст, а комментарий после карточки перед DONE не отказывал. Owned adapter теперь сохраняет только фактически найденный DONE в обоих порядках, возвращает видимое пояснение без карточки и требует точный terminal tail; frozen parser не менялся. Legacy extra-action по-прежнему даёт фиксированное предупреждение без dispatch, active no-op получает ограниченную коррекцию. Начальный объединённый RED — **15 failed / 8 passed**; после исправления HTTP/parser GREEN — **23 passed**. Live Godot/Chrome для dock/rename/site-action матрицы — **18 passed**: настоящий commit и rollback-card видны до follow-up. Используются изолированные локальные страницы Chrome, не аккаунты провайдеров.

Полный локальный `full --phase offline` затем дал **21 failed / 12578 passed / 3 skipped**, одну предусмотренную native-platform deselection; отчёт `release-preparation-current-source-offline-20261206.json`. Это не допуск. Шестнадцать owner failures вызваны переиспользованием изменяемого test-singleton после предварительного импорта: новый normal/interrupted RED — **2 failed**; fixture теперь создаёт собственные owner/backend и восстанавливает прежние registry/package identities, не трогая существующего владельца или production guard. Для давно принятого reference-body исправления `5c579d2` добавлена точная обратимая outer proof к прежнему parser pin: исходные bytes/SHA/newline expectations не заменены. Scope старых 36 GDScript facts дополнен явно проверенными независимыми более поздними captures; mutation-test permanent input теперь сначала снимает последующие ревизии. Остальные проблемы среды не спрятаны: локальный UID не совпадает с committed scene, все **120 чужих UID** сохранены; три настоящих symlink security cases дают WinError 1314 и должны выполняться на native runner, не считаться PASS локально.

После этих исправлений объединённые owner/proof/scope и real-Chrome DOM проверки — **40 passed**. Реальная двухснимочная доставка проверена для обоих toolbar и DONE-order, включая канонический terminal marker, видимый текст и отказ commentary после карточки. Свежий Windows-кандидат `release-0.10.1-terminal-card-build-20261206` прошёл **4 packaged cases** на Godot **4.6.3**; все **738** встроенных production Python/GDScript/contract/API-cache файлов побайтно совпали с текущими исходниками. Проверенный EXE установлен, candidate/installed SHA256 совпали: `C49B61E6275BD62F787AA414BA89DB678646EF422C3D8134E2BF4C36F72D3957`, **30 436 591 байт**; прежний EXE сохранён в `godot-agent-server-pre-terminal-card-20261206.exe`. Отдельный installed-file `quick=ok`: общие guards, **49 unit / 4 corpus / 4 installed cases**, без skips, `native_complete=false`; отчёт `release-terminal-card-installed-quick-20261206.json`.

Первый source/proof quick дал **1183 pytest PASS**, но сам профиль **fail**: одновременно запущенные проверки одного checkout столкнулись на fixture project lock, три корпусных ответа вернули conflict. Это не засчитано. Последовательный повтор `quick=ok`: общие guards, **49 unit / 4 corpus / 1191 pytest**, без skips, `native_complete=false`; отчёт `release-terminal-card-source-proofs-quick-v2-20261206.json`. Для полного offline создан отдельный detached verification-worktree того же release HEAD с точными scoped изменениями, без чужих UID; основной checkout и 120 сохранённых UID не заменялись. Независимо воспроизведена ещё одна проблема CI: стандартный depth-one checkout не содержит старых Git objects. Capture tests теперь получают только явно разрешённые исторические bytes через прежние endpoint-checked обратимые proofs, а независимый extractor уже присутствует в substrate с прежним точным SHA/size. Production parsers, goldens и pins не заменены; загрузок или исполнения другого extractor нет. Новый no-history RED — **4 failed**, затем вместе с прежними reproduction/drift tests — **82 passed**. Отдельное сравнение с настоящими Git blobs подтвердило точное совпадение всех **12** восстановленных исторических источников; внешний receipt `release-preparation-hermetic-source-identity-20261206.json`. Повторные native full/release gates и release admission остаются открытыми.

Серия source-proof/card отправлена как `0a8b797519abd72375fbff11c1a313edb63e0079`; локальный/remote HEAD совпали, в checkout остались только 120 сохранённых UID. Push Verification `47664007980` прошёл. Повторный full `47664070048` пока не принят: Linux собрал новый native кандидат и выполнил все **20 dock/browser cases**, но последующий строгий JUnit checker всё ещё ожидал 19 и отверг добавленную `test_open_deepseek_chat_mirrors_draft_without_sending` как unexpected. Это не ошибка самих 20 проверок и не Linux admission: archive/Mint/strict full не были выполнены. Tooling RED — **2 failed / 7 passed**; точный обязательный перечень дополнен этим одним именем, проверки Counter identity, пропусков/ошибок/дубликатов/подмен сохранены. Скачанный исходный Linux JUnit побайтно проверен по digest загруженного CI artifact и принят исправленным checker как ровно 20 успешных именованных случаев; новая unit-регрессия требует отказа при отсутствии live-input case. Профильный tooling `quick=ok`: общие guards и **66 pytest**, без skips; отчёт `release-native-live-input-manifest-quick-20261206.json`, `native_complete=false`. Production sources/EXE не менялись, пересборка сервера для этой коррекции не требуется. Windows full на этом run пока не подтверждён.

Для `0a8b797` вне checkout подготовлен Windows ZIP-кандидат: **912 файлов**, SHA256 `5BF709BEB00278A3C48ED5389A89E2CEE942F880F8E10F2EB36D79BAA27781E0`; каждый файл, manifest/modes/checksum сверены с committed bytes. Отдельный `quick --module deployment.updates` полного native archive — **ok**, общие guards, **2 unit / 6 corpus / 1 installed/archive case**, без skips; отчёт `release-preparation-0a8b797-complete-windows-archive-quick-20261206.json`, `native_complete=false`. Это промежуточный кандидат, не опубликованный final asset. Поставляемый Linux EXE пока старый и не содержит текущих mixed/script-isolation/parser исправлений; его необходимо заменить только после успешной native проверки. Финальные archives, оба полных gate, повторный exact-artifact release и оставшийся ручной checklist открыты.

## Отказ Label.position после принятия скриптов — 6 декабря 2026

Ручная проверка владельца выявила следующий реальный FAIL: два скрипта успешно COMMITTED одним предложением, но обычное «Принять» привело к `POST /chat/continue 400`, `create_scene/property_missing`. По сохранённому PREPARED пакету установлен точный отказ: операция 13, `UI/ScoreLabel.position = Vector2(24,18)`. Ошибка не в ticket и не в выборе «Принять»: native executor требует STORAGE у имени position, хотя Control сохраняет его через offsets. Отдельное воспроизведение точного action и скриптов в disposable overlay подтвердило сообщение «Сохраняемое свойство не найдено: position», исходные байты не изменились.

RED реального HTTP mixed-сценария — **1 failed** после настоящего подтверждения скриптов. [ADR-0115](adr/0115-control-position-persistence.md): frozen executor не изменён; доверенный subclass в прежнем изолированном overlay допускает только local Control.position, finite Vector2 и четыре фактических float STORAGE offsets без READ_ONLY. Native setter и pack/instantiate проверяют сохранение. Прежние semantic/output hashes, original recapture, script isolation, consent/WAL/rollback обязательны. Для anchored Control исследование выявило отличие detached от runtime координат: первоначально получались offsets 24/18 вместо -176/-132. Проверка была ошибочно рассчитана на parent size, недоступный detached Godot. Nonzero anchors, Container и RTL явно отказывают; последующее изменение anchors не обходит ограничение. Это узкое исправление Label, а не новый runtime layout.

Адресный GREEN с настоящим Godot 4.6.1 — **21 passed**: обычное принятие скриптов → UI-сцена → main_scene, один ответ модели, separate consent, no source execution, размеры свободного Control, stale-target conflict, неподдерживаемые свойства/layout, точный reverse rollback и доверенные scratch dependencies. Packaged regression расширена Label.position/text в отдельном и смешанном предложении.

Профильный `quick --module assistant.write` — **ok**: общие guards, **49 unit**, **4 corpus**, **102 выбранных pytest**, без ошибок и skips; `native_complete=false`. Внешний отчёт: `C:/Users/Lich/AppData/Local/Temp/opencode/release-control-position-quick-20261206.json`. Свежий Windows-кандидат собран во внешнем `release-0.10.1-control-position-build-20261206`; candidate tests — **4 passed**, включая Label.position, обычные и смешанные предложения, separate consent, conflicts, canary nonexecution, restart и exact rollback.

Проверенный EXE установлен в `python/dist/godot_agent_server.exe`, candidate/installed SHA256 совпал: `F2ADC2ABDED9C1D284B7A7D3AD25A87FD8E40C7461083CBAE52B1B1D6A2EEAA8`, **30 435 238 байт**. Предыдущая mixed-package сборка сохранена в `C:/Users/Lich/AppData/Local/Temp/opencode/godot-agent-server-pre-control-position-20261206.exe`. Отдельный installed-file `quick` — **ok**: общие guards, **49 unit**, **4 corpus**, **4 installed cases**, без ошибок и skips; отчёт `release-control-position-installed-quick-20261206.json`. Проверялся именно установленный onefile на disposable-проектах; пользовательские скрипты и чужие серверы не менялись. Godot **4.6.1** не заменяет предписанный 4.6.3; full/native/release и ручная live-model/gameplay приёмка не выполнены. Прежний ручной FAIL остаётся открытым до проверки владельца.

## Смешанные пакеты из одного ответа — 6 декабря 2026

По отдельному согласию владельца восстановлен сценарий одного законченного предложения со скриптами, сценами и настройками. [ADR-0114](adr/0114-staged-mixed-action-packages.md): очередь принадлежит `assistant.write`, а не HTTP/GDScript. Весь допустимый состав и пути проверяются до первого preview. Соседние текстовые действия объединяются в transaction; структурные стадии подготавливаются после COMMITTED предшественника. Каждая стадия сохраняет собственные preview/digest, явное подтверждение, WAL и rollback. Состав, stage IDs, chat binding и guards закреплены в PREPARED/digest. `assistant_turn.after` проверяет настоящую квитанцию и готовит следующий preview без модельного запроса. Старые text-only планы остаются атомарными.

Начальный RED: **5 failed** — смешанный ответ отвергался и вызывал лишний запрос модели вместо preview. Первый real-engine GREEN: **5 passed** — два скрипта, две сцены, главная сцена, отдельные подтверждения, canary nonexecution и точный обратный rollback. Security RED отдельно выявил закрытие живого хвоста повтором старой квитанции и двойной PREPARED после пропущенной no-op стадии; исправлен поиск первого реального successor с повторным использованием только ещё ожидающего preview. Расширенный GREEN — **27 passed**: forbidden tails, forged receipts, policy/chat conflicts, stop/reject, expiry, foreign edits, restart, no-op replay и девять известных стадий за пределами восьми модельных шагов. Проверка панели дополнительно воспроизвела ошибку `pending_action=rename_symbol` для batch label; label больше не меняет тип transaction.

Дополнительный RED показал, что `continues` смешанного плана ещё вызывал «Продолжи план» вместо ограниченной коррекции полного предложения. Mixed multipart теперь отвергается до накопления частей; прежние text-only multipart остаются совместимыми. Отдельная security-регрессия подтверждает, что Stop запрещает confirm уже подготовленного successor, не только подготовку будущих стадий.

Предварительный профильный `quick --module assistant.write` прошёл: общие guards, **49 unit**, **4 corpus**, **280 pytest**, без skips; `native_complete=false`, внешний отчёт `release-mixed-package-quick-20261206.json`. Первый mixed-capable Windows-кандидат прошёл **4 packaged cases**, включая четыре отдельно подтверждённые стадии из одного плана. В финальном review отдельно воспроизведён rollback-tail дефект: откат первой или средней стадии через `assistant_rollback` либо прямой `write_rollback` не закрывал pending successor, если вручную вернуть прежние байты. RED — **4 failed, 2 passed**; forged rollback уже не отменял живую очередь. Теперь закрытие очереди проверяет durable `ROLLING_BACK/ROLLED_BACK` каждой стадии, не только хеши и marker корневого плана. Адресный GREEN — **6 passed**. Первый кандидат не установлен.

После rollback-коррекции повторён профильный `quick --module assistant.write`: общие guards, **49 unit**, **4 corpus**, **76 выбранных pytest**, без ошибок и skips; `native_complete=false`. Внешний отчёт: `C:/Users/Lich/AppData/Local/Temp/opencode/release-mixed-package-final-quick-20261206.json`. Финальный Windows-кандидат собран во внешнем `release-0.10.1-mixed-package-build-v2-20261206`; candidate tests — **4 passed**, включая восстановление байтов после прямого rollback и запрет подтверждения либо продвижения оставшегося хвоста.

Проверенный EXE установлен в `python/dist/godot_agent_server.exe`; candidate/installed SHA256 совпал: `9CC8F0D525FC3429F501EE2D104F61DE70B81F8C4D433BC26E0EEBC871BD9B39`, **30 434 981 байт**. Предыдущая compact-continuation сборка сохранена в `C:/Users/Lich/AppData/Local/Temp/opencode/godot-agent-server-pre-mixed-package-20261206.exe`. Отдельный installed-file `quick` — **ok**: общие guards, **49 unit**, **4 corpus**, **4 installed cases**, без skips; отчёт `release-mixed-package-installed-quick-20261206.json`. Проверялся именно установленный onefile на временных проектах: отдельные и смешанные предложения, WAL/consent, dependency conflict, canary nonexecution, restart и точный rollback. Чужие серверы и проекты не останавливались и не менялись.

Промпт теперь предлагает полный известный dependency-ordered пакет, а не отдельный модельный ответ на сцену. Обрезанный mixed multipart, вложенные планы, чтения, неизвестные операции и raw scene/resource/settings writes не допускаются. Хвост не применён без отдельного согласия; ошибка или отказ сохраняет прежние commits. Локальный итог пакета не доказывает игровой запуск или требования вне пакета. Проверки используют Godot **4.6.1**, не подменяют предписанный 4.6.3. Ручной live-model/game FAIL остаётся открытым.

## Продолжение без повторной отправки задачи — 6 декабря 2026

По уточнению владельца короткая задача уже доступна модели в истории браузерного чата. После подтверждённой записи отправляются только безопасные COMMITTED факты последнего шага и короткое указание продолжить; исходный запрос и прежние квитанции заново не передаются. После согласованного чтения отправляется только результат, после no-op — только объяснение отсутствия новой записи. Локальная исходная задача, учёт применённых шагов, привязка к чату, one-shot tickets, отдельные подтверждения и ограничение повторного no-op сохранены. История API также собирается прежним backend; повтор задачи новым сообщением не нужен.

RED HTTP-регрессий: **4 failed, 1 passed** — исходная задача повторялась после записи, чтения и no-op. GREEN: `verify.py quick --module assistant.write` — общие стражи, **49 unit**, **4 corpus**, **47 pytest**, без skips; `native_complete=false`. Отчёт: `C:/Users/Lich/AppData/Local/Temp/opencode/release-compact-continuation-quick-20261206.json`. Windows-кандидат собран в `C:/Users/Lich/AppData/Local/Temp/opencode/release-0.10.1-compact-continuation-build-20261206/dist/godot_agent_server.exe`; candidate tests — **3 passed**. Проверенный EXE установлен; SHA256 `2C8E59D759F90ACC54A9F3DCE168787D0F3EDB438E3317C0B59BFE3B673EB3B7`, 30 404 763 байта. Прежний EXE сохранён в `C:/Users/Lich/AppData/Local/Temp/opencode/godot-agent-server-pre-compact-continuation-20261206.exe`. Отдельный installed-file `quick` — **ok**: общие стражи, **49 unit**, **4 corpus**, **3 installed cases**, без skips; отчёт `release-compact-continuation-installed-quick-20261206.json`. Это уточнение заменяет повторную отправку цели, описанную в предыдущей записи; не означает приёмку живой модели или игры. Проверки использовали Godot 4.6.1, не заменяют требуемые 4.6.3/full/native/release gates.

На момент compact-continuation по вопросу владельца проверен пробел пакетного режима: несколько скриптов поддерживались одним `transaction`, но смешанный ответ со скриптами и несколькими структурными сценами ещё не поддерживался. Промпт требовал отдельный structural preview, а `NativePlanner` переводил `plan` в текстовую transaction, которая сцены отвергала. Та проверенная цепочка обращалась к модели между стадиями; она не доказывала смешанный пакет. Восстановление этого сценария описано в новой записи выше.

## Повтор старого ответа, продолжение задачи и ссылки на скрипты — 6 декабря 2026

Работа только в `release/0.10.1`, без кода development. По запросу владельца read-only изучены workflow и prompt исторического main `ba0535d4dec43c32750e601a6ca86e377abc6af3` (27 октября). Его legacy prompt уже совпадает с закреплённым шаблоном; рабочий modular prompt был другим. В нём восстановлены полезные правила: исходная цель сохраняется, известные взаимозависимые текстовые изменения объединяются в transaction, затем отдельно предлагаются сцена и настройки. Старый последовательный executor `plan/step` не перенесён: текущий `plan` остаётся атомарным текстовым preview.

В реальном сохранённом release-транскрипте после записи `src/main.gd` continuation вернул прежнее предложение того же файла. RED в настоящем wait подтвердил несовпадение baseline с очищенным от toolbar снимком. Owned DeepSeek adapter теперь сравнивает одинаковую проекцию независимо от изменения DOM-count; закреплённый native parser не менялся. Дополнительный real-Chrome тест нашёл задержку при принятии нового count за baseline после отказа старого frame: сохранён исходный pre-submit count и общий deadline, повторной отправки нет.

Continuation получает исходную цель и накопленные COMMITTED факты — только operation/названные моделью изменённые пути, без содержимого файлов и локальных warnings. Они сохраняются и после согласованного чтения. Автопродолжение не становится выдуманным пользовательским сообщением. Неверный read-ticket не поглощает действующий запрос. Уже выполненное предложение получает один ограниченный запрос следующего шага; повторный no-op даёт явное «Задача не завершена», а не ложный финал. One-shot tickets, согласие на чтение и отдельное подтверждение каждой записи сохранены.

Владелец отдельно согласовал второй блокер: прежний overlay отказывал всем `.gd`, поэтому обычная сцена игры и `set_main_scene` были недоступны. [ADR-0113](adr/0113-isolated-scene-script-references.md) разрешает только канонические ссылки через инертный интерфейс из direct native extends, простых exports, сигналов и `_on_*`. Исходники **никогда не попадают в Godot preview**; @tool, script/global-class inheritance, сложные exports и scripted resources по-прежнему отказывают. Зависимости входят в digest как read-only guards; чужая правка до confirm даёт `stale_plan` без эффектов. Native executor, согласие/WAL/rollback и локальные `.gd.uid` не менялись.

Последние адресные проверки до профильного quick:

- Чат/парсер/assistant после исправления read-ticket — **141 passed**.
- Security/overlay + HTTP scripts→scene→main_scene с настоящим Godot, canary nonexecution, dependency conflicts и точный обратный rollback — **58 passed**.
- Composition injection, обратимая outer revision поверх прежних byte pins, gateway и real-engine workflow — **39 passed**; architectural lint — **passed**.
- После исправления persistent DOM-count: wait-регрессии и настоящий Chrome на изолированном HTML — **37 passed**, включая два real-wait случая. Это не настоящий сайт DeepSeek и не сессия модели.

Финальная проверка изоляции нашла алиасы расширения `.GD/.gD/.Gd` в косвенных shader-зависимостях. Три RED-регрессии подтвердили обход прежней проекции; теперь такие пути отказывают до копирования и запуска Godot. После этой правки профильный `quick --module assistant.write` повторён — **ok**: layers/limits/contract/security, 49 owner-unit и четыре corpus-case прошли; выбранный набор — **248 passed**, без пропусков. Внешний отчёт: `release-0.10.1-progression-quick-v2-20261206.json`.

Финальный Windows-кандидат собран во внешнем `release-0.10.1-progression-build-v2-20261206`. Candidate EXE прошёл **3 passed**: два installed restart/rollback/conflict случая и новая настоящая цепочка text transaction → scripted scene → main_scene с canary, dependency conflict и точным обратным rollback. Это вызовы настоящего onefile HTTP-сервера, не ответы живой модели. Проверенный файл установлен в `python/dist/godot_agent_server.exe`; SHA256 совпал с кандидатом: `4585F21F2EB46E1F9812A285D871717EE5DDD122C849EC4D076F0D52BFDC9F22`, размер 30 404 683 байта. Исходный EXE сохранён вне checkout: `C:\Users\Lich\AppData\Local\Temp\opencode\godot-agent-server-pre-progression-20261206.exe`; промежуточная проверенная сборка — в `godot-agent-server-pre-progression-v2-20261206.exe` там же.

После установки выполнен отдельный `quick --module assistant.write` именно с checkout EXE: общие guards, 49 owner-unit, четыре corpus-case и **3 installed cases** — **ok**, без пропусков. Внешний отчёт: `release-0.10.1-installed-progression-quick-v2-20261206.json`. Установленный файл проверен на disposable-проектах; рабочая игра и чужие процессы не менялись.

Использовались Python 3.11, Godot **4.6.1**, Chrome 158 и локальный offline ChromeDriver. Требуемый для полной приёмки Godot 4.6.3 этим прогоном не заменяется. Full, native Linux, release gate и ручная игровая приёмка не выполнены; публикация main/tag не разрешена. Следующее действие: ручной сценарий владельца на установленном кандидате; commit/push этой проверенной серии — только в release.

## Рабочая папка и границы релизного ремонта — 5 декабря 2026

По уточнению владельца рабочая папка — `D:\vajno\Godot\godot-agent-release-0.10.1-test\addons\godot_agent`, ветка — только `release/0.10.1`. Здесь оформлен разреженный Git-checkout именно этой ветки, без копирования development, тестовых корпусов или новых runtime-функций. До настройки Git все **901** поставляемый файл совпали с сохранённым манифестом `1191f893685708db0c8d7ec7f9deab0b3403f2bd`; после настройки их SHA256 остались прежними. Локально сгенерированные Godot `.gd.uid` сохранены, не заменены версиями из Git и не включаются в исправления.

Workbench, modeling/artwork/graphics workspace в поставляемых исходниках и контрактах не найдены. Исправления из `feat/assistant-task-continuation` и незавершённый structural script-stub путь **не перенесены**. Допустимы только исправления чатов/парсеров/инструкций и производительности агента, без новых 2D/3D, моделирования и текстурирования.

Релизные оптимизации `8348d21` и `1dc65524` сохранены: worker для запуска EXE/update helper, отложенная проверка обновлений, offline-cache-first ChromeDriver. EXE не заменён и не пересобирался: SHA256 `997293ed1f26b5410443e4cf74ec3602f6b04429e64033936a0c8a6c4ab35e00`. Настройки привязки к первому CPU в проверенных Python/GDScript исходниках не обнаружены. Во время read-only диагностики ни редактор, ни HTTP-сервер этого проекта не работали; поэтому текущую CPU affinity и причину нового подвисания запуска **не измеряли**. Чужие Godot/MCP процессы не останавливались.

Эта запись фиксирует рабочую среду и сохранность прежних исправлений, а не новый замер задержки запуска.

## Продолжение исходной задачи после подтверждённой записи — 5 декабря 2026

В release-addon добавлен узкий чат-поток: после COMMITTED receipt активной задачи сервер выдаёт одноразовый ticket, панель вызывает `/chat/continue`, а сервер повторно проходит через обычный `assistant_turn`. Ответ продолжения попадает в обычную обработку панели. Каждый write по-прежнему требует отдельного preview и явного подтверждения; каждый read — отдельного согласия. При отсутствии активной задачи остаётся legacy summary/report-путь. Смена чата блокируется при ожидающем preview и после успешной навигации инвалидирует временные HTTP tickets. Структурные executor/overlay, modelling и 2D/3D-код не менялись.

Промпт уточнён для DeepSeek и других подключённых моделей: `DONE` завершает только один ответ, не исходную задачу; после подтверждённой записи цель остаётся активной. Каждую зависимую запись модель предлагает отдельно, после чего требуются новый preview и явное подтверждение; для чтения нужно отдельное согласие. Только COMMITTED receipt подтверждает запись, а финальный ответ не должен заявлять о выполнении, пока запрошенные результаты не подтверждены. Пояснение вне `agent_action` не является частью действия; полный reference-body должен находиться в том же fence. Число строк `*_ref_lines` не является условием корректности тела, если его точные границы валидны. Parser сохраняет отделение видимого пояснения от канонического действия и просит исправление при отсутствующем теле reference. Это пока не доказательство, что реальная модель сформирует ожидаемый ответ.

Адресный HTTP-smoke с подменённым агентом — **passed**: одна задача получила два последовательных preview, оба были подтверждены отдельными запросами, повторное использование continuation-ticket отклонено (409), затем прошёл третий turn с финальным ответом. Подменённый агент не записывал файлы, поэтому это проверка маршрутов/состояния, не запись в проект и не проверка реального UI или модели. Тест `test_effective_prompt_defines_task_completion_and_step_boundaries` — **1 passed**; `py_compile` и `git diff --check` — **passed**. В `verify.py quick` guards, module/unit и corpus проверки прошли, но сбор выбранного pytest-теста завершилась ошибкой импорта (`attempted relative import with no known parent package`), поэтому профильный quick не считается успешным.

После последнего изменения промпта Windows-кандидат пересобран из release-коммита `34e9598`: `C:\Users\Lich\AppData\Local\Temp\opencode\godot-agent-release-prompt-clarity-build-20261205\dist\godot_agent_server.exe`. Кандидат и установленный `python/dist/godot_agent_server.exe` прошли `test_installed_server_start.py` на disposable-проекте (**1 passed** для каждого пути); их SHA256 совпадает: `086E8867D695EF23C7DA032119D70F1F316E5AABDB109BE9135988C4A18DABCC`. Предыдущий установленный EXE сохранён вне checkout: `C:\Users\Lich\AppData\Local\Temp\opencode\godot-agent-server-pre-prompt-clarity-20261205.exe`. Startup/API-smoke не проверяет живой dock, модель или продолжение реальной задачи.

Live-provider тест и замер фактической задержки включения/CPU affinity **не выполнялись**. `/health` не доказывает правильность continuation через реальный UI, работу DeepSeek/Sonnet или отсутствие загрузочной паузы. Существующие фоновые launch/update workers, отложенная проверка обновлений и offline-cache-first ChromeDriver не менялись.

**Следующее действие:** вручную воспроизвести исходный DeepSeek-запрос в этой release-копии и записать раздельно время готовности сервера, генерации модели и обработки после генерации. Не считать fake-agent smoke, `/health` или headless-сканирование live acceptance или разрешением на выпуск.

## Исправление границы `*_ref_lines` и fast completion — 5 декабря 2026

Повторно разобран текущий `MyLog.txt` без записи извлечённого кода в проект. В нём два ответа `create_file` для `res://src/player.gd`: первый использует полностью размеченное тело `PLAYER_GD` с объявленными 162 строками и фактическими 175; второй передаёт `content` inline. Оба сохранённых блока успешно прошли `parse_action_json`; первый разрешил тело длиной 5 051 символ, второй — 4 246. В обоих случаях ошибка парсинга отсутствовала. Для первого exact-body completion теперь также возвращает true. Это replay сохранённой разметки, не доказательство байтов исходного живого DOM и не запись файла.

Причина ложного ожидания для DeepSeek: полнота передачи искала `===END_LABEL===` только в display-тексте, хотя извлекатель заменяет точную action-карточку placeholder-ом; fast completion дополнительно декодировал весь `actionRaw` как один JSON и отвергал корректный JSON с прикреплённым reference-body. Исправлено: явное тело из `actionRaw` считается полнотой только при наличии его END-маркера там же; валидность хвоста проверяется через `attached_refs`; объявленный `*_ref_lines` — подсказка, а не условие отказа. В промпте больше не требуется угадывать число строк. Быстрый обход приблизительной DOM-высоты применяется только к точному action-frame после остановки генератора и двух идентичных полных снимков; обычная проза сохраняет layout-проверку. Detached display-текст по-прежнему не служит источником байтов.

Адресные проверки: attached reference с несовпадающим числом строк, запрет брать detached body из display, граница применения layout-bypass и HTTP-preview без записи проекта — **5 passed**. Отдельный in-memory replay двух action-блоков из `MyLog.txt` — **оба разобраны**, preview/применение не запускались. Новый Windows-кандидат собран из этой release-папки и установлен: SHA256 `D7262D7E0FDF44F0EDDE1D782DA27DE777B1F96297B1EB24B6F2BF03984F6272`. Запуск установленного EXE с disposable-проектом — **1 passed**; прежний EXE сохранён вне дерева: `C:\Users\Lich\AppData\Local\Temp\opencode\godot-agent-server-pre-player-ref-boundary-20261205.exe`. Это startup/API-smoke, не проверка настоящего dock или провайдера.

В `MyLog.txt` нет текста о фактическом reject/stopper после этих двух предложений; причина прежней остановки по одному этому файлу не установлена. Исторические 20,663 мс после DONE относятся к Arena AI Direct и не объясняются DeepSeek `extract_answer_settled`; Arena задержка остаётся отдельным расследованием. Ручной live-provider прогон на новом установленном кандидате ещё не выполнен. Новые generated `.gd.uid` не включать; полная/release-приёмка не заявляется.

## Ручная приёмка 0.10.1 — FAIL, 3 декабря 2026

Владелец отклонил кандидат `831e6a5`: подвисание при включении плагина,
медленные подключение/начало навигации и завершение ответа DeepSeek, слишком
низкая кнопка отправки и две кнопки «Ждём…»/«Стоп» вместо одной меняющейся.
После подтверждённого создания скрипта панель не получила итог модели.
Прежние успешные native/release-прогоны остаются историческими результатами,
но не означают ручной приёмки или разрешения на выпуск.

В изолированном профиле ручной проверки обнаружено повторяющееся ожидание
около 22,6 с после `verify_ms`. Сохранённая форма ответа:
`===DONE===` перед `agent_actionКопироватьСкачать` и карточкой действия.
Исправлено и проверено в настоящем Chrome и wait/settle-тесте: toolbar убирается
только при положительном DOM-доказательстве, полнота байтов/виртуальные пустоты
и два стабильных снимка сохранены. Terminal-card сохраняет настоящий DONE после
action, не придумывая его; HTTP preview → confirm → report → rollback проверен.

Единственная увеличенная кнопка меняет Send → Stop → Stopping и допускает retry
неудачной остановки. Enter, health/locale, reconnect, non-chat busy и узкая
раскладка проверены в настоящем доке. Изолированный замер нашёл 22–24-секундную
паузу в copy/create доверенного update helper на главном потоке; chat server
при enable не запускался. После переноса примитивов на worker enable — 859 мс,
худший кадр — 17 мс. Отмена/retry, уже одобренный apply и удаление владельца
worker проверены; согласие, trusted source, fixed argv и digest не менялись.

В отдельном профиле Chrome автоматический поиск драйвера занимал 20,15 с.
Offline-cache-first с обычным fallback сократил полный запуск с 21,00 до 1,53 с,
первая навигация — 0,66 с. Явный driver сохранён; facade/ownership/stealth прежние.
Старое write_report: 31,5 с, outcome:error; причина отказа не доказана. Добавлена
закрытая локальная summary_result без текстов/путей/исключений; все восемь исходов,
one-shot ticket и запрет исполнения receipt-action проверены. Ошибка инструкций
не подтверждена. Рабочий проект/профиль владельца не менялся.

Исторические пины/эталоны сохранены обратимым outer revision; новые текущие
факты захвачены независимым закреплённым extractor, SEC-05 — exact paired pins.

Профильный quick после исправления изоляции тестовых поколений: **1040 passed**,
без failures/errors/skips; layers/limits/contract/security и оба owner-профиля
прошли, `native_complete=false`. Отчёт: внешний
`release-manual-repair-0.10.1-20261203/responsiveness-quick-v2.json`.
Кандидат Windows собран во внешнем каталоге, SHA256
`8D99817E0069AAA0A39B94C4CE49143EAFD2897C9ECE7483D14726484A13DDD4`, размер
46 368 544 байт. Реальный Godot/standalone запуск кандидата — **1 passed**;
после установки в `python/dist/godot_agent_server.exe` SHA256 совпал с кандидатом.
Проверка установленного файла с реальным Godot и standalone — **1 passed**;
подтверждение/перезапуск/точный rollback и later-edit conflict на ephemeral-портах
— **2 passed**. Для Godot/standalone launch-check порт 5000 был проверен свободным
и использован только disposable тестом; restart/rollback проверки использовали
собственные ephemeral-порты.

Ремонт опубликован в release `8348d21`; независимый forward-port на базу
development `a85622f` — `7f5c181` (отдельная ветка, не слита в более новый
development HEAD). Это не меняет ручной FAIL и не заменяет полный/native/release gate.

## Повторная ручная проверка DeepSeek — FAIL, 3 декабря 2026

На подготовленной копии владелец сообщил: чтение DeepSeek срабатывает примерно в
половине попыток, остальное из проверенного работает, но один корректно выглядящий
запрос/ответ не был обработан. Проверены локальные логи и сама тестовая копия:
`res://src/mini_game.gd` и `mini_game.tscn` не созданы, файлы проекта не менялись.
В транскрипте действие `create_file` содержит повреждённое тело; объявлено 63
строки, фактически передано 49, с нарушенной структурой и идентификаторами.

У соответствующего хода `kind=message`, `outcome=final`, `total_ms=29418`,
`verify_ms=6770`, `first_text_ms=null`, `visible_done_ms=null`; чтение не
записано. Успешный `analyze_rename` зафиксирован в предыдущем отдельном ходе,
поэтому он не подтверждает чтение этого запроса. Воспроизведение классификатора
показало причину молчаливого сброса карточки: после отдельной DOM-карточки действия
следовало пояснение до терминального DONE, из-за чего карточка превращалась в
обычный текст и обходила ограниченный путь коррекции.

Добавлена регрессия на полном HTTP/send/write-пути: такая карточка теперь вызывает
bounded correction; первое предложение не исполняется и не становится preview,
preview возможен только после корректного повторного terminal action. Отдельная
проверка mismatched `content_ref_lines` подтверждает коррекцию повреждённой передачи
до preview. Проверки также сохраняют различие между реальным DOM-действием и
цитированными примерами. Профильный `quick --module assistant.write` — **151 passed**;
`native_complete=false`. Windows-кандидат собран во внешнем каталоге, SHA256
`35EE89DEC42FE836008F1F98721AEE4FD460AC387E98F645B2A3FBE1BA96BE01`, размер
46,369,259 байт. Его запуск через Godot/standalone — **1 passed**; после установки
в `python/dist/godot_agent_server.exe` хэш совпал, restart/rollback и later-edit
conflict на owned ephemeral-портах — **2 passed**. Повторного ручного прогона на
настоящем DeepSeek с этой сборкой пока нет; статус остаётся **FAIL**, полный/native/
release gates открыты. Следующий шаг — подготовить обновление пользовательской
тестовой копии через журналируемый workflow после проверки, что редактор её не
держит, и повторить только затронутый сценарий. Публикация в main/tag не разрешена.

## Повторная проверка live input и запуска сервера — 4 декабря 2026

В предыдущем ручном ходе черновик не доходил до DeepSeek-композитора открытого
сохранённого чата. Причина была в том, что панель трактовала любой открытый DeepSeek
чат как ручной вход. Теперь `/chats/open` получает `live_input_ready` только из
подтверждённого, warning-free восстановления постоянного conversation route;
новая/home/login-страница по-прежнему молчит до явной отправки. Два реальных dock/
HTTP/Chrome-теста прошли: текст появился в локальном composer без Submit, а
`/sign_in` остался quiet-until-Send. Это не заменяет повтор с настоящей сессией
DeepSeek и не подтверждает результат прежнего ручного сценария.

Отдельный disposable editor замер до изменения показал синхронный
`OS.create_process` длительностью около 11,46 с и такой же худший кадр; готовность
сервера занимала около 16,3 с. Теперь создание packaged-процесса выполняется в
root-owned worker: при том же классе проверки вызов на editor thread занял 9,84 мс,
худший кадр — 15,86 мс, сервер готов за 13,12 с; worker сообщил примерно 10,11 с
на создание процесса. Поиск executable кандидатов остаётся синхронным, как и
отдельный Python fallback; не заявляем, что весь поиск/запуск переведён в поток.
Root worker разделяет один запуск, сохраняет положительный owned PID и переживает
удаление dock. Lifecycle/failure-retry тест прошёл.

Scoped Windows `quick` с владельцами `assistant.write` и `deployment.updates` —
**944 passed**, без failures/errors/skips; один Linux-only test node был корректно
deselected на Windows. Shared guards и оба owner module/unit/corpus прошли;
`native_complete=false`. Отчёт: внешний
`release-manual-repair-0.10.1-20261203/server-launch-quick-v2.json`.
Candidate v3, собранный из этих runtime-исходников, — 46 370 379 байт,
SHA256 `E14B8165A80DC3898B3A8D033F5DC5EECD872DCE948CBB371CB0F92817AFB83A`.
Тест packaged launch через реальный Godot и последующий zero-argument standalone,
вместе с responsiveness probe — **2 passed**. Кандидат установлен в
`python/dist/godot_agent_server.exe` с совпадающими SHA256/размером; installed
restart/rollback и later-edit conflict на disposable ephemeral-портах — **2 passed**.

Эти проверки не закрывают повторную ручную приёмку. Сборка v3 была установлена в
пользовательскую тестовую копию отдельным journaled workflow; это подтверждает
версию файлов, но не результат настоящего DeepSeek retest. Остаточное ожидание
после verification не объявляется исправленным. Manual status остаётся **FAIL**;
full/native/release gates открыты, main/tag/publication не разрешены.

## Новые замечания после установки v3 — FAIL

Последние доступные локальные transcript/timing файлы на момент проверки были
обновлены `2026-12-04T09:40:41Z` и не содержали более позднего ручного хода. В
запросе «сделай маленькую игру со сценой и скриптом» журнал подтверждает только
один committed `create_file` (`res://src/mini_game.gd`); отдельного `create_scene`
или изменения сцены нет. Значит запрошенный мини-проект не завершён. Это не даёт
основания считать, что парсер потерял сцену: записи такого действия в журнале нет.

Связанный `write_report` завершился за 33 773 мс с
`summary_result=action_rejected`, `verify_ms=7 178`, `chars=5 586`. Это
устанавливает причину прежнего общего предупреждения: одноразовый итоговый ход
вернул дополнительное действие, которое безопасно не исполнялось, а причина
не была показана в панели. Сам текст/операция отклонённого действия в лог не
сохранялись; утверждать, что это была именно сцена, нельзя. Исправление показывает
короткое объяснение и предлагает отправить отдельное обычное сообщение; оно не
запускает action, не повторяет запрос и не минует preview/confirm. Проверки
сохраняют `action_rejected`, one-shot билет и отсутствие dispatch; новая сборка и
installed EXE identity теперь проверены выше. Нового ответа модели после фикса пока
нет.

Для живого ввода регрессия теперь проходит путь открытый сохранённый чат → кнопка
«+» → выбор DeepSeek → новый чат: черновик попадает в изолированный Chrome composer
без Submit. `/sign_in` по-прежнему не вызывает page-status/live-input и ждёт явного
Send. Тест использует локальный composer, а не вошедший аккаунт DeepSeek; реальная
provider-сессия этой новой ветки пока не проверена. Тестовый редактор владельца
был открыт во время диагностики, поэтому его проект и браузерная сессия не
перезапускались и не перезаписывались. Позже scoped `quick --module assistant.write`
с контекстными, summary, parser, login, dock, recovery и browser-mirror регрессиями
завершился **139 passed**, без ошибок/пропусков; shared layers/limits/contract/security
PASS, `native_complete=false`. Отчёт: внешний
`release-manual-repair-0.10.1-20261203/summary-liveinput-quick-v3.json`.
Candidate and installed Windows EXE are identical: 46 371 540 bytes, SHA256
`a0bf981ad65e3b210d71a1f6a1f79eabe37aa2e8f46cd9d524260ef568822807`. Packaged
Godot → server → zero-argument standalone, async responsiveness and installed
restart/rollback checks: **4 passed**; measured `launch_call_ms=8.44`,
`worst_frame_ms=13.107`, `ready_ms=14105`. These checks do not establish provider
or manual acceptance.
Ранее отдельно прошли 15 focused новых-chat/receipt-dock случаев; это не добавляется
к quick как новый набор.

Для action-bearing receipt summary теперь возвращается только фиксированное
объяснение: дополнительное действие не выполнялось и для продолжения нужно новое
обычное сообщение. Тесты подтверждают отсутствие action dispatch, retry и обхода
preview/confirm. Ручная копия проекта не менялась: её Godot editor был открыт, и
файлы проекта не трогались. Journaled обновление возможно только после подтверждения
закрытия редактора и повторной проверки активных процессов.
Реальный доступ к текущей сессии DeepSeek не подтверждён: встроенный браузер не
загрузил WAF challenge (`ERR_TUNNEL_CONNECTION_FAILED`), а локальный agent Chrome
на 9222 не был доступен. Поэтому эти проверки не доказывают работу на странице
DeepSeek; manual acceptance остаётся **FAIL**, full/native/release gates открыты.

## Plain JSON после inline-code — FAIL до уточнения, исправлено в рабочей ветке

Новый ручной пример показал ответ DeepSeek, где после вводного текста с
`src/scenes/main.tscn` и `src/mini_game.gd` в отдельном абзаце находился bare JSON
`read_file`, а часть второго пути была разбита ссылкой. Native extractor корректно
не считал такой абзац dedicated action card: `<a href>` не становится action bytes,
а сохранённый transcript сам по себе не доказывает наличие DONE. Старый fallback
возвращал **0** intent-кандидатов, поэтому корректное чтение могло выглядеть как
обычный текстовый ответ.

Добавлен узкий DOM-подтверждённый fallback только для завершающей последовательности
самостоятельных JSON-абзацев. Он принимает видимый текст дочерних узлов ссылки, но
никогда не использует `href`; отказывает для blockquote, code/pre, списков, таблиц,
скрытых/inert-узлов и комментария после JSON. Результат остаётся только кандидатом
для `AGENT_READ`: сначала требуется подтверждение намерения модели, затем обычное
отдельное согласие на каждое чтение. Автоматического action dispatch нет, strict
completion/two-snapshot проверки и quoted-example guards не изменены.

Проверки: реальный Chrome DOM — **6 passed**; HTTP/gateway unframed-read сценарий
с двумя отправками, intent-confirmation и отсутствием эффектов — **1 passed**;
соседние DeepSeek terminal-card/parser/report-boundary и unframed suites — **80
passed, 5 skipped**; scoped `quick --module assistant.write` — **106 passed**,
без ошибок/пропусков, shared layers/limits/contract/security PASS,
`native_complete=false`. Отчёт: внешний
`release-manual-repair-0.10.1-20261203/paragraph-json-quick.json`.

Свежий Windows candidate собран из этих исходников: 46 374 210 bytes,
SHA256 `997293ed1f26b5410443e4cf74ec3602f6b04429e64033936a0c8a6c4ab35e00`;
Godot → packaged server запуск — **1 passed**, установленный EXE с тем же hash;
restart/rollback на ephemeral-портах — **2 passed**. Этот candidate ещё не
установлен в пользовательскую ручную копию. Manual acceptance остаётся **FAIL**:
нужны journaled deployment и настоящий повтор на странице DeepSeek.

## Разделение разработки и релизной подготовки — 3 декабря 2026

Владелец согласовал [ADR-0112](adr/0112-parallel-release-branches.md): новые механики остаются в `development`, кандидат стабилизируется в `release/0.10.1` от `203929a` плюс правила/CI этой серии. Release-fix переносится вперёд в разработку; весь новый development обратно в кандидат не вливается. Параллельные редакторы/сборки требуют разных worktree, проектов, профилей и портов. Создание линии не разрешает перенос в `main`, тег или выпуск.

Последнее native scoped подтверждение isolation-fix `203929a`: Linux push `47101624839`, job `144236574744`, **3098 passed**, восемь прежних host deselections, две warnings, без failures/errors/skips; настоящий pinned Godot 4.6.3 запущен, `native_complete=false`. Предыдущий полный `47091128653` остаётся FAIL на `646b3e0`: **28 Linux assertion-отказов** (24 history, 2 A2 case-identity, 2 project casing). Шесть общих fixture setup errors исправлены последующей scoped-серией, не повторным full. Конечный failure index: `native-evidence-47091128653-_vupyv_y/failure-index.json` во внешнем корне результатов; сбор evidence завершён, повторять collector/dispatch не нужно.

Разбор конечной очереди выполнен в отдельной release-копии: две storage-строки подтверждены Linux push, остальные 22 history и четыре case-identity/casing воспроизведены и исправлены на границе тестового ввода/metadata (ниже). Frozen inputs, наблюдения и pins сохранены; общий bounded quick — **2349 passed**. Исправления отправлены в `release/0.10.1` (`b17f5a9`) и отдельно вперёд в `development` (`605ba7b`), без переноса новых development-документов в кандидат. Разделение CI full-build и release-проверки закоммиченных бинарников проверено локально. Последующие полные native результаты и отдельный runtime-fix описаны ниже; старый провал не переобъявляется успехом. Тестовые/CI-серии сами по себе runtime и Windows EXE не меняли.

Проверка новой CI-маршрутизации: RED — один отказ из-за отсутствия `release/**`; затем scoped `quick --test tests/py/tools/test_verification_profiles.py` — **42 passed**, без failures/errors/skips, layers/limits/contract/security PASS, одно прежнее limits warning, `native_complete=false`. Отчёт: `release-branch-policy-quick-20261203.json` во внешнем корне результатов. После проверки изменена только поясняющая документация; тесты/сборки ради этого не повторялись.

## Полные native gates и frozen restart rollback — 3 декабря 2026

Оба полных gate на точном `ad19f111d86a2016285fc63d7ed8fb25bff54dac`
завершились успешно: [run 47115788898](https://github.com/zzzlichzzz/Godot_agent/actions/runs/47115788898).
Windows: **12325 offline + 111 native/live**, Linux: **12311 offline + 113 native/live**,
без ошибок/пропусков; strict/native completeness и все обязательные проверки PASS.
Artifacts собраны один раз, проверены official digests, точные report/source/binary
identities, PE/ELF architecture, Linux 0755 и обязательные JUnit.
Это результат `full` исходников ad19f11, не `release` будущих изменённых bytes.

Из этих artifacts установлены Windows/Linux файлы с install journal/backups до
эффектов. Дополнительная проверка установленного EXE на временном проекте и
собственном ephemeral порту нашла настоящий runtime-блокер: после нового onefile
процесса `assistant_rollback` даёт 403 «проект или политика изменились после
предпросмотра». В policy ошибочно попадал случайный PyInstaller extraction root.
Шесть предшествующих installed-check стадий прошли; отчёт сохранён как FAIL,
пользовательский порт 5000/проект/браузер не затронуты.

Исправление у владельца executable binding привязывает только `PathPolicy.agent_dir`
к стабильному deployment из `sys.executable`; bundled cache/planner/resource roots
остаются прежними. Source launch не меняется. Security-регрессия сначала **6 failed /
5 passed**, затем **11 passed**: genuine recomposition/restart rollback, смена
проекта/deployment/прав, отсутствие consent, чужая последующая правка, self-edit
защита установленного аддона и различные layout. Старые transient-policy receipts
не переписываются. Отдельная точная обратимая source-ревизия сохраняет все прежние
bootstrap pins и отказывает на любое другое изменение: **68 passed** вместе с
прежними maintenance/gateway proof. Настоящий двухпроцессный packaged тест дал
**2 failed** на старом EXE, затем **2 passed** на новом кандидате и **2 passed**
после его journaled установки. Проверены точное восстановление и настоящий
later-edit conflict; профиль/token сохраняются, порт 5000 не используется.
Проверенный тогда локальный Windows EXE: 46365172 bytes,
SHA256 `4884999ee0723516212500d8a3d5c94a421f332c2d4e5b67cfe4ac1417c17f3b`.
Это промежуточный кандидат; финальные native-сборки этой правки указаны ниже.

Bounded quick с настоящим Godot 4.6.3: `assistant.write`, `editing.write_apply`,
`editing.rollback` — **49/44/25 unit**, **4/16/4 corpus**,
плюс **109 selected**, без ошибок/пропусков; четыре общих стража PASS, одно прежнее
limits warning, `native_complete=false`. Отчёт
`release-frozen-policy-with-godot-quick-20261203.json` во внешнем корне результатов.
Первый quick без переменной пути Godot сохранён как FAIL, не засчитан.
После проверки обновлена только поясняющая документация. Runtime-fix отправлен
как `3783670`; отдельно перенесён в development как `b0911ce` через detached
worktree. Его affected quick также PASS; development-бинарники сохранены, поскольку
там уже другой runtime. Прежний успешный full не приписывается новой правке.
В исходном `development` активны чужие modeling-правки: не переключать/не менять
их рабочую копию и не выполнять в ней очередной cherry-pick.

### Синхронизация native-сборок runtime-fix

Новый `full` на точном `3783670dc337ba950aeacd171679ccb4cb94ff07`:
[run 47128382342](https://github.com/zzzlichzzz/Godot_agent/actions/runs/47128382342)
— оба native gate и Strict verification PASS. Windows: **12343 offline + 113
native/live**, Linux: **12329 offline + 115 native/live**, без ошибок/пропусков.
Оба отчёта содержат одинаковый source fingerprint и `native_complete=true`;
проверены official artifact digests, report/source/binary identities, PE/ELF,
Linux 0755, 19 dock и один archive JUnit. Evidence собрано один раз во внешнем
`release-native-evidence-47128382342`; повторный collector не нужен.

Из этого full journaled-установлены и сверены обе поставляемые сборки:

- Windows: **30687618 bytes**, SHA256
  `dd40ee468e2568549a4cf12b5085a30e06788bee81747a243dac43aeb0690e9e`.
- Linux: **41034088 bytes**, SHA256
  `6c1ecbe73cb7fef78b58b9257f1dc0ec04af2ade9b06151ff7c6b39fae196135`,
  Git mode `100755`.

Проверка именно установленного Windows EXE на временном проекте с настоящим
Godot 4.6.3 и собственным ephemeral портом — **8 стадий PASS**: auth/read/verify,
отказ без эффектов, stale-plan conflict, WAL до записи, отсутствие обхода consent,
подтверждённая запись, новый процесс с прежним token, точный rollback и owned
shutdown. Отчёт: `installed-release-0.10.1-3783670dc337-dd40ee468e25/installed-check.json`
во внешнем корне результатов. Старый failed installed-check сохранён.

Следующее действие — `release` обоих native gate на commit с этими binaries,
без пересборки, затем финальные platform ZIP и проверка их точных bytes и
установки/обновления/отката. Дальнейшие результаты сохраняются во внешнем
readiness ledger, чтобы не менять проверенный состав пакета ради отметки статуса.
**Exact-artifact release и formal real-provider/manual acceptance ещё pending.**
Обязательны [ручной чеклист](release-manual-checklist.md) и все пять D137;
synthetic/backend CI их не заменяют. Перенос в main, тег и публикация не разрешены.

## History: два storage-result пути — 3 декабря 2026

В готовом Linux evidence `history-001-storage-project` и `history-004-storage-user` отличаются только native-разделителями `result.storage`; снимки файлов и chain ID совпадают. Для ровно этих двух pinned строк добавлен обратимый test-only перенос представления пути. Он проверяет весь typed record и прежние manifest/record pins, меняет только точный корень/суффикс storage metadata и оставляет исходное полное сравнение с frozen expected. Неизвестный путь, смешанные разделители, подмена input/expected/provenance и неподдержанный carrier отвергаются. Хеши/байты, снимки и chain ID не нормализуются; отдельные мутации продолжают ломать полное сравнение. Независимый unadapted host-тест проверяет абсолютный путь, настоящий `samefile`, snapshots directory и сохранность посторонних bytes.

POSIX-spelling replay настоящих наблюдений на Windows сначала дал **2 failed** в прежнем полном assertion; после переноса весь history с новой границей — **111 passed**. Scoped Windows `quick --test tests/py/engine_cache --test tests/py/tools/test_verification_profiles.py`: **384 passed**, без failures/errors/skips, layers/limits/contract/security PASS, одно прежнее limits warning, `native_complete=false`. Отчёт: `release-0.10.1-history-storage-quick-20261203.json` во внешнем корне результатов. После проверки изменены только поясняющая документация и пробел в тесте, исполняемая логика сохранена. CI push включает новые отрицательные проверки и оба исходных nodeid; его Linux-результат ещё не заявлен. Frozen JSON, runtime и EXE не менялись, пересборка/full/collector не запускались.

Exact-SHA Linux push `47108647853` на `670c390` завершился `success`. Следующие 22 history и четыре casing-случая исправляются отдельной серией, не входят в этот storage-коммит.

## Остальная history/casing очередь — 3 декабря 2026

Девятнадцать history-строк воспроизведены настоящим POSIX stream/paths вводом на Windows: **19 failed** в прежнем полном assertion. Finite pinned capture теперь подаёт CRLF и точные snapshot relative paths до настоящей сериализации/IO; каждый журнал по-прежнему записывается, хешируется и сверяется целиком. Ограничены число driver-вызовов, число записей и имена/владелец snapshot/temp descriptor. Два duplicate-входа получают только временные in-root aliases с доказанным `samefile` и guarded cleanup; duplicate-политика не подменяется. Два точных host error carrier переносятся обратимо, включая исходный ошибочный `res://` ввод case-036. Unadapted host-тесты отдельно проверяют native bytes, newline, separator, физическую identity, cleanup и ошибки. После исправления stream/host и весь исходный history локально проходят; frozen JSON/пины, runtime и EXE не менялись.

Два A2 case-only и два project casing metadata replay сначала дали **4 failed** в исходных полных assertions. A2 получает настоящие временные physical aliases только во время fixed prepare-driver (два prepare), с проверкой identity и точного восстановления fixture. Requested resource casing не меняется; отдельно переносятся только объявленные absolute metadata физически того же объекта. Для project casing обратимо переносятся только две rename-пары, failed-пары и точный recovery error carrier; state, rollback result, middle/before/after, casing и bytes остаются исходными assertion-данными. Новые границы проверяют отказ на подмену input/expected/carrier, roundtrip, сохранение payload-corruption отказов и независимое native поведение. Casing boundary и четыре исходных теста: **77 passed**, без ошибок/пропусков (`release-casing-metadata-green-20261203.xml`). Следующий общий scoped quick и полные exact-SHA native gates ещё не заявлены; это не релизная приёмка.

Общий Windows `quick` для `tests/py/engine_cache`, `tests/py/judge_a2`, `tests/py/project` и `test_verification_profiles.py` завершён: **2349 passed**, без failures/errors/skips, layers/limits/contract/security PASS, одно прежнее limits warning, `native_complete=false`. Отчёт: `release-history-casing-quick-20261203.json` во внешнем корне результатов; source stability сохранена. Первый запуск остановил внешний лимит 120 с до pytest-результата; завершённый повтор не считается новым full или native-приёмкой. После проверки обновлена только поясняющая документация. Полные exact-SHA native gates и точные поставляемые артефакты пока не приняты.

Linux push quick этой серии на точном `b17f5a992cca27a3fe5465da6b67e20a3a86f14e` завершился `success`: [run 47114193737](https://github.com/zzzlichzzz/Godot_agent/actions/runs/47114193737). Подтверждён bounded Linux-путь новых границ и исходных corpus assertions; этот автоматический push не равен полным native gate или релизной приёмке.

### Проверка поставляемых бинарников и Node 24 в CI (2026-12-03)

Устранена подмена предмета release-проверки: `full` по-прежнему строит, устанавливает и проверяет кандидаты; `release` не пересобирает сервер и сначала проверяет совпадение установленного файла с `HEAD`. Windows evidence содержит именно установленный EXE. Linux сохраняет executable mode, пакует установленный файл и побайтово сверяет содержимое tar без подмены сервера. Все обязательные native/browser/archive/Mint/strict стадии сохранены. Шесть новых контрактных проверок сначала RED на прежнем CI; профильный quick с verification-profile тестами — **54 passed**, без ошибок/пропусков, четыре общих стража PASS.

По предупреждению владельца заменены Node 20 actions во всех workflow: `actions/checkout@v7.0.1`, `actions/setup-python@v7.1.0`, `actions/upload-artifact@v7.0.2`. На 2026-12-03 официальные releases и их `action.yml` подтверждают `node24`; hosted `ubuntu-22.04`/`windows-2022` совместимы, используемые входы сохранены. У upload явно задано `archive: true`, чтобы не менять ZIP/digest/collector контракт. Node 20 не маскируется переменной принудительного runtime. Две workflow-проверки сначала RED; итоговый quick новых Node/ZIP и artifact-profile границ — **21 passed**, без ошибок/пропусков, четыре общих стража PASS, одно прежнее limits warning, `native_complete=false`. Отчёты `release-artifact-profile-quick-20261203.json` и `release-node24-artifact-quick-20261203.json` внешние. Это локальная проверка CI-контракта, не заявление об успешных полных native gates.

## Текущий план исправлений — 2 декабря 2026

Шесть пунктов запроса на базе `6f1d8f3` выполнены отдельными исправлениями в `development`; открытых строк этой очереди нет. Дальнейшие незавершённые проверки перечислены ниже. Их закрытие и полная приёмка остаются обязательными перед `main` или релизом.

**Новый запрос после полного прогона:** исправить обнаруженные блокеры и подготовить ручную приёмку, без слияния и выпуска. Исходная версия — `030385b`; подробности прежнего неуспешного прогона ниже остаются историческими фактами, не заменяются новыми результатами.

| Очередь | Исправление и критерий | Статус |
|---|---|---|
| 4 | Исправить подтверждённые корпусом/контрактом расхождения модулей и соседних тестов; тот же RED → GREEN | В работе |
| 5 | Свежие соответствующие исходникам кандидаты, installed checks, полный Windows/Linux gate; неизменность проверяемого дерева | Ожидает |

**Инфраструктурная серия проверена:** совместимый с Python 3.11 `lstat`-детектор отсекает настоящую junction и не подавляет отказ чтения metadata; context scope изолирует и восстанавливает чужие aliases. Исправлены legacy stdout, внешняя driver-переменная, запуск console probe и полный комплект updater fixture. Scoped `quick` прошёл: **401 passed**, без skips/errors, layers/limits/contract/security — PASS; `native_complete=false`. Отчёт: `C:\Users\Lich\AppData\Local\Temp\opencode\release-repair-infrastructure-quick-final-20261202.json`. Исходники и установленный EXE во время прогона не менялись; runtime-код этой серией не изменён. Новый named JUnit-gate проверен на реальном Linux JUnit: все 19 identities совпадают, исторический failure по-прежнему отвергается; это не новый Linux-прогон.

**Серия collection/source identity проверена:** observer проходит обе исторические ревизии; единая обратимая цепочка покрывает все **290** исходных script-fact строк и не меняет их semantic goldens. Новый bridge из 15 переходов воспроизводится из Git-объектов `f5c3b4f` → `7162c57`; два промежуточных D133-входа восстановлены по прежним точным pin. Все прежние manifest/revision JSON сохранены. Scoped `quick`: **423 passed**, без skips/errors; layers/limits/contract/security — PASS, `native_complete=false`. Отчёт: `C:\Users\Lich\AppData\Local\Temp\opencode\release-repair-provenance-quick-final-20261202.json`. Runtime и установленный EXE не менялись.

Серия collection/source identity отправлена в `development`: `f1844dfbf1eb0749ec11a83ab73a98882c3adb15`; локальный HEAD сверен с remote.

**Scope-серия проверена:** пять отсутствовавших native-путей добавлены отдельным `maintenance_script_facts/manifest.json`, прежние четыре manifest сохранены. Источники взяты из `8a57a23f4c562e47750797d4b7c8977e30b15fee`; ожидания получены настоящими функциями независимого `scene_deps.py` из `ba0535d4dec43c32750e601a6ca86e377abc6af3`, после проверки прежнего pin `19866/dbd502afeca7fa2fe97d49a995438c551d313d1713e6591865ab2bf3b053067b`. Обе исходные scope-проверки сначала падали на пяти отсутствующих путях, после исправления они и новые проверки дали **10 passed**. Повторный capture совпал побайтово: SHA256 `db49ae746eb46634b2b126f81c933e4530f50d690fa8ec87ce96e33789665d69`. Первый `quick` оборвался из-за `MemoryError`/Git `Out of memory` и не считается успехом. После восстановления памяти повторный scoped `quick`: **400 passed**, без skips/errors; layers/limits/contract/security — PASS, `native_complete=false`. Отчёт: `C:\Users\Lich\AppData\Local\Temp\opencode\release-repair-scope-quick-final-20261202.json`. Runtime и EXE не менялись. Закрытая scope-проверка удалена из очереди ниже.

Scope-серия отправлена в `development`: `691df67681c4ede01f3aebe1e896b5e790ff007b`; локальный HEAD сверен с remote.

**Устаревшее уведомление при новой навигации исправлено:** при начале новой загрузки стартовый экран очищает прежний status; повторный показ той же загрузки не очищает её progress/error. Runtime-diff — одна вставленная строка в `show_loading()`, без изменения HTTP, отмены, очереди, подтверждений и файлов проекта. Четыре настоящих dock/HTTP-сценария (сайты, список чатов, новый чат, открытие чата) до исправления падали на `STALE_NOTICE_ON_NEW_NAVIGATION`, после проходят; отдельный случай сохраняет новую настоящую ошибку. Соседние cold-start/update/presentation/UI-проверки и строгие source-proof включены в scoped `quick`: **429 passed**, без skips/errors; layers/limits/contract/security — PASS, `native_complete=false`. Отчёты: `stale-loading-notice-red-isolated-20261202.xml`, `stale-loading-notice-green-20261202.xml`, `stale-loading-notice-quick-20261202.json` в локальном корне результатов. Исходные смешанные LF/CRLF сохранены; отдельная обратимая `loading_notice_revision.json` восстанавливает прежний pin, не меняя старые fixture. Серверный EXE этой серией не изменялся; новый полный или release-gate не запускался.

**Сообщение при копировании в открытый Godot:** владелец сообщил об одиночном `Identifier not found: _server_start_deadline_msec`; после перезапуска ошибок и предупреждений при работе не наблюдал. Проверенные navigation/server-link байты копии совпали с репозиторием; поле объявлено в родителе. На полном комплекте исходников ошибка не воспроизведена; частичное обновление/кэш редактора — возможная, но не доказанная причина. Стартовая логика не менялась, рабочий проект владельца не редактировался. Владелец также сообщил об успешной остальной ручной проверке; без перечня сценариев и точной версии это не формальное закрытие всех пунктов приёмки.

**Подготовка релиза на `2ee8497`:** свежий `full --phase offline` завершился неуспешно, `native_complete=false`. Static layers/limits/contract/security прошли; discovery сохранил 13 отказов; не прошли корпуса `assistant.judge`, `editing.file_refactor`, `editing.split_gd`, `editing.split_py`, `engine_kb.class_api`, `verification.api_check`, `verification.check`. `context.ask` теперь проходит 213 случаев. Общий pytest остановился при collection, ни один тест не исполнился: hook пытался повторно применить старую ревизию к двум уже позднее захваченным scope-фактам. Доказательства — `release-preparation-baseline-offline-2ee8497-20261202.{json,txt}` в локальном корне результатов; исторический полный результат ниже сохранён.

**Граница scope-capture исправлена:** отдельно захваченные пять фактов проверяются на точное равенство своему frozen manifest и не прогоняются через предшествующие capture ревизии. Прежние 290 фактов и их цепочки не изменены. Расширенная регрессия до исправления дала **293 passed / 2 failed**, после — **315 passed** вместе с source/scope/generator-проверками; подмена identity или semantic-поля нового факта отвергается. Scoped `quick`, включая исполнение всех пяти новых frozen фактов: **320 passed**, без skips/errors; layers/limits/contract/security — PASS, `native_complete=false`. Отчёт — `release-preparation-scope-collection-quick-20261202.json` в локальном корне результатов. Полный offline `--collect-only` теперь собирает **6970** тестов без ошибок; это не их исполнение. Runtime, EXE и все прежние manifest/revision JSON этой правкой не менялись; четыре semantic-расхождения и остальные блокеры остаются открытыми.

Граница scope-capture отправлена в `development`: `1ab44296dcb2428b561c04756206f94244e0e9aa`; локальный HEAD сверен с remote.

**Семантика четырёх изменённых native-файлов доказана отдельно:** старые факты продолжают проверяться на восстановленных точных исходниках `42edc07`, без изменения их bytes/hash/handlers/signals/connected. Дополнительная текущая приёмка захвачена независимым frozen `scene_deps.py` из `ba0535d4` на фиксированном `2ee8497`; replacement-реализация не используется как oracle. Capture сначала проверяет каждый старый source-pin и старый golden тем же независимым reference, затем сохраняет обратимые raw hunks и новые факты. Изменения ограничены удалением `_on_live_input_toggled` в panel/part1, двумя сигналами стартового экрана и тремя прежними updater handlers; connectivity проверяется и для удалённых методов. Новый `native_semantic_revision.json` воспроизводится побайтово, SHA256 `d6558e5fc316b1a5fdcc63a7b9f14149719ceaf5a481eceea862bd3d2a0a80f6`. Исходные четыре отказа сначала воспроизведены: **337 passed / 4 failed**; та же проверка после разделения исторической/текущей приёмки и новые fail-closed/generator-регрессии — **697 passed**. Runtime и EXE не менялись. Следующая проверка серии — scoped `quick`; полный gate остаётся открытым.

Scoped `quick` semantic-серии: **PASS, 824 passed**, без errors/skips; layers/limits/contract/security PASS, `native_complete=false`. Итоговый отчёт после обновления журнала: `C:\Users\Lich\AppData\Local\Temp\opencode\release-preparation-native-semantics-quick-final-20261202.json`. Это тестовая серия без изменения runtime/EXE, не полный gate.

Semantic-серия отправлена в `development`: `0ba5a49e5f408dc078d2a0dcd9a8948ad9ebbc32`; локальный HEAD сверен с remote.

**Новый полный offline pytest на `0ba5a49`:** **6942 passed / 74 failed / 3 skipped**, 1234,74 с; это исполнение набора после починки collection, не полный native gate. Доказательства: `release-preparation-offline-after-native-semantics-0ba5a49-20261202.{txt,xml}` в локальном корне результатов. Кроме прежних proof/index/binding/docs/split/judge-отказов, выявлены 33 semantic-расхождения A3 и ошибки `RuntimeError` при подготовке записи в security-сценариях. Причины этих отказов ещё не установлены. Три настоящих Windows symlink-проверки отдельно повторены и пропущены с WinError 1314; junction-покрытие не заменяет их, настройки/права Windows не менялись.

**Восемь Python source-proof восстановлены:** новая обратимая `runtime/python_maintenance_revision.json` связывает существующие pin четырёх парсеров, двух symbol-refactor частей и Markdown из `42edc07`, а bootstrap D130 из `7ae19b1`, с точными историческими blobs `0ba5a49`. Старые manifest/revision JSON и semantic goldens сохранены; обычные тесты не вызывают Git и не импортируют старый код. Те же восемь byte-proof до исправления падали; после они, полные parser/LLM observations и fail-closed/generator-регрессии дали **499 passed**. Два Kimi DOM-наблюдения принимают только отдельное, явно обоснованное поле `answer.source`; все прежние поля сохраняются, см. [отклонение](deviations.md). Паритет A3 этой серией не исправлен и не заявлен. Повторный capture совпал побайтово, SHA256 `91351b27d1707b4a5aba7253edbc14c5d6b8e0785d78977d03890b94e0f423ba`. Scoped `quick`: **537 passed**, без errors/skips; layers/limits/contract/security PASS, одно предупреждение limits, `native_complete=false`. Отчёт — `release-preparation-python-proofs-quick-20261202.json`; runtime/EXE не менялись.

Python source-proof серия отправлена в `development`: `343e477b0ed09e1a8a29279cd5966bc1343b366c`; локальный HEAD сверен с remote.

**Причина 13 security-отказов подготовки записи установлена и исправлена в test helper:** `context.references()` восстанавливал `sys.modules`, но оставлял новые дочерние модули в атрибутах существующих Python packages. После reference replay импорт возвращал чужую генерацию `runtime_bindings`, и строгая регистрация закономерно отказывала с `legacy parent already bound: minilich`. Инструментированный security-прогон указал первый испорченный cache сразу после `test_reference_scope_isolates_and_restores_foreign_legacy_names`; независимый минимальный replay воспроизвёл тот же конфликт. Helper теперь изолирует и восстанавливает только управляемые module-valued package attributes, включая прежние `minilich` children; runtime-регистрация и защиты записи не менялись. Новая регрессия обычного/аварийного выхода сначала дала **2 failed**, после вместе с context corpus и затронутыми security-файлами — **245 passed**. Добавлена проверка удаления новых cached children при первоначальном отсутствии регистрации. Повтор всего security-набора — **688 passed / 3 skipped**, без failures/errors; три symlink skips с WinError 1314 по-прежнему блокируют полный допуск. Доказательства — `release-preparation-reference-scope-{red,green}-20261202.xml` и `release-preparation-security-after-reference-scope-20261202.xml`. Scoped `quick`: **248 passed**, без errors/skips; layers/limits/contract/security PASS, одно предупреждение limits, `native_complete=false`. Итоговый отчёт после обновления журнала — `release-preparation-reference-scope-quick-final-20261202.json`; полный gate не запускался. Runtime/EXE и frozen goldens не менялись.

Reference-scope серия отправлена в `development`: `fa0e3668b2d7e29476247397ac80e345192947a5`; локальный HEAD сверен с remote.

**Host/addon API cache исключён из обычного corpus replay:** harness сохраняет полный набор production-портов, но подставляет fixture-owned `ApiCacheStore` с тем же confined filesystem. Production bootstrap и fallback не менялись; прежние missing/empty/broken-cache goldens сохранены. Новая регрессия на изолированных external/bundled cache сначала дала **8 failed / 1 passed**, после вместе с соседними catalog/snapshot/cache-проверками — **104 passed**. Проверяются приоритет fixture, неизменность остальных портов и файлов, использование прежнего filesystem и повторное использование агента; отдельная проверка сохраняет production fallback. Реальные корпуса теперь совпадают: `engine_kb.class_api` **26/26**, `verification.api_check` **52/52**, `verification.check` **75/75**. В том же выводе deployment replay по-прежнему сообщает 6 touched / 0 passed без failures; это не шесть прошедших случаев и требует отдельной проверки учёта. Scoped `quick`, включая весь `tests/py/tools` и соседние snapshot/cache-проверки: **282 passed**, без errors/skips; layers/limits/contract/security PASS, одно предупреждение limits, `native_complete=false`. Итоговый отчёт после обновления журнала — `release-preparation-corpus-cache-quick-final-20261202.json`. Runtime, EXE и frozen goldens не менялись; полный gate остаётся открытым.

Cache-harness серия отправлена в `development`: `9fd59af645ced99c3abe2326b619b7073e5378c0`; локальный HEAD сверен с remote.

**Учёт и выбор deployment replay исправлены:** replay возвращал число failures вместо числа passed и запускался при выборе любого другого модуля. Поэтому шесть release-path случаев могли ошибочно дать `ok` модулю, собственные случаи которого вообще не выполнялись. Новая регрессия сначала дала **7 failed / 4 passed**, после — **11 passed**; проверены 0/1/3/6 несовпадений, точные отказы, набор выполненных путей, выбор release-модуля и отказ CLI `not_implemented`, когда остаются только чужие случаи. Реальный `deployment.updates` теперь даёт **6/6**, а три API-корпуса — только свои **26/26**, **52/52**, **75/75**, без примеси deployment. Scoped `quick`: **293 passed**, без errors/skips; layers/limits/contract/security PASS, одно предупреждение limits, `native_complete=false`. Итоговый отчёт после обновления журнала — `release-preparation-release-replay-quick-final-20261202.json`. Исходные cases/manifests, runtime и EXE не менялись; полный gate не заменяется.

Release-replay серия отправлена в `development`: `132f95ebf3c6f2857f3086a5b1b47f55155c34b4`; локальный HEAD сверен с remote.

**A3 metadata отделены от исторических business-goldens:** точный structural diagnostic всех 33 отказов выявил 66 добавленных private `unverified_details` и шесть изменений текста одной причины в двух allow-unverified случаях, без изменения подготовленных files/diffs и снимков проекта. Это report-ревизия `f5c3b4f6d2c7dc3bd1db01ad8ff036ccabce6894`, не новые ожидания, снятые с текущего кода. Отдельный adapter проверяет исходные pinned catalog/observations и полное совпадение переданных cases/expectations; добавляет details из прежних ссылок и явного исходного `allow_unverified`, а ровно в двух описанных случаях убирает вводящий в заблуждение совет о будущем переименовании. Все прочие поля и отказы сравниваются по-прежнему; дополнительно различаются JSON boolean/integer. Frozen JSON, runtime и EXE не менялись, исторический код не исполняется. Исходный real-facade тест сначала **33 failed / 47 passed**, после весь A3 вместе с проверками границы и отказами подмены — **180 passed**. Доказательства — `release-preparation-a3-metadata-{red,green}-20261202.xml`. Scoped `quick` с соседними source/security-проверками: **265 passed**, без errors/skips; layers/limits/contract/security PASS, одно предупреждение limits, `native_complete=false`. Итоговый отчёт после обновления журнала — `release-preparation-a3-metadata-quick-final-20261202.json`. Полный gate остаётся открытым.

A3 metadata-серия отправлена в `development`: `2d17e3d892fb6542c47b0e1f90e61f656d4abd0a`; локальный HEAD сверен с remote.

**Порядок split-сканирования исправлен у потребителя filesystem:** GDScript/Python сканеры принимали порядок `list_files()` за native walk, хотя полный лексикографический список ставит вложенные файлы раньше файлов корня. Неизменённые корпуса сначала дали **98/102** и **106/107**, новый тест на двух языках, трёх порядках выдачи и двух корнях — **12 failed**. Чистый helper относительных путей восстанавливает sorted-files-first DFS до чтения; policy-denied/скрытые/внешние соседи по-прежнему не читаются, входной список не меняется. После исправления module-тесты и новая регрессия — **801 passed**, реальные корпуса — **102/102** и **107/107**. Первый scoped `quick` не прошёл: новый helper превысил cohesion-потолок editing на 10 строк, а старый integration hook подменял только DiskFileSystem при действующем Godot-порте. Лимиты не расширялись: общий чистый порядок путевых данных размещён в formats; исходный refs-null случай сохранён для DiskFileSystem и дополнен настоящим GodotFiles, оба проверяют прежние ожидания, четыре вызова hook и read-only снимок. Эти проверки вместе с новым порядком — **14 passed**. Доказательства: `release-preparation-split-order-{red,green}-20261202.xml`, `release-preparation-split-order-source-quick-20261202.json`, `release-preparation-split-hook-and-order-green-20261202.xml`. Старый EXE отдельно воспроизводит обе ошибки порядка на временных проектах: **2 failed**, `release-preparation-installed-split-order-red-clean-20261202.xml`. Первый промежуточный Windows-кандидат прошёл пять packaged/MCP/update/startup проверок, но после переноса helper не считался артефактом окончательных исходников. Итоговая пересборка, установка и повторные проверки приведены ниже; прежние corpus goldens не менялись.

**Split: проверка окончательных исходников и Windows-файла.** После переноса helper source `quick-v2` прошёл layers/limits/contract/security, module/unit/corpus обоих владельцев: **625** и **596** unit-случаев, **102/102** и **107/107** corpus-случаев, плюс **12** новых selected checks без ошибок/пропусков. Editing остаётся на существующем потолке **8400** строк, без новых исключений. Свежий кандидат `release-preparation-split-order-win-candidate-v2-20261202/dist/godot_agent_server.exe` собран из этих исходников: **30359337** байт, SHA256 `1874adfec8faf088e7341fe89510208c5e0683bdca535f2ccf9ca355f00c3924`; обе новые packaged-регрессии прошли (**2 passed**). Проверенный файл установлен в `python/dist/godot_agent_server.exe`, SHA256 кандидата и установленного файла совпали; прежний EXE сохранён вне проекта. Повторные проверки именно установленного файла — **5 passed**: новый порядок двух языков, MCP preview-only, обновление/откат и запуск через Godot/standalone с authenticated reads/cache/freshness. Отчёты: `release-preparation-split-order-source-quick-v2-20261202.json`, `release-preparation-split-order-candidate-v2-green-20261202.xml`, `release-preparation-split-order-installed-green-20261202.xml`. Это scoped-приёмка Windows-серии, не полный/native/release gate; Linux-бинарник ещё не пересобран под это runtime-изменение.

Отдельный свежий диагностический набор оставшихся контрактов — **11 failed / 5 passed**, `release-preparation-remaining-contracts-red-20261202.xml`: lazy-binding guard (1), index skip-report (2), linked CLI/docs (3), staged cold start (1), AST/TypeError display (2), judge action-shape (2). Read-only диагностика cold-start доказала отсутствующий fixture asset: без `editor/core/project_file_io.gd` `tree` даёт `unavailable`, после добавления только этого файла в временную поставку — штатно находит `hello.gd`; runtime не менялся. До согласованного planned-перехода отдельный замер discovery загружал **34** настоящих модуля и отклонял **13** заготовок без MODULE. Ничто из этого не считается новым успешным full; прежние отказы сохранены.

Финальный scoped-контроль split-серии со стабильным установленным EXE записывается отдельно в `release-preparation-split-order-source-quick-final-20261202.json`; этот профиль остаётся `quick`, а не полным native/release gate.

Split-серия с проверенным Windows EXE отправлена в `development`: `dc23ba5ec5288b9d4b0d726784596d19725ec953`, HEAD сверен с remote; финальный scoped-report PASS с теми же 625/596 unit, 102/107 corpus и 12 selected checks, `native_complete=false`.

**Cold-start fixture восстановлен без изменения production IO.** Тот же исходный cold-start тест сначала не мог вызвать независимый `tree`, потому что его временная поставка содержала python/contract, но не обязательный `editor/core/project_file_io.gd`. В fixture добавлен только настоящий native primitive; прежние удалённый модуль, broken import, dependency-unavailable и unknown-tool assertions сохранены, не заменены test-профилем. Ошибочный ответ `tree` теперь дополнительно печатается при отказе вместо вторичного KeyError. Весь `test_module_composition.py` — **10 passed**, scoped quick вместе с неизменённой исторической module-selector приёмкой — **80 passed**, без ошибок/пропусков, static guards PASS, одно limits warning, `native_complete=false`. Доказательства: исходный `release-preparation-remaining-contracts-red-20261202.xml`, `release-preparation-cold-composition-green-20261202.xml`, итоговый `release-preparation-cold-composition-quick-final-20261202.json`. Runtime, EXE и frozen fixtures этой серией не менялись.

Владелец явно согласовал оформить 13 полностью пустых заготовок как планы, не как реализованные модули. Статический разбор подтвердил отсутствие функций/классов во всех 13 каталогах; это не отключение работающих возможностей и не разрешение замалчивать сломанные MODULE.

Cold-start серия отправлена в `development`: `3e5e5cf8672d2c9ae7a7dc4a24f0fc440572e664`; HEAD сверен с remote.

**Планы отделены от реализации по заранее оформленному [ADR-0107](adr/0107-planned-module-scaffolds.md).** Закрытый каталог 13 согласованных владельцем пустых заготовок действует только для собственного дерева поставки. Все их production Python-файлы статически проверяются без импорта; разрешены только комментарии и строки документации. Код, синтаксические ошибки, недоступные/отсутствующие файлы и файловые ссылки оставляют видимый отказ; некорректный центральный каталог отказывает до импорта. Необъявленный пустой MODULE и сломанный настоящий модуль по-прежнему не проходят. Прямой load/readiness плана не становится успешным; планы не дают tools/services/ports/dependencies и не прибавляются к прошедшим module/corpus checks. Новые настоящие MODULE по-прежнему обнаруживаются автоматически. Исходный discovery-тест: **1 failed / 13 passed**; расширенные отрицательные и соседние проверки: **176 passed**, `release-preparation-module-plans-{red,green-final}-20261202.xml`. Независимое сравнение до/после сохранило все **34** реализованных владельца, **35** точных публичных JSON-схем, хеши всех **47** физических манифестов и причины nonplan disabled; теперь явно **13 planned / 0 discovery failures**, `release-preparation-module-plans-comparison-20261202.json`. Scoped quick с composition/contracts/tools: **1018 passed**, без errors/skips; layers/limits/contract/security PASS, одно limits warning, `native_complete=false`, `release-preparation-module-plans-quick-20261202.json`. Frozen manifests/goldens не менялись.

Свежий Windows-кандидат `release-preparation-module-plans-win-candidate-20261202/dist/godot_agent_server.exe` собран из planned-исходников: **30364784** байт, SHA256 `28d31d858a8cb868f7f85f8411302280cfef3f9f6a1a55d8de80d859c01f6f2f`; настоящий packaged MCP с preview-only — **1 passed**, `release-preparation-module-plans-candidate-green-20261202.xml`. Проверенный файл установлен в `python/dist/godot_agent_server.exe` с совпавшим SHA256; прежний файл сохранён вне проекта. Повторные проверки именно установленного EXE — **5 passed**: оба split-инструмента, MCP preview-only, updater apply/rollback и Godot/standalone startup с authenticated reads/cache/freshness; `release-preparation-module-plans-installed-green-20261202.xml`. Финальный scoped-отчёт после записи этих результатов — `release-preparation-module-plans-quick-final-20261202.json`. Linux-бинарник и полный Windows/Linux/release gate остаются открытыми.

Planned-серия с новым проверенным Windows EXE отправлена в `development`: `28a31f6cce37268509ad827a0017251701e86d00`; HEAD сверен с remote, финальный scoped quick PASS с теми же **1018** случаями и `native_complete=false`.

**Interpreter display приведён к прежним эталонам без изменения business observations.** Два исходных отказа воспроизведены отдельно: A1 `scene-none` отличается только формулировкой встроенного TypeError на None-membership, T1 `split-py-inventory` — только показом пустых AST list-fields. Тестовый helper отображает только точный встроенный TypeError с единственным известным аргументом в pinned-формулировке; остальные классы, аргументы, сообщения и обычные строки остаются прежними. AST клонируется перед отображением, исключаются только пустые list-fields; значения, порядок непустых аргументов, узлы и source positions сохраняются. Отрицательные проверки требуют различать реальные изменения AST/координат, не менять исходные узлы и не нормализовать другие ошибки или обычные данные. Прежние JSON, source pins, runtime и установленный EXE не менялись. Те же исходные тесты сначала **2 failed**, после весь A1/T1 с новой границей — **249 passed**; `release-preparation-reference-display-{red,green}-20261202.xml`. Scoped quick с соседними reference/write-security проверками — **282 passed**, без ошибок/пропусков; layers/limits/contract/security PASS, одно limits warning, `native_complete=false`, `release-preparation-reference-display-quick-20261202.json`.

Interpreter-display серия отправлена в `development`: `5c3ac9e12222133ff27c10ad255fb7152591e5bf`; HEAD сверен с remote.

**Lazy-binding guard следует действующему общему обработчику, а не прежнему имени метода.** Историческая проверка разрешала единственный lazy import только в `JudgeRead.judge`, хотя `judge` и `select` уже делегируют одному `_evaluate` под `_LOCK`. Разрешён ровно этот private scope; полный обход production-импортов и отсутствие aliases при создании headless-портов/агента сохранены. Дополнительная AST-граница требует единственного общего вызова у обоих публичных методов, правильного режима single/multiple и единственного импорта внутри блокировки. Мутации раннего/дублированного импорта, снятой блокировки и обхода общего обработчика должны отвергаться. До изменения прежней проверки — **1 failed / 14 passed**, после она, parser observations и соседние isolation/privacy-проверки — **131 passed**; `release-preparation-lazy-binding-{red,green}-20261202.xml`. Scoped quick — **131 passed**, без ошибок/пропусков; layers/limits/contract/security PASS, одно limits warning, `native_complete=false`. Итоговый отчёт после записи результатов — `release-preparation-lazy-binding-quick-final-20261202.json`. Runtime, установленный EXE и frozen fixtures не менялись; полный gate остаётся открытым.

Lazy-binding серия отправлена в `development`: `eac33fc6b52613215e3a76a78464851d29fd875f`; HEAD сверен с remote.

**Skip-report индекса проверяется с учётом возможностей filesystem-порта.** Ревизия `f5c3b4f` уже запрещает перечисление потомков policy-denied каталога через `list_entries`; тесты ошибочно требовали в отчёте имена файлов, которых этот обход не видел. Прежние ожидания не удалены: они исполняются на исходном files-only контракте. Для pruned-порта дополнительно проверяется отсутствие этих имён и одинаковый разрешённый индекс. Новые Disk/Memory сценарии на всех четырёх сочетаниях addon/self-edit разрешений отказывают при перечислении или чтении закрытого потомка, запрещают fallback на плоский walk, сохраняют отказанные каталоги закрытыми и требуют честный `skipped` для встреченного нечитаемого файла. Это не повод обходить policy ради отчёта; граница описана в [отклонениях](deviations.md). Исходные две проверки сначала **2 failed / 8 passed**, после расширенный index-набор и соседние path-security проверки — **27 passed**; `release-preparation-index-walk-contract-{red,green}-20261202.xml`. Scoped quick — **27 passed**, без ошибок/пропусков; layers/limits/contract/security PASS, одно limits warning, `native_complete=false`. Исходный CRLF существующего test-файла сохранён без изменения логического текста. Итоговый отчёт после записи результатов и проверки окончательных bytes — `release-preparation-index-walk-contract-quick-final-crlf-20261202.json`. Runtime, установленный EXE и frozen fixtures не менялись; полный gate остаётся открытым.

Index-contract серия отправлена в `development`: `784298bf624a6b1d64815f5caf44e10ddd861d42`; HEAD сверен с remote.

**CLI-контракт проверяется в связанном актуальном руководстве, а не в старом монолитном README.** Это следует ADR-0101: README сохраняет пользовательский фокус, а тест переходит по настоящим локальным ссылкам в `docs/clients.md`, карту документации и текущие условия приёмки. В clients восстановлены все восемь CLI-команд с одинаковыми явными project/state, отдельные approve/reject, digest-bound согласие, read-only chat, квитанция и конфликтный rollback. Устаревшие migration keywords не добавлены обратно в пользовательский README; исторические отчёты, byte/SHA pins и незавершённые native/provider проверки отделены от smoke-check. Те же три документальные проверки сначала **3 failed**, после вместе с соседними CLI-тестами — **20 passed**; `release-preparation-linked-clients-docs-{red,green}-20261202.xml`. Четыре дополнительных мутации отвергают отсутствующий state, разные project/state и потерю rollback-примера. Реальные отдельные CLI-процессы с Godot на временном проекте подтвердили health, список 35 инструментов, preview без записи, отказ без записи, точные bytes после approve и удаление созданного файла rollback; JSON-пример записан PowerShell как UTF-8 без BOM. Первый диагностический wrapper ошибочно ожидал ToolResult от health и остановился до плана; после учёта действительного health/status и текстового tools/list весь сценарий прошёл. Scoped quick с соседними подтверждениями и typed previews — **34 passed**, без ошибок/пропусков; layers/limits/contract/security PASS, одно limits warning, `native_complete=false`. Итоговый отчёт — `release-preparation-linked-clients-docs-quick-final-20261202.json`. Это не runtime-исправление и не полный gate; EXE и frozen fixtures неизменны.

CLI-guide серия отправлена в `development`: `14c5c8b6d3d82f2b5d60d251df1a8215f87e0081`; HEAD сверен с remote.

**Judge: исходная диагностика двух отказов восстановлена.** Защитный null-frame стирал исходную причину `broken-json`/`incomplete-ref`; у неполной передачи он также повышал score с 0 до 25. Возврат исходной диагностики разрешён только после preflight точными splitter/parser самого native judge: результат должен быть отсутствующим действием с текстовой ошибкой либо ровно пустым именем без дополнительных полей. Любой потенциально исполнимый объект, неоднозначность или исключение сохраняет защитный frame; обычные ответы/примеры и явные validation issues не меняются. Preflight выполняется под прежней блокировкой с отключённым сохранением parser samples. Исходные public-тесты, новые запреты вызова project-action обработчиков и настоящий старый EXE сначала дали **6 failed**; `release-preparation-judge-diagnostics-red-20261202.xml`. Промежуточная source-версия прошла **239** соседних проверок; после дополнительного fault injection, сначала **2 failed**, preflight использует именно native callables, а не повторный импорт parser. Усиленные границы и selection сначала дали **29 passed**, затем добавлены проверки пустого body и исключений обоих native callables. Старые JSON/pins и native `answer_judge.py` не менялись; packaged-регрессия требует весь прежний ответ и неизменность проекта. Два коротких foreground-прогона оборваны timeout и не считаются завершённой приёмкой. Первый scoped quick прошёл **8 unit / 74 corpus / 149 selected**, `release-preparation-judge-diagnostics-quick-20261202.json`; это ещё не приёмка нового EXE.

**MCP: обнаруженный native diagnostic больше не попадает в протокольный stdout.** Первый кандидат выявил ещё один реальный отказ: legacy `json_repair` печатал диагностическую строку в CP1251 между JSON-RPC кадрами. Проверка дала **36 passed / 1 failed / 1 warning**; первичные bytes сохранены отдельно в `judge-encoding-diagnostic-ygcaygh_`. Transport теперь сохраняет исходный protocol-target, перенаправляет startup/tool diagnostics в stderr и задаёт ему UTF-8, не отбрасывая сообщения. Новые границы проверяют default/injected streams, кодировку и восстановление stdout после RuntimeError/KeyboardInterrupt: сначала **5 failed**, затем вместе с channels/J1-boundary/local-security — **124 passed**, `release-preparation-mcp-stdout-{red,green}-20261202.xml`. Packaged-проверка строго декодирует оба потока из bytes, без replacement/ignore. Общий scoped quick на окончательных runtime-исходниках — **339 selected passed**, **8 unit / 74 corpus**, без errors/skips; layers/limits/contract/security PASS, одно limits warning, `native_complete=false`, `release-preparation-judge-mcp-diagnostics-quick-20261202.json`. Первый кандидат не устанавливался. Свежий v2-кандидат прошёл обе judge-регрессии и MCP preview-only (**3 passed**), `release-preparation-judge-diagnostics-candidate-v2-green-20261202.xml`; **30362899** байт, SHA256 `3ef44100837df26fd2679d1ae43992fe22ba03c4371ed37636d287c8e1b13a13`. Этот файл установлен с совпавшим SHA256 после проверки прежнего `28d31d85…`; прежний EXE сохранён вне проекта. Повторные проверки именно установленного файла — **7 passed**: две исходные judge-ошибки, оба split-инструмента, MCP preview-only, updater apply/rollback и Godot/standalone startup с authenticated reads/cache/freshness; `release-preparation-judge-mcp-diagnostics-installed-green-20261202.xml`. Финальный scoped-контроль после установки и записи результатов — `release-preparation-judge-mcp-diagnostics-quick-final-20261202.json`; полный native/release gate этим не заменяется.

Judge/MCP-серия отправлена в `development`: `a391f8b8772ad61a3b356d9d663c246658e0b4e3`; HEAD сверен с remote. Финальный scoped quick подтвердил **339 selected / 8 unit / 74 corpus**, без ошибок/пропусков; installed-проверки — **7 passed**. Это не полный gate.

**Версия следующего кандидата — 0.10.1.** Official GitHub API подтвердил уже опубликованный `v0.10.0` и существующий тег; они не перезаписываются. Перед выбором patch-версии отдельно проверено отсутствие `v0.10.1` release/tag. Меняется только версия аддона и подготовлены [заметки кандидата](release-notes-v0.10.1.md), без обещания полной приёмки. Windows EXE остаётся проверенным `3ef44100…`: сборщик не включает `plugin.cfg`, а runtime Python/GDScript/contracts/cache с последней сборки не менялись. Проверки полной версии выполняются заново после фиксации метаданных; Linux-бинарник ещё требуется синхронизировать.

Метаданные 0.10.1 проверены: `plugin.cfg` отличается ровно заменой версии с сохранением прежних bytes/переводов строк; локальные ссылки заметок/руководства существуют. Scoped quick по contracts/tooling/package/download/CLI docs — **958 passed**, без errors/skips; layers/limits/contract/security PASS, одно limits warning, `native_complete=false`, `release-preparation-0.10.1-metadata-quick-20261202.json`. Runtime/frozen fixtures/установленный EXE не менялись. Финальный контроль после записи результата — `release-preparation-0.10.1-metadata-quick-final-20261202.json`.

**Полные проверки кандидата на `0b78e2f` завершены неуспешно.** Локальный `full --phase offline`: static/module/corpus прошли, общий набор содержит **10038** случаев и три обязательных symlink skip (WinError 1314), `native_complete=false`. [Native CI 46961818086](https://github.com/zzzlichzzz/Godot_agent/actions/runs/46961818086) завершился отказом на обеих ОС. Windows: security сообщает шесть нарушений, byte-sensitive корпуса видят LF→CRLF, offline pytest завершился INTERNALERROR, вывод native pytest оборвался на UnicodeEncodeError. Linux: первоначальные 19 native identities, archive/install/rollback и Mint прошли, но последующий complete full не прошёл collection/corpus и семь native случаев. Linux server artifact не опубликован этим неуспешным gate и не установлен локально. Доказательства: `native-evidence-46961818086-gj10vi8s`, локальный `release-preparation-0.10.1-full-offline-0b78e2f-20261202.{json,txt}` в корне результатов. Это не полный допуск; preliminary Windows ZIP остаётся неприёмочным кандидатом.

**Checkout/console/link-серия проверена отдельно.** Новые воспроизводители сначала дали **8 failed / 21 passed**: autocrlf меняет захваченные bytes, CP1251 обрывает вывод pytest до verdict, на POSIX отсутствует Windows stat-константа. `.gitattributes` теперь запрещает text-conversion по умолчанию, сохраняя прежнее узкое LF-правило Linux setup; исторические файлы не нормализованы и pins не обновлены. Только console display экранирует непредставимые символы; UTF-8 child output/JUnit и fail/needs_live-вердикты сохранены. Junction helper сравнивает настоящий tag, не принимает отсутствие поля за junction и не подавляет metadata errors. Тот же набор и static guards: scoped `quick` **29 passed**, без ошибок/пропусков, `native_complete=false`; `release-0.10.1-checkout-console-links-quick-20261202.json`. Полный disposable checkout прежнего `0b78e2f` с явно заданным autocrlf=true отдельно воспроизвёл шесть audit-отказов (release urllib, split listener/subprocess, три updater OS-вызова), `release-audit-checkout-iimt3cg_/diagnostic.json`; это не доказательство фактической конфигурации CI. Runtime, EXE и frozen goldens этой серией не менялись.

Checkout/console/link-серия отправлена в `development`: `94a531d477fb047b8cb14be8038a8e6eb7a24b21`, HEAD сверен с remote. Финальный tooling/reference-link `quick` — **221 passed**, без ошибок/пропусков; `release-0.10.1-checkout-console-links-quick-final-20261203.json`. В отдельном полном checkout с autocrlf=true все **6567** tracked files совпали с Git blob bytes; audit с явным UTF-8 IO прошёл. Fresh collection больше не останавливается на source revision, но выявляет отсутствующий захваченный fixture input; это не полный успех collection.

**Переносимость тестовых проектов и настоящих directory links проверена отдельно.** Guard replay больше не импортирует `_winapi` на POSIX: общий helper создаёт настоящий Windows junction либо POSIX directory symlink, удаляет только проверенную ссылку и сохраняет оба target tree при retarget. Исходные **72** guard-проверки, frozen observations и отказ при metadata errors сохранены. Новые воспроизводители сначала дали **2 failed / 7 passed**. Bridge/locale/UID-policy probes теперь получают изолированный project/environment вместо вывода игрового корня из глубины checkout. Первый scoped прогон дал **556 passed / 4 failed**: недоступный Godot в freshness-проверке и отсутствие import/class cache у свежих проектов. Общий import-helper подготавливает реальные ресурсы без включения плагина и восстанавливает точные settings bytes в `finally`; handshake/schema, broken-script, no-client, locale/theme/site и fail-closed policy assertions не ослаблены. С явным Godot 4.6.3 focused native/reference/freshness набор прошёл; окончательный `quick --module context.ask` плюс context/project/reference-link и изменённые native fixtures — **104 unit / 213 corpus / 561 selected passed**, без ошибок/пропусков; layers/limits/contract/security PASS, одно прежнее limits warning, `native_complete=false`. Отчёт: `release-0.10.1-portable-fixtures-quick-final-20261203.json`. Это Windows-проверка исправленного harness, не повторный полный Linux gate. Runtime, установленный EXE и frozen inputs/expectations этой серией не менялись.

**Входы, которые Git не переносит, восстановлены проверяемым harness.** Новый `tools/checkout_fixtures.py` содержит ровно четыре прежних byte/hash пары (`scene_deps/project/025-skip_git/.git/other.gd` и `split_gd/skip_dirs/{.git,.venv,__pycache__}/ref.gd`) и две исходные пустые директории (`split_gd_plan/existing_module_dir/editor/part_one.gd`, `split_py/plan_occupied-directory/part.py`). Подготовка выполняется до pytest collection и standalone corpus replay; перед созданием всех отсутствующих inputs проверяет весь набор, отказывает при конфликте bytes/type/topology и реальных links, ничего существующего не перезаписывает. Verification явно включает ignored bytes/topology в before/after source identity; fingerprint сам ничего не восстанавливает и обнаруживает удаление/порчу во время gate. Исходные frozen manifests, bytes/hash, полнота фактов и split-refusal assertions сохранены. Новые регрессии сначала дали **10 failed**; отдельный direct-CLI reproducer выявил package import без PYTHONPATH и исправлен sibling import. В полном изолированном checkout `f142667` с autocrlf=true и явным Godot 4.6.3 все шесть inputs сначала отсутствовали: collection — exit 3, split-GDScript **101/102** (отказ потерян в `140-existing_module_dir`), split-Python **106/107** (`078-plan-occupied-directory`). После overlay той же серии collection и fact/regression набор прошли, standalone корпуса совпали **102/102** и **107/107**, все четыре SHA256 сохранены. Доказательства: `fixture-transport-fresh-e06ihmjc/diagnostic.json`, команды, overlay hashes и UTF-8 outputs рядом. Это подтверждённая fresh-checkout причинность на Windows, не новый полный Linux gate.

Расширенный transport `quick` сначала дал **683 passed / 2 failed** во вложенном synthetic pytest: child был привязан к настоящему checkout, а короткий traceback указывал на исчезающий общий temp path. Отдельный rootpath assertion воспроизвёл неправильный корень (**2 failed**); только этот test теперь задаёт `gate.ROOT=tmp_path` и сохраняет реальный child pytest, внешние `PYTEST_ADDOPTS`, ok/needs_live/fail и rootpath assertions. Production `run_tests.py`, строгий nonempty/no-skip JUnit и verdict handling не менялись. Focused transport/verdict/profile набор — **50 passed**. Окончательный расширенный `quick --module editing.split_gd --module editing.split_py` плюс весь tooling, scene-deps facts и split scan/plan/apply — **625/596 unit, 102/107 corpus, 685 selected passed**, без ошибок/пропусков; layers/limits/contract/security PASS, одно прежнее limits warning, `native_complete=false`. Отчёт: `release-0.10.1-checkout-fixture-transport-quick-final-20261203.json`. Runtime, установленный EXE и frozen inputs/expectations не менялись; historical preliminary ZIP не включает последующие harness-серии и не принят к релизу.

**Ложное завершение Studio draft probe воспроизведено и исправлено в тесте.** Сайт модели здесь не используется: Chrome получает локальный документ, внешний трафик закрыт proxy. Счётчик успешных ответов принимал более ранний acknowledgement за подтверждение нового текста; следующий ввод успевал вытеснить ещё не доставленный edit. Дополнительный сценарий с предыдущим acknowledgement сначала дал **1 failed / 1 passed**, воспроизведя потерю отдельного `final` запроса из Linux-лога. Probe теперь ждёт подтверждения именно текущего текста и отсутствия его inflight-запроса, а не общего числа ответов. Прежние точная последовательность пяти HTTP попыток, итоговый текст, запрет send и защита другой вкладки сохранены. Scoped `quick` всех четырёх Studio native/browser файлов — **5 passed**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-studio-ack-quick-20261203.json`. Runtime/EXE/frozen inputs не менялись. Владелец сообщил о региональной недоступности настоящего Studio; этот offline успех не означает реальную provider-приёмку.

**Restart-fixture теперь поставляет обязательную Linux-точку входа.** Только disposable проект получает executable `python/dist/godot_agent_server` с LF shebang и mode 0755; он запускает тот же fixture-server через acceptance Python из PATH. Вызов этого fixture как updater явно отвергается до открытия listener. Новые регрессии сначала дали **3 failed** (отсутствующая установка и ошибочный запуск listener для updater); промежуточный quick выявил CRLF в генерируемом script (**2 failed / 2 passed**), поэтому генератор пишет точные LF bytes. Финальный scoped `quick` — **4 passed**, без ошибок/пропусков, static guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-restart-fixture-quick-final-20261203.json`. Реальный Windows editor сохранил slow-health/disconnect/reopen, draft/send-state, ровно один open на поколение и запрет resend. Runtime, EXE и frozen inputs не менялись; Linux-exec путь ещё требует native Linux проверки, Windows unit-проверка установки не подменяет её.

**Windows sharing capture имеет явную нативную область по ADR-0106.** Единственный `history-023-busy-real-Windows-file`, захваченный с настоящим non-sharing Windows handle, теперь перечислен среди Windows-only identities: он остаётся обязательным в Windows full/release и не выдаётся за POSIX-семантику. Его input/expected bytes, pins, `_winapi`-реализация и assertions не менялись. Вместо эмуляции блокировки добавлен обязательный на обеих ОС тест настоящего открытого reader: Windows должен отказать в replace и сохранить журнал, POSIX — заменить pathname, оставив старые bytes доступными открытому reader; обе ветки проверяют foreign tmp и уборку owned tmp. Scope-регрессия сначала дала **1 failed**; затем scoped `quick` всего tooling/engine-cache — **499 passed**, без ошибок/пропусков, static guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-platform-history-quick-20261203.json`. Это Windows GREEN; POSIX-ветка и весь Linux набор ещё должны выполниться в native CI. Папка/корпус целиком не исключаются, остальные history identities и новая реальная IO-проверка не deselect-ятся ни на одной ОС. Runtime/EXE/frozen facts не менялись.

**Полный контроль `755a7b0` отменён, а не принят.** Для `755a7b07e45a6c2a1792305c125f192aa09860f7` был принят ручной dispatch `full` обоих native gate; receipt `release-preparation-full-native-755a7b07e45a-20261202.json`. Имя receipt историческое, время запроса внутри него: `2026-12-02T22:23:06Z`. [Run 46984400616](https://github.com/zzzlichzzz/Godot_agent/actions/runs/46984400616) завершился `cancelled` на обеих ОС; aggregate — failure. Это не выполненный полный gate и не проверка следующих source-правок. Digest-verified частичные evidence/logs сохранены в `native-evidence-46984400616-md911ccc`. До отмены Linux split-корпуса уже совпали 102/102 и 107/107, но context показал 100 byte-comparison различий в log snapshots, file-refactor завершился exit 1, resource-case и syntax-display ещё воспроизводили прежние отказы. Полные отчёты не были созданы; частичные результаты не заменяют новый стабильный full.

**Python syntax diagnostics сохраняют resource identity независимо от ОС.** Детерминированный regression подставляет оба настоящих варианта host display: basename и полный URI. Исходный код дал RED для basename; теперь `SyntaxError` форматируется по его исходным `msg/filename/lineno`, а compilation-only и общий exception fallback сохранены. Frozen messages и входы не менялись. Scoped `quick --module verification.check`: **190 unit / 75 corpus / 138 selected passed**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-syntax-resource-identity-quick-20261203.json`. Проверка установленного сервера дополнена полным nested `res://` диагнозом через HTTP и MCP. Windows-кандидат пересобран: **30367316 bytes**, SHA256 `2f1ed7c07eb088a6f86e90ad1a049152990abf083ddc8ce21b17f53dacf5f77a`. Первый packaged subset дал **6 passed / 1 skipped**, строгий verdict — **needs_live/fail**, не PASS: zero-argument launch требует порт 5000, занятый сервером другого рабочего проекта. Чужой процесс не останавливался. Повторный MCP preview/verify с явным Godot прошёл; попытки без Godot были environment failures, не продуктовым regression. Проверенный кандидат установлен с предварительным journal/backup и точным SHA256-сравнением; installed-file verification выполняется отдельно. Linux-поведение и zero-argument path остаются обязательными в следующих native gates.

Installed-file `quick --module verification.check` с source/integration/contract и настоящим MCP preview/verify — **190 unit / 75 corpus / 139 selected passed**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-syntax-installed-quick-20261203.json`. Проверялся именно `python/dist/godot_agent_server.exe`; zero-argument тест не объявляется выполненным этим subset. Journal/backup: `release-0.10.1-syntax-identity-build-20261203/installation.json`.

**Файловое предусловие Windows resource capture перенесено явно, не в продукт.** По [ADR-0108](adr/0108-native-capture-file-identities.md) только фиксированный `expanded-resource2` получает в disposable проекте настоящий contained alias `data.TRES` → `data.tres`; на Windows проверяется уже существующая same-file identity, POSIX должен создать реальную относительную ссылку. Исходный fixture/capture/manifest не меняются, весь ответ по-прежнему сравнивается точно после вызова production entrypoint/ports, отсутствие записи проверяется после подготовки. Конфликт identity, изменившаяся provenance и отсутствующий target отказывают без перезаписи; клиент без adapter отдельно обязан сохранить нативную case-sensitive POSIX семантику. Начальный focused RED — **2 failed / 1 passed**. Scoped `quick --module editing.resource_ops` с integration/contracts/write corpus и tooling — **511 unit / 271 corpus / 529 selected passed**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-resource-capture-identity-quick-20261203.json`. Это Windows GREEN; реальный POSIX alias и повтор исходного Linux case ещё требуют native gate. Runtime/EXE/frozen observations не менялись, ни один case не исключён.

**Отмена full обычным push устранена отдельно от продуктовых проверок.** Workflow использовал один concurrency group для push quick и ручного native full; новая отправка development отменяла продолжающуюся приёмку. Group теперь включает event name: следующий push не отменяет workflow_dispatch, но повтор одного типа всё ещё отменяет устаревший запуск. Regression сначала дал RED. В selfcheck тот же набор обнаружил потерю traceback и ложный `ok` при ненулевом child exit: теперь failure сохраняет ограниченный diagnostic tail и не принимает противоречивый success. Начальный RED — **4 failed**; scoped tooling `quick` — **236 passed**, без ошибок/пропусков, static guards PASS, `native_complete=false`, `release-0.10.1-native-queue-diagnostics-quick-20261203.json`. Push quick дополнен существующей настоящей file-refactor integration для воспроизведения Linux raw-byte/inverse отказа с case-labelled traceback, без сборки Linux server и без изменения oracle/assertions. Runtime/EXE/frozen facts не меняются.

Финальный расширенный tooling/file-refactor `quick` — **295 passed**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-native-queue-diagnostics-quick-final-20261203.json`. Это локальный Windows GREEN; Linux воспроизводитель ещё должен выполнить push CI.

**Linux file-refactor теперь воспроизведён по именам случаев.** Push run `46990758077` для `145e3aca` дал **3 failed / 292 passed**: `q2-parent-prepare`, `q2-directory-prepare` и `q6-native-uppercase-addons`. В первых двух verifier безусловно приписывал POSIX Windows-эффект D9: перенос регистра общего родительского каталога вместе с невыбранным `.godot/cache.bin`. Теперь дополнительный эффект зависит от настоящей same-directory identity, снятой **до apply**; file steps и их raw bytes по-прежнему берутся из frozen capture, полный эффект и точный inverse сравниваются без послаблений. Последний случай терял захваченную same-file identity `ADDONS/foreign/a.bin`/`addons/foreign/a.bin`; ограниченный adapter по уточнённому ADR-0108 восстанавливает настоящий regular-file hard link только в disposable fixture. Provenance/input проверяются; missing/changed target, foreign identity и настоящий linked parent отказывают. Ответ всё ещё обязан быть прежним policy denial без эффектов. Ни один из 52 случаев не исключён; runtime, EXE и frozen facts не менялись.

Новые focused regressions сначала дали **4 failed**. Первый расширенный quick не принят: unit завершился с code 1, corpus **52/52** и selected **303 passed**; исходный unit traceback был потерян старой обработкой JSON fail. Два прямых повтора unit дали **132 passed** каждый; причина того единичного отказа не установлена и не объявляется исправленной. Отдельный deterministic diagnostic RED (**2 failed**) показал, что объявленный JSON fail тоже должен сохранять bounded child traceback; теперь он сохраняется без изменения verdict. Финальный `quick --module editing.file_refactor` с tooling/integration: **132 unit / 52 corpus / 305 selected PASS**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`. Отчёт `release-0.10.1-file-refactor-identity-quick-final-20261203.json`. Это локальный Windows результат; тот же Linux CI воспроизводитель ещё обязателен.

После документации отдельный quick дал **1 failed / 74 passed**: `q1-reference-missing-prepare` завершил byte/assertion проверки, но удаление owned temporary tree завершилось Windows `WinError 145`; сразу после отказа оставшийся `project` был пуст. Это не доказывает причину прежнего unit отказа. Новый cleanup regression сначала дал **6 failed**; теперь только cleanup трёх owned C22/C23/C25 trees повторяется для Windows delete-pending ошибок 32/145, не более шести попыток (суммарная задержка 1,55 с). Assertions не повторяются, persistent и любые другие ошибки не скрываются, пользовательские проекты не затрагиваются. Расширенный повтор с обоими модулями: **132/511 unit, 52/271 corpus, 593 selected PASS**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-corpus-identities-cleanup-quick-20261203.json`.

Linux подтвердил те же три file-refactor случая на commit `e81e013ad8a3daaef2ff66dbfda1738980ddbfe1`: push run `46994534571` завершён `success`, **311 passed**, без ошибок/пропусков. Это scoped native RED→GREEN, а не full: полные jobs при push намеренно не запускаются. Evidence: `C:\Users\Lich\AppData\Local\Temp\opencode\push-file-refactor-46994534571-mo_qqdq7\diagnostic.json`; локальный SHA256 загруженного лога `68aaef8dbdf350a22a34f2b2e5c8c9f4649633f31ee8d2b647fb92a2f008ba46` не объявляется официальным digest артефакта.

Context log расхождения установлены отдельно: native writer добавляет `os.path.abspath(project_root)` и пишет UTF-8 через host text newline. Исходный `librarian.py` побайтно совпадает с corrected-native pin (97 676 байт, SHA256 `340b5dd2be96ebc4fd2e920889b275f66d9f70e4e1284bc11676db6a96551ad9`). Независимый AST/IO-model эксперимент с этим writer для обоих dialect и project/fallback корней прошёл; evidence: `C:\Users\Lich\AppData\Local\Temp\opencode\context-native-wire-jwsci6xz\diagnostic.json`. Это не запуск native Linux.

[ADR-0109](adr/0109-reference-log-wire-dialects.md) разрешает обратимый перенос только root/newline в четырёх известных addon/history log paths и явном fallback. Payload, JSON whitespace/order и rotation prefix сохраняются побайтно; неожиданные root/newline/JSON/prefix дают отказ. Project snapshots не используют adapter, в том числе для одноимённого файла. Independent original-writer assertions, оба dialect, обратимость, сохранение payload и raw project lookalike сначала дали **13 failed / 1 passed**, затем **14 passed**. Расширенный `quick --module context.ask`: **104 unit / 213 corpus / 491 selected PASS**, без ошибок/пропусков; все 141 catalog cases и 72 guard checks сохранены, static guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-context-log-wire-quick-20261203.json`. Runtime, установленный EXE, frozen observations и pins не менялись.

**Полный gate на `70a614e` завершён, а не ожидается.** Run `46996008002` дал failure на обеих ОС. Windows: все module/corpus checks PASS, complete native/live **111 passed**, без ошибок/пропусков; complete offline **50 failed / 10063 passed**. Linux: complete offline **418 failed / 9672 passed / 17 errors**, шесть ранее объявленных platform deselections; native/live **2 failed / 111 passed**. Два native отказа — Linux owned-browser и owned-tab recovery. Evidence/index: `C:\Users\Lich\AppData\Local\Temp\opencode\native-evidence-46996008002-bouoxcbo\failure-index.json`; оба evidence ZIP проверены по официальным GitHub digest, executable из них не извлекался и не устанавливался. Принятого Linux binary нет. Resource/syntax corpus прошли; новый context отказ включает уже index root/order и guards, а не только исправленный log wire. Ни эти результаты, ни scoped исправления ниже не являются release acceptance.

**Дополнен перенос пропущенных frozen inputs, без изменения эталонов.** Ещё пять inputs paths-preview/split-Python отсутствовали в Git из-за `.git`, `.venv` и `__pycache__`. Helper теперь содержит девять точных byte/hash pairs и прежние два обязательных пустых каталога; полный preflight, запрет links/conflicting bytes и fingerprint сохранены. Независимый manifest regression и прежние negative tests сначала дали **5 failed / 9 passed**. Read-only audit разрешил 1367 inputs из 16 top-level manifest input fields без unresolved entries: все девять неотслеживаемых файлов совпадают с frozen pins. Это оговорённая область inventory, не обещание покрытия любого возможного record schema. Report: `release-0.10.1-frozen-manifest-input-inventory-20261203.json`.

Свежий изолированный checkout `70a614e` с `core.autocrlf=true` подтвердил тот же воспроизводитель: **47 failed / 6 passed** до overlay двух transport файлов, затем **53 passed**; остальные 105 случаев четырёх файлов не входили в эту целевую выборку. Все девять восстановленных SHA256 точны, transport regressions PASS. Evidence: `C:\Users\Lich\AppData\Local\Temp\opencode\fixture-complete-fresh-8nfhmhd_\diagnostic.json`. Предыдущая более широкая fresh-checkout попытка на всех 158 случаях остановлена 600-секундным timeout до overlay; её причина не установлена, успешной она не считается (`fixture-complete-fresh-31uy325g/diagnostic.json`). Это не отменяет отдельный полный локальный scoped прогон ниже и не доказывает полный fresh-checkout gate.

**Историческая source reconstruction сохранена отдельно.** Новые resource-capture regression tests расширили текущий `test_resource_ops.py`, нарушив проверку старого D130 endpoint. Реальный frozen pin и четыре новых reconstruction/drift tests дали **5 failed**. Теперь explicit reverse удаляет только два проверенных imports и добавленный test block, проверяя SHA256/size обоих endpoints; старые D130/D81 hashes, reverse facts и assertions не менялись. Непроверенные изменения старого либо нового текста по-прежнему дают отказ, новые regression tests исполняются обычным набором. Расширенный `quick` с обоими editing модулями, tooling, paths/panel/split provenance, resource integration и исходными follow-up pins — **58/596 unit, 25/107 corpus, 697 selected PASS**, без ошибок/пропусков; static guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-frozen-inputs-and-source-proofs-quick-20261203.json`. Runtime, установленный EXE и frozen inputs/observations не менялись.

**Public ask: реальные native newline и directory links.** Шесть Linux public cases из полного failure index требовали Windows CRLF либо прямо импортировали `_winapi`. Теперь общий assertion требует строго native newline текущей ОС (CRLF на Windows, LF на POSIX), точное число строк и отсутствие чужого/смешанного dialect. Независимые тесты исполняют pinned исходный writer в обеих явных IO-моделях и отвергают чужой, смешанный, отсутствующий terminator и лишние строки. Два security probes используют уже проверенный creator настоящих Windows junction/POSIX directory symlink; denial, no-log, неизменность внешнего дерева и восстановление override по-прежнему обязательны. Frozen observations и runtime не менялись. Новый локальный regression RED — **14 failed / 32 passed**; expanded `quick --module context.ask` с context/tooling — **104 unit / 213 corpus / 508 selected PASS**, без ошибок/пропусков, static guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-public-ask-native-io-quick-20261203.json`. Push quick теперь исполняет эти шесть действительных public случаев и wire regressions на Linux без сборки сервера; Windows GREEN и моделирование POSIX пока не являются их native Linux GREEN.

**Default ask пока не воспроизведён.** Сборка всего offline набора с единственным выбранным default-composition тестом — **1 passed**, без skips/errors (`release-0.10.1-default-ask-full-collection-20261203.xml`). Порядок assistant → code-intel → public ask — **199 passed**, без skips/errors (`release-0.10.1-default-ask-module-prefix-20261203.xml`). Эти результаты не объясняют отсутствие FRAGMENTS в полном CI; runtime ради неповторившегося симптома не изменён.

**Windows browser IO model на native hosts.** Все 17 Linux setup errors `test_browser_runtime_owner.py` возникали в общем fake fixture до probes: POSIX stdlib не предоставляет `SO_EXCLUSIVEADDRUSE`; далее тот же Windows facade требует `STARTUPINFO`. Fixture теперь передаёт facade явные локальные socket/process модели Windows ABI, не подменяя глобальные stdlib `socket.socket`, `socket.create_connection` и `subprocess.Popen`. Константы 65535/-5/1 сверены с настоящим Windows Python 3.11; собственный fake process, exclusive probe, attach/owner и cleanup assertions сохранены. Новые проверки независимо убирают Windows metadata из входных namespaces и требуют исходные launch/probe свойства, отсутствие глобальной подмены и наличие всех browser-owner/facade/guard потребителей в Linux push quick. Детерминированный RED — **5 failed**; scoped tooling/browser/follow-up-pin `quick` — **322 PASS**, без ошибок/пропусков, static guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-browser-fixture-native-hosts-quick-20261203.json`. Runtime, EXE, native Linux launcher и frozen observations не менялись; Windows моделирование не заменяет native Linux подтверждение и не исправляет два настоящих native browser отказа.

**Native Linux scoped подтверждение.** Push run `47009479372` на `ff92fd283597274a1532d02b3e050e1359185546` завершился успешно: **412 PASS**, включая public IO/link и browser-model потребителей. Full jobs пропущены самим push-профилем; это не full gate. Evidence: `push-browser-public-47009479372-nbnxtnpu/diagnostic.json` в approved Temp, SHA256 лога `6e714df4ecec07434f23db3a39301e6e1a08db77cd61ee6b8ecf2727836f939c` — локальный digest, не официальный artifact digest.

**Единая идентичность разделителей Godot (ADR-0110).** POSIX-модель настоящих guard primitives воспроизвела **6 failed / 6 passed**: backslash traversal, history alias и канонический путь расходились с Windows; forward-slash controls проходили. В обоих primitives теперь `\\` заменяется на `/` до realpath/containment/history checks. Реальные ссылки и write funnel не менялись. Новая проверка также использует настоящую ФС хоста, а push выполняет исходные `guard-14/15/17`. Полный исторический endpoint восстанавливается проверенным обращением ровно двух замен: прежние 102471 bytes/SHA256 и все 1960 CRLF сохранены в прежней provenance-проверке, а не перепинены. Source-transition RED — **4 failed**; focused GREEN — **26 PASS**. Первый расширенный quick не принят: **841 PASS / 1 provenance failure**, плюс source-stability failure из-за редактирования packaged test во время прогона. После исправления реконструкции и восстановления двух CRLF итоговый стабильный quick — **104/132 unit, 213/52 corpus, 846 selected PASS**, без ошибок/пропусков. Report: `release-0.10.1-project-separator-identity-quick-final-20261203.json`.

**Собранный и установленный Windows separator candidate.** Промежуточная сборка до восстановления CRLF не устанавливалась. Final candidate собран заново в `release-0.10.1-project-separators-final-build-20261203`: **30366865 bytes**, SHA256 `633915d75f9b49ff29efa4abd0eb13b2874bd2ac3874261449c6ed2022890459`. Первые packaged проверки дали 5 PASS/1 ошибку тестового envelope (`KeyError: error`), не отказ product read; assertion исправлен на существующий flat `kind`. Final packaged quick — **6 PASS**. Перед установкой проверены старый/новый SHA, записан внешний journal и сохранён backup; замена атомарная, post-copy SHA совпал. Проверка именно установленного файла — **38 unit / 35 corpus / 32 selected PASS**, включая настоящий MCP canonical backslash read, отказ выхода, нераскрытие/сохранение внешнего sentinel, неизменность проекта, update/rollback, judge и split. Report: `release-0.10.1-project-separators-installed-quick-20261203.json`. Все итоговые quick имеют static guards PASS, одно прежнее limits warning и `native_complete=false`; это не Linux/full/release acceptance. CRLF-aware diff проверяется с `cr-at-eol`, не нормализацией исторического исходника.

**Chrome-autodetect capture без настоящего native запуска.** Saved Linux stderr показывает реальный Chrome PID 14788 с DevTools на 9222 в тесте «Chrome отсутствует»; при неожиданном успехе cleanup не было. Это возможный источник двух последующих native отказов, но выживание именно того PID до native-фазы не доказано. Оба Windows-oriented capture теперь получают локальные `sys` inputs Windows только в gateway/chrome-paths modules, без изменения общего `sys.platform`. Module fixture запрещает настоящий Linux factory/package-path вызов даже при будущей регрессии; все исходные startup/chat/503/готовность/attach assertions сохранены. Две новые проверки подают Linux inputs и требуют отсутствия Linux вызовов и неизменности общего platform/input namespaces; третий регрессионный тест требует весь файл в push quick. RED — **3 failed**. Независимый внешний trapped reproducer: два исходных теста RED в `chrome-capture-isolation-1ucf_43r/diagnostic.json`, тот же script с `--expect-pass` GREEN без единого trap в `chrome-capture-isolation-_3n51awf/diagnostic.json`. Точная обновлённая push selection (16 targets) без обоих Godot env — **445 PASS**, без ошибок/пропусков, static guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-chrome-capture-isolation-quick-20261203.json`. Runtime, установленный EXE и frozen observations не менялись этой серией; это Windows-модель, а не native Linux browser acceptance.

**Native Linux separator/Chrome scoped GREEN.** Push run `47015327118` на `cbcf8e8ecbfaf08ad16504e68ce9a7f8a9310a14` завершён success: **445 PASS**, без ошибок/пропусков, включая исходные backslash guards и Chrome capture. Evidence: `push-separators-chrome-cbcf8e8-yectxh31/diagnostic.json`; log SHA256 `7afd69d7eeab564f3a168af6ec38a990aa3e2ef1c6db4ca4910bc03805879863` — локальный digest, не официальный artifact digest. Полные native jobs пропущены по push design; принятого Linux binary этот run не даёт.

**Входной порядок и root захваченного context index (ADR-0111).** Нативный `ml_project_index.py` по-прежнему совпадает с прежним SHA256/65753-byte endpoint. Независимый AST-тест его настоящего `_build_index_locked` доказывает сохранение входного порядка и MAX_FILES-отбора. Только reference scope получает явный casefold/name порядок входного перечисления capture fixture: через локальную os-view, до отбора/чтения/парсинга, без сортировки готовых результатов. Настоящий walk/pruning, поздний forbidden-read tracing, файлы/ссылки/policy и global stdlib сохранены. Только два известных storage-index файла и два stale-index guard observations переносят проверенное поле root disposable project; остальные bytes/JSON spacing/payload/entry order сохраняются. Обычные project snapshots остаются raw. RED — **12 failed / 2 passed**; независимые raw/order controls проходили. Первый интеграционный запуск остановился на indentation error в добавленной harness-строке, не засчитан; исправлен до итоговой проверки. Focused corpus/helper GREEN — **227 PASS**. Дополнительный workflow RED — **1 failed / 17 passed**; push теперь выбирает все 141 catalog и 72 guards вместо только трёх guards, плюс 18 независимых model/wire/negative regressions. Прежняя проверка separator coverage принимает этот полный superset, ни один guard не исключён. Итоговый stable quick `context.ask` — **104 unit / 213 corpus / 550 selected PASS**, без ошибок/пропусков, static guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-context-index-inputs-quick-20261203.json`. Runtime, установленный EXE, исходные observations и source pins не менялись; модель Windows-входов не является native Linux acceptance.

**Default ask — дополнительный отрицательный диагностический результат.** Полная offline collection плюс исполнение только исходного assistant/code-intel/ask prefix: **199 PASS**, ещё 9990 собранных тестов deselected только для диагностики. Report: `release-0.10.1-default-ask-collected-prefix-20261203.xml`. Это не full gate и не воспроизведение/исправление исторического отсутствия FRAGMENTS; причина остаётся неизвестной.

**Context-index Linux: локальный GREEN не принят за native GREEN.** Push `47017960298` на `82d353a1a6c93926dad70532e6774ec9995b8ac4` — **2 failed / 671 passed**. Все 72 guards, в том числе прежние stale-index mismatches, и root/order index comparisons прошли. Остались ровно catalog `119-policy-path` (Windows-drive absolute syntax принят POSIX guard как относительное имя) и `138-edge` (root metadata в grep-call trace, не index payload). Evidence: `push-context-index-82d353a-hhru4n70/diagnostic.json`, log SHA256 `178c8e124f8c2c8a15ec248d3292bf57b32c7ecc7abab2241d0a3c48b6ea4a7b` — локальный digest. Полные jobs не выполнялись; это не full/release acceptance. Windows post-documentation exact push selection без Godot env дала **673 PASS**.

**D13 sync: pre-apply identity вместо предположения по ID.** Независимый frozen `sync-leaf-case` хранит только физическое `src/A.gd`; Windows старое `src/a.gd` — тот же файл, на POSIX оно отсутствует. Старый adapter и projection нового internal completed-поля ошибочно всегда ожидали Windows alias. Frozen native bytes/results не менялись. Alias proof теперь снимается до sync через physical writer, не из его результата; отдельный fact передаётся expectation projection с обязательной строгой bool-проверкой. При shared alias по-прежнему запрещены anchor receipts, а без него обязателен настоящий move receipt. В обеих ветках сохраняются полные raw-effect и exact inverse names/bytes assertions; ничего не исключается из 52-case corpus. Helper RED — **5 failed**; затем projection RED — **3 failed / 5 passed**. Новые проверки охватывают обе identity ветки, настоящий host filesystem, metadata errors, отказ без proof и факт его фиксации до реального entrypoint. Focused GREEN — **91 PASS**. Stable quick — **132 unit / 52 corpus / 349 selected PASS**, без ошибок/пропусков, guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-sync-preapply-identity-quick-20261203.json`. Runtime, установленный EXE и frozen observations не менялись; native Linux подтверждение ещё обязательно.

**Scoped Linux подтверждение D13.** Push `47019945179` на `25bb6e7f5ddcbb24dd6217b93cfd972ffa028b51` завершён **2 failed / 683 passed**: выбранные sync/native-effects/exact-inverse проверки прошли, остались только context `119-policy-path` и `138-edge`. Full jobs пропущены по устройству push-профиля, это не полный native допуск. Evidence: `C:\Users\Lich\AppData\Local\Temp\opencode\push-sync-25bb6e7-zc4_f0gn\diagnostic.json`; digest лога локальный, не official artifact digest.

**Foreign drive и trace root.** Для POSIX оба project identity primitive ошибочно принимали `C:/…`, `C:\…`, `res://C:/…` и drive-relative форму как относительный путь. Независимая dialect-модель дала **8 failed / 1 passed**, включая неизменённый Windows absolute-path control. Исправлены ровно два guard перед физическим resolve: legacy сохраняет `ValueError`, canonical — `_PathOutsideError`; настоящие Windows absolute пути по-прежнему проходят обычный containment. Сохранены все CRLF и старые source pins через полностью проверяемый четырёхстрочный inverse; его RED — **2 missing-helper failures**, combined security/provenance/follow-up GREEN — **37 PASS**. В `138-edge` транспортируется только первый root аргумент наблюдаемого grep-call; реальные native inputs, query/pattern kwargs и результаты не меняются. Независимые tests исполняют AST исходного pinned `_grep_token`, проверяют обратимость, foreign roots и malformed calls. Trace RED — **5 missing-helper failures**, затем **10 PASS / 1 workflow failure**; push теперь включает отдельный trace regression и полный прежний 213-case corpus. ADR-0110/0111 уточнены, frozen observations не менялись. Stable source quick — **104/38 unit, 213/35 corpus, 898 selected PASS**, без ошибок/пропусков, guards PASS, одно прежнее limits warning, `native_complete=false`; report `release-0.10.1-foreign-drive-trace-quick-20261203.json`.

**Новая Windows-сборка и фактическая установка.** Кандидат собран из production изменений с PyInstaller 6.21.0 / Python 3.11.16. Первый packaged quick — **5 PASS / 1 FAIL**: новое тестовое ожидание ошибочно требовало `denied` от bare absolute public `read`, хотя существующий consumer контракт требует `res://` и возвращает `invalid_input`. Runtime ради этого не менялся; расширение теперь отдельно закрепляет обе absolute формы и их точные прежние public ошибки. Исправленный packaged quick — **6 PASS**, без ошибок/пропусков (`release-0.10.1-foreign-drive-candidate-quick-final-20261203.json`). После проверки обоих отчётов и preimage SHA256 новый EXE установлен через pre-effect journal, exclusive backup/staging и atomic replace; **30366589 bytes**, SHA256 `afb8eb5299fd5b4beea2bc1d7c4898ecfcba3ce6e19415b7efb90a6f9a6026ec`. Evidence/rollback: `C:\Users\Lich\AppData\Local\Temp\opencode\release-0.10.1-foreign-drive-build-20261203\installation.json` и `previous-installed.exe`; прежний separator EXE сохранён с SHA256 `633915d75f9b49ff29efa4abd0eb13b2874bd2ac3874261449c6ed2022890459`. Quick именно установленного файла с read consumer, security/provenance, обоими исходными context cases и настоящими packaged MCP/update/judge/split — **38 unit / 35 corpus / 56 selected PASS**, без ошибок/пропусков (`release-0.10.1-foreign-drive-installed-quick-20261203.json`). Это scoped проверка, не полный или exact-artifact release допуск; POSIX модели не заменяют настоящий Linux запуск.

**Folded quick command.** Проверка извлечённых regex 16 targets дала **707 PASS**, но финальная ревизия обнаружила два лишних YAML отступа: в folded scalar они сохраняют переносы и не эквивалентны одному shell command. Поэтому этот прогон не выдаётся за проверку GitHub shell. Добавлен независимый structural/shlex regression — **1 FAIL** на испорченных отступах; отступы исправлены. Финальный post-documentation прогон использовал весь проверенный folded command, а не regex-проекцию списка целей: **708 PASS**, без ошибок/пропусков, guards PASS, `native_complete=false`; отчёт `release-0.10.1-foreign-drive-push-post-documentation-final-20261203.json`. Production source/binary из-за этой test/workflow правки не менялись.

**Native Linux drive/trace GREEN.** Push `47025697991` на `1bfa59d33bc71b83eef5b66d3d0b16d60ca10833` дал **708 PASS**, без ошибок/пропусков, включая полный 141-case context catalog/72 guards и обе прежние ошибки 119/138. Остальные full jobs пропущены по назначению push workflow; это scoped подтверждение, не полный gate и не принятый Linux binary. Evidence: `push-drive-trace-1bfa59d-pnrruhsg/diagnostic.json` под approved Temp; SHA256 скачанного лога `f7f63874512ef15123c271acf2516243ed78cc5c223232931574ce3b653c1f41` — локальный digest, не официальный artifact digest.

**Единая native pytest scope.** ADR-0106 уточнён до изменения tooling: `tools/native_test_scope.py` задаёт одну область для полного профиля и module unit runner. Ровно восемь исходных NTFS alias/directory-case параметров теперь чужие только на Linux, оставаясь обязательными на Windows; файлы целиком не исключаются. Добавлены три настоящих portable сценария: identity измеряется до sync, проверяются alias/anchor receipt и точный raw inverse; directory-case без общего физического каталога обязан отказать без эффектов. Старые восемь assertions, все 52 corpus records, runtime/EXE и frozen pins не менялись. RED — **9 FAIL/3 PASS**; focused GREEN — **12 PASS**. Реальный child pytest доказывает, что полностью deselected набор не даёт PASS; проверяются точность восьми собранных node IDs, единый scope owner и отсутствие дублирования флагов. Первые quick дали **135 unit/52 corpus/387 selected** и **745 selected** по folded push command. Дополнительный iterator API regression дал **2 FAIL/1 PASS**: проверка membership потребляла одноразовый `extra`. Вход теперь фиксируется через `tuple` до deduplication. Финальный Windows quick: **135 unit/52 corpus/390 selected PASS**, без ошибок/пропусков, guards PASS, `native_complete=false`; отчёт `release-0.10.1-shared-native-scope-quick-final-20261203.json`. Все 14 исходных CRLF runner сохранены, полное сравнение байтов допускает только просмотренные edits. Native Linux выполнение новых portable ветвей ещё требуется.

**Финальная проверка scope после iterator fix.** Реально извлечённая и проверенная через shlex единая 18-target folded push command дала **748 PASS**, исходные follow-up pins отдельно — **6 PASS**; ошибок/пропусков нет, guards PASS, `native_complete=false`. Отчёты: `release-0.10.1-shared-native-scope-push-final-20261203.json` и `release-0.10.1-shared-native-scope-followup-final-20261203.json`. Повторное сравнение `tools/run_tests.py` с HEAD подтвердило только три просмотренные локальные замены и сохранность всех **14 CRLF**; SHA256 текущего runner `63b913d9fc71c9241f875ee6427bf62a08d9a49e49568b1421df79c9aff76a83`.

**Linux scope на `6cae733`: 739 PASS / 1 FAIL / 8 deselected.** Push run `47029626131`, job `143990977982`, исполнил обе portable directory-case ветви и ровно восемь исходных NTFS исключений; единственный отказ — ошибка нового portable sync assertion, не production-поведения. По действующему `sync_compile` move-step хранит source в `target`, destination в `payload.dest`; тест ошибочно ожидал destination в `target`. Новый обычный внешний rename (`hero.gd` → `renamed.gd`) воспроизвёл ту же ошибку на Windows: **1 FAIL / 1 PASS**, `native-sync-receipt-red-20261203.xml`. Portable тест теперь дополнительно проверяет весь move-step, `already_moved`, исходный SHA256 и прежние точные raw inverse bytes/names; frozen corpus, исходные NTFS assertions и runtime не менялись. Scoped quick: **136 unit / 52 corpus / 41 selected PASS**, без ошибок/пропусков, guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-native-sync-receipt-quick-20261203.json`. Native Linux повтор после исправления ещё требуется. Скачанный CI-log: `push-native-scope-6cae733-b8tlgi_o`, SHA256 `6680f93900e58cc08b4f8bd41b87cda2467ec17387d50f260e37e4c8553f380a` — локальный digest, не официальный artifact digest.

Реальная единая 18-target folded push command после receipt fix — **749 PASS**, без ошибок/пропусков, guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-native-sync-receipt-push-final-20261203.json`. Повтор после записи этой строки сохраняется отдельно как `release-0.10.1-native-sync-receipt-push-post-documentation-final-20261203.json`; это scoped Windows evidence, не полный gate.

**Native Linux receipt fix подтверждён.** Push `47031249911`, job `143996367409`, на точном `2cf617f0f5b222a845d2a3c799d57aaf049664ea` дал **741 PASS / 8 deselected**, без ошибок/пропусков. Это все portable sync/directory ветви при прежних восьми точных NTFS исключениях, не полный gate. Evidence: `push-sync-receipt-2cf617f-e82bfgiu/diagnostic.json` под approved Temp; SHA256 загруженного лога `0a2f7ff5775bed83cd5ab6d431e8083f2ba57ef54d68152aeb3428a68ac571f2` — локальный digest, не официальный artifact digest. Полный двухплатформенный gate для того же commit запрошен один раз **3 декабря 2026, 03:58:20 UTC**; receipt `release-preparation-full-native-2cf617f0f5b2-20261202.json` сохраняет исторический суффикс имени, а не дату запроса. Результат ещё ожидается, новый push его не отменяет.

**Disposable Windows offline diagnostic завершён, но не принят.** Фиксированная overlay-копия от `25bb6e7` с прежними десятью transport файлами дала **10208 total / 0 failures / 0 errors / 3 skips**, `needs_live`, 3310,81 с. Source identity до/после одинакова: `975de59d74a2667636e9bf463d745f077bd4189e5b071ca6831a0a57f37cdb3c`; evidence `windows-offline-drive-overlay-6fb0rgd7/diagnostic.json`. Три настоящих symlink-пробы MCP/project-text получили Windows 1314; их assertions и skip-семантика сохранены, за containment PASS они не выдаются. Это не exact-current-source full/release gate и не объяснение исторического default-ask/FRAGMENTS.

**Security-126: воспроизведён OS-вход, не ответ наблюдателя.** Уточнение ADR-0108 предшествует implementation. Только точный frozen record с прежним SHA256 `3fe18b4244d8c53f1a53add7caa7f6176754eca3d9f5120515177e22a8f96281` получает локальную OS-view observation operation: один точный directory-symlink call отказывает с исходным 1314. Проверяются manifest/полный record/input, source/destination и отсутствие destination; неизвестные/изменённые данные и повторный вызов отказывают без эффектов. Глобальный `os.symlink`, production policy, настоящий observer/snapshots и все прежние frozen assertions не меняются. Независимый регрессионный host-probe сначала дал **1 FAIL**; новая view не вызывает чужую host capability. Отдельный unadapted host тест при настоящей привилегии проверяет пять реальных ссылок, physical identity, safe resolution и outside/history/agent/addon denials без записи; при настоящем 1314 явно пишет в JUnit только capability denial, не успешное containment. Старые обязательные symlink-тесты не заменены.

Финальный scoped `quick --module project_text.read` — **38 unit / 35 corpus / 140 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-project-symlink-capture-quick-final-20261203.json`. Реальная uniformly folded push command расширена до 19 targets и дала **763 PASS**; report `release-0.10.1-project-symlink-capture-push-final-20261203.json`. После документации повтор сохраняется как `release-0.10.1-project-symlink-capture-push-post-documentation-final-20261203.json`; это working-tree Windows evidence, не clean-commit native Linux/full acceptance. Runtime, установленный EXE, frozen bytes и source pins этой серией не меняются.

**Native Linux security capture подтверждён.** Push `47033750343`, job `144004710183`, на точном `a679e04e5c9d936a5f73e155eeff741ad5377ed2` — **755 PASS / 8 deselected**, без ошибок/пропусков. POSIX ветка настоящего host-теста обязательно создаёт все пять directory symlink и проверяет containment; Windows-отказ 1314 на POSIX не принимается. Evidence: `push-symlink-capture-a679e04-o2no88p1/diagnostic.json` под approved Temp; SHA256 quick log `62da772a05b733c71efb8df0d50f7c7068874d8dc1271589135338458a785cc5` — локальный digest, не официальный artifact digest. Это scoped push, `native_complete=false`; full jobs в push намеренно не запускаются.

**History atomic-save capture переносит только исходный newline OS-порта.** По уточнению ADR-0108 шесть точных `history-017`…`history-022` получают CRLF на настоящем text descriptor owned journal tempfile. Полный manifest pin `89d8d341a83892975f26d82e1b043d0b0257607784aa64413ffb23f4a5009ef4` сохраняет прежние record/source proofs; raw bytes/hash/LF/CRLF и весь record/input проверяются до исполнения. Чужой/существующий sandbox, изменившиеся JSON-типы, record mutation, неизвестный/repeated call и foreign descriptor отказывают. Меняется только module-local `os.fdopen` newline; serialization, fsync/replace, exception, cleanup и полный observer настоящие. Frozen ответы и все исходные save/failure/retry assertions неизменны. Global OS и production defaults не меняются.

RED на настоящем IO с POSIX LF default — **6 failed**: четыре полных frozen byte/event сравнения и два явных text-port contract assertion в fsync-failure случаях. Evidence: `history-journal-capture-red-20261203.xml`. Отдельные unadapted host-проверки сохраняют native LF/CRLF bytes, порядок fsync/replace, отсутствие owned temps, foreign legacy temp и destination при fsync/replace отказе; UTF-8 проверяется с кириллицей/греческим/японским текстом. Прежний настоящий open-reader тест не изменён и отдельно включён в push. Новый Unicode-тест сначала передал неполный journal entry и был закономерно отвергнут loader; добавлены обязательные type/path, production validation не ослаблена. Этот промежуточный quick (**1 failed / 106 passed**) сохранён в `release-0.10.1-history-journal-capture-quick-final-20261203.json`, не обозначен успехом.

Финальный reference-harness `quick --test` (без фиктивного module owner) — **107 PASS**, без ошибок/пропусков; layers/limits/contract/security PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-history-journal-capture-quick-corrected-final-20261203.json`. Actual uniformly folded push command теперь содержит 21 target, включая новый suite и настоящий open reader: **798 PASS**, без ошибок/пропусков, `release-0.10.1-history-journal-capture-push-final-20261203.json`. После документации повтор сохраняется в `release-0.10.1-history-journal-capture-push-post-documentation-final-20261203.json`. Это Windows working-tree evidence; runtime/EXE/frozen facts не меняются. Остальные Windows path/error/case предусловия history этим adapter не переносятся; Linux подтверждение этой серии и полный gate остаются обязательными.

**Journal capture подтверждён на native Linux.** Exact-source push run `47036843089`, job `144015076275`, на `474f2043303602e481a67093a4158ff90440db78`: **790 PASS / 8 deselected**, без ошибок/пропусков. Исполнены все шесть frozen atomic-capture случаев, отдельные настоящие POSIX LF save/failure комбинации, Unicode UTF-8 roundtrip и неизменённый real-open-reader. Evidence: `push-history-journal-474f204-ah541xpl/diagnostic.json`; SHA256 скачанного quick-log `d2de282a9402cb76b0fbe78fa86276a800671ab21f85a454e220cfced1eb3328` — локальный digest, не официальный artifact digest. Это scoped push, `native_complete=false`, не приёмка полного набора или Linux binary.

**Полный gate `2cf617f` завершён неуспешно, не ожидается повторно.** Run `47031701495` на точном `2cf617f0f5b222a845d2a3c799d57aaf049664ea`, source SHA256 `efdb113806ddaff29dd652871f4ca04cf3dbe48b6b2006bfab4d3952633c74e8`: Windows offline **2 failed / 10224 passed**, native **111 PASS**; Linux offline **236 failed / 9976 passed / 14 deselected**, native **113 PASS**. Оба complete report имеют `status=fail`, `native_complete=false`; discovery — 34 implemented / 13 planned, module corpora и guards прошли, одно прежнее limits warning. Evidence и полный индекс отказов: `native-evidence-47031701495-lj19lkpv/{collection,failure-index}.json`; официальные digest обоих evidence ZIP проверены. Windows candidate не принят, Linux server artifact не получен, ничего из этого набора не установлено. Этот run предшествует двум capture-сериям; его числа не являются новым воспроизведением на текущем HEAD. Windows ask с MAP без FRAGMENTS остаётся необъяснённым; дополнительные Linux path/error/case/judge/settings/transfer различия требуют отдельных воспроизведений.

**Настоящий directory-pointer security test больше не требует Windows `cmd` на POSIX.** В точном Linux full-log исходный junction-тест падал на `FileNotFoundError: cmd`, до проверки policy. Новая регрессия воспроизвела отказ на Windows с недоступным только тестовому модулю command processor: **1 failed**, `project-text-directory-links-red-20261203.xml`. Подготовка четырёх ссылок теперь использует прежний `tests.path_links.create_directory_link`: настоящие junction через `_winapi` на Windows и настоящие directory symlink на POSIX. Явно проверяются same-file identity и native pointer type. Все прежние traversal/list/read/denial/outside-byte assertions и соседние обязательные symlink-тесты сохранены, без skips или новых exclusions. Scoped `quick --module project_text.read` — **38 unit / 35 corpus / 2 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-project-text-directory-links-quick-20261203.json`.

Actual uniformly folded push command теперь содержит 23 targets, включая новую регрессию и исходный directory-pointer node: **800 PASS**, без ошибок/пропусков, `release-0.10.1-project-text-directory-links-push-final-20261203.json`. После документации повтор сохраняется в `release-0.10.1-project-text-directory-links-push-post-documentation-final-20261203.json`. Точная byte-реконструкция старого security-файла допускает только imports/docstring/link-setup; LF сохранены, SHA256 `1ebbd9a3471b1e1047454acd278b81c0bf5794fff968108a20e2a8733ba092f3`. Frozen records/pins, production IO, installed EXE и строгая native scope не меняются. Genuine Linux подтверждение новой link-серии ещё требуется.

**Directory-pointer серия подтверждена на native Linux.** Exact-source push `47039424575`, job `144023720243`, на `a49b4ce823873d1acc791e06e88a8a658ae64c11`: **792 PASS / 8 deselected**, без ошибок/пропусков. Исполнены исходный security node и новая регрессия с четырьмя настоящими POSIX directory symlink и прежними policy assertions. Evidence: `push-directory-pointers-a49b4ce-bcaiydvj/diagnostic.json`; SHA256 скачанного quick-log `de93dede036df179f4e62306ff0529d689973781fc18d5bf1341f596ad7a80db` — локальный digest, не официальный artifact digest. Это scoped push, `native_complete=false`, не complete/release acceptance.

**Paths-preview fixture inventory больше не зависит от регистра glob на хосте.** Linux full-log показал потерю существующего `upper.GD` при `rglob("*.gd")`; новая module-local case-sensitive glob view воспроизвела тот же отказ на Windows: **1 failed**, `paths-preview-fixture-glob-red-20261203.xml`. Инвентаризация теперь перечисляет все entries и явно выбирает files с `.suffix.lower() == ".gd"`; полное равенство прежнему manifest, все behavior assertions, frozen inputs/hash и production IO сохранены. Новая регрессия вызывает исходный complete test, затем требует именно полный glob. Первый quick без Godot environment закономерно дал **18 corpus differences**, при **59 unit / 31 selected PASS**; диагностический вызов вернул `unavailable: Не найден Godot`. Неуспешный `release-0.10.1-paths-preview-fixture-glob-quick-20261203.json` сохранён. С обоими явными Godot environment variables тот же `quick --module editing.paths_preview` — **59 unit / 25 corpus / 31 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-paths-preview-fixture-glob-quick-configured-20261203.json`.

Actual uniformly folded workflow command теперь содержит 25 targets, включая весь paths-preview integration file и новый regression: **831 PASS**, без ошибок/пропусков, `release-0.10.1-paths-preview-fixture-glob-push-final-20261203.json`. После документации повтор сохраняется в `release-0.10.1-paths-preview-fixture-glob-push-post-documentation-final-20261203.json`. Полная byte-реконструкция исходного test-файла допускает только inventory comprehension; исходные LF сохранены, SHA256 `0196078b2cd7c13acf952a445aa08e5af6e065307d304c320547f70f4e6dce6f`. Runtime, installed EXE, frozen records/pins и native exclusions не менялись. Native Linux подтверждение новой glob-серии ещё требуется.

**Paths-preview inventory подтверждён на native Linux.** Exact-source push `47041291104`, job `144029975569`, на `b1e056edd7847f8c38547360c37336cce0d901e1`: **823 PASS / 8 deselected**, без ошибок/пропусков. Evidence: `push-paths-fixture-b1e056e-e6wyg2hc/diagnostic.json`; SHA256 скачанного quick-log `bac959f72bcd1ed274c839de052229cdf76e51c93767c6c8c73204bc4e0873f1` — локальный digest, не официальный artifact digest. Это scoped push, `native_complete=false`, не complete/release acceptance.

**Четыре T1 plan metadata теперь имеют узкий обратимый wire transport.** Исторический Linux full-log выделил только `split-py-plan.value.addon_dir` и `files[0].absolute` трёх node prepare cases. Новая регрессия вызывает настоящий observer/IO и исходное полное frozen assertion с POSIX metadata; до исправления **4 failed**, `transfer-plan-path-capture-red-20261203.xml`. По уточнённому ADR-0109 переносятся только четыре точных pinned input и одно заранее объявленное поле каждого observation. Проверяются полные SHA256 reference/source-manifest, точные root/suffix, форма единственного patch и поддерживаемые separators. Неизвестный input, изменённая provenance, error вместо плана, дополнительный patch и чужой путь отказывают. Обязательный обратный перенос возвращает весь исходный observation; остальные payload/path/bytes/hash/diff не изменяются. Отдельные unadapted host проверки требуют настоящие абсолютные пути и same-file identity; оригинальный observer сохраняет прежнюю проверку отсутствия записей.

Scoped `quick` новой T1 suite, всего исходного native-tools файла и прежних follow-up pins: **144 PASS**, без ошибок/пропусков, guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-transfer-plan-path-capture-quick-final-20261203.json`. Мутации hashes, bytes, diff/counts и других paths по-прежнему роняют исходное полное сравнение; path-shaped opaque payload не нормализуется. Actual uniformly folded workflow command теперь содержит 27 targets: **969 PASS**, без ошибок/пропусков, `release-0.10.1-transfer-plan-path-capture-push-final-20261203.json`. После документации повтор сохраняется в `release-0.10.1-transfer-plan-path-capture-push-post-documentation-final-20261203.json`.

Byte-реконструкция исходного T1 test допускает только два imports и локальный transport/roundtrip вокруг прежнего полного сравнения. Исходные LF сохранены, SHA256 `220cffbad2ca6be00418afc0c03c68ec55f4b0e70942f79093545f8229b58502`. Frozen `reference.json`/`pins.json` побайтно прежние (`3f097504272667dd6e3f46e74d60800e81c34d5ac293bfb06afc4eaecc4a97c2` / `8b8107658d930f5eab914a8de0e01a0a24f86e179dac7b5ceca7969acd03940d`); generic normalization, production IO, EXE и exclusions не менялись. Native Linux подтверждение новой T1 серии ещё требуется.

**T1 metadata подтверждены на native Linux.** Exact-source push `47043732735`, job `144038209500`, на `1e84eae17be86b8f9dcd86cd2277ceeeaf2117b4`: **961 PASS / 8 deselected**, без ошибок/пропусков. Исполнены все прежние T1 cases/source pins, обратимый transport и четыре unadapted проверки настоящих absolute paths/same-file identity. Evidence: `push-transfer-path-1e84eae-f69b8ko1/diagnostic.json`; SHA256 скачанного quick-log `2bfefd1cd220c4cc159fb1800ff13755340e54a577097cbd423b56d6ff971821` — локальный digest, не официальный artifact digest. Это scoped push, `native_complete=false`, не complete/release acceptance.

**A1 runtime metadata имеют узкий обратимый transport по ADR-0109.** Для 18 точных pinned inputs переносятся только два явно объявленных поля: pending project root/log cursor либо initial/current log cursor. Новая регрессия вызывает genuine observer и исходное полное сравнение с POSIX metadata: до исправления **18 failed**, `judge-a1-runtime-path-capture-red-20261203.xml`. Полные manifest/catalog/observation pins и canonical input проверяются до переноса; неизвестные input, root/suffix/separator, malformed carrier и изменённая provenance отвергаются. Reverse roundtrip возвращает весь native observation; tokens, envelopes, reports, log payload, snapshots и остальные пути не нормализуются. Пятнадцать deliberate payload corruptions по-прежнему роняют исходное полное сравнение.

Отдельные 18 unadapted host executions проверяют настоящие absolute paths до prefix normalization, same-file identity, offsets, полные log bytes, literal parsed errors и cap 25, invalid cursor, token exclusion и неизменность проекта. Промежуточная расширенная suite дала **19 failed** из-за неверного extra envelope в opaque-тесте и patch неверного module alias в host wrapper; `judge-a1-runtime-path-capture-focused-20261203.xml` сохранён. Исправлены только test seams, production не менялся. Scoped `quick --module assistant.judge`: **8 unit / 74 corpus / 289 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-judge-a1-runtime-path-capture-quick-expanded-final-20261203.json`. Ранние 286-case результаты остаются историческими.

Actual uniformly folded workflow command содержит 29 targets, включая весь исходный A1 файл и новую suite: до последних трёх corruption-параметров **1255 PASS**, `release-0.10.1-judge-a1-runtime-path-capture-push-final-20261203.json`. Финальный повтор после документации сохраняется в `release-0.10.1-judge-a1-runtime-path-capture-push-post-documentation-final-20261203.json`. Byte-реконструкция исходного A1 test допускает только imports и локальный transport/roundtrip вокруг прежнего полного equality; LF сохранены, SHA256 `102ce758ef5ab7f628ba1332d65d0d4e8075b9061f7ffa07f98bfd95f61f6615`. Все frozen A1 bytes/source proofs, generic observer, production IO, installed EXE и native exclusions прежние. Native Linux подтверждение этой серии ещё требуется.

**A1 runtime metadata подтверждены на native Linux.** Exact-source push `47046532263`, job `144047580195`, на `e307e23941edea3820a0cea37f353b964ce985fc`: **1250 PASS / 8 deselected**, без ошибок/пропусков. Включены все исходные A1 cases/source proofs, transport, пятнадцать payload-corruption checks и 18 genuine unadapted POSIX runtime/log executions. Evidence: `push-a1-runtime-path-e307e23-t78z8cgv/diagnostic.json`; локальный SHA256 quick-log `36b60daf459ee07819739fa6dc70ae6d9ec3d7ba90996238e60164fc1d2199f7`, не официальный artifact digest. Финальный Windows 29-target post-documentation run дал **1258 PASS**. Это scoped GREEN, `native_complete=false`, не complete/release acceptance.

**A2 scene/resource metadata отделены от file-refactor identity.** Исторические 16 Linux несовпадений normalize/prepare воспроизведены исходным полным сравнением с genuine observations и POSIX metadata: **16 failed**, `judge-a2-action-path-capture-red-20261203.xml`. По ADR-0109 transport допускает только `result.normalized[1]`/`normalized_again[1]` для 16 точных pinned inputs и заранее объявленных suffix. Полные manifest/catalog/observation pins и типизированный canonical input обязательны. Ошибочные carrier/root/suffix/separator и изменённая provenance отвергаются. Обратный перенос восстанавливает весь observation; никакие action/resource paths, digest, preview/hash/UUID или snapshots не заменяются эталоном. Двенадцать deliberate payload corruptions по-прежнему роняют исходное полное сравнение.

Отдельные 16 unadapted host executions проверяют оба абсолютных пути до prefix normalization, physical identity существующих targets либо отсутствие только трёх явно отложенных/new targets, повторную normalization, настоящие preview hashes/UUID/public metadata и неизменность project bytes. Первый расширенный прогон сохранил **16 failed / 339 passed** из-за patch неверного package alias в новом host wrapper; `judge-a2-action-path-capture-focused-20261203.xml`. Исправлен только test seam: dispatcher импортируется относительно фактического package observer, production не менялся. Scoped `quick --module assistant.judge` с новой suite и всем исходным A2 файлом: **8 unit / 74 corpus / 355 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-judge-a2-action-path-capture-quick-final-20261203.json`.

Actual uniformly folded push command теперь содержит 32 targets: добавлены новая A2 suite и оба исходных source/corpus proof nodes. Новая suite вызывает полное исходное сравнение всех 16 inputs; прочие A2 cases не исключаются из full. Финальный post-documentation run сохраняется в `release-0.10.1-judge-a2-action-path-capture-push-post-documentation-final-20261203.json`. Byte-реконструкция исходного A2 test допускает только imports и локальный transport/roundtrip вокруг прежнего equality; LF сохранены, SHA256 `88a17f0cc3d0810cb4fd054c0186e99d8a2b4cfee5db6b99a085f71ccb69a88b`. Все 236 frozen A2 files побайтно прежние, manifest/catalog SHA256 `5a9a6025955c714842ef31db43dbfe6425884fcf6c03128048be436672286d99` / `0ce4f2bdc62d13d59594e0183a7ba01d509ceb005453a3660a3a6a6176df4185`. Generic observer, production IO, installed EXE, native exclusions и mandatory security tests не менялись; rebuild не нужен.

**A2 scene/resource transport подтверждён на native Linux.** Exact-source push `47049057314`, job `144056041068`, на `ce0fba7f5e7e1a4774ea2af7e9fe0601ca2702f1`: **1391 PASS / 8 deselected**, без ошибок/пропусков. Исполнены все 16 выбранных исходных сравнений, source/corpus proofs, reversible transport, двенадцать payload-corruption checks и 16 unadapted POSIX normalize/prepare executions. Остальные A2 file-refactor cases этим run не закрыты. Evidence: `push-a2-action-path-ce0fba7-0it8kzdx/diagnostic.json`; локальный SHA256 quick-log `497798a0ce05abdb175e07e7764224a771b4cb7e0d641a73d4f3b085a40ac548`, не официальный artifact digest. Финальный Windows 32-target post-documentation run дал **1399 PASS**; `native_complete=false`, это не полный gate.

**A3 symbol-plan metadata имеют отдельный reversible transport (ADR-0109).** Для 33 точных pinned inputs разрешены только `absolute` в `prepare_rename.files` и `prepare_rename_again.files`; упорядоченные resource paths, root/suffix, полные manifest/catalog/observation pins и типизированный input проверяются явно. Genuine observer и find/analyze/prepare выполняются первыми. Исходное полное сравнение с POSIX metadata воспроизвело **33 failed**, `judge-a3-symbol-path-capture-red-20261203.xml`; после локального transport/roundtrip оба исходных equality и прежняя D131 report migration сохранены. Восемнадцать deliberate snapshot/bytes/hash/diff/resource-path/reference/public/file-rename/report corruptions по-прежнему роняют исходное сравнение. Неизвестные input, carrier, root/suffix/separator и изменённая provenance отвергаются; opaque path-shaped payload не переносится.

Отдельные 33 unadapted host executions проверяют настоящие абсолютные пути до prefix normalization, physical identity, исходные raw bytes/SHA256, BOM/CRLF, genuine after-bytes и отсутствие file-rename effects; повторные prepared plans идентичны, проект не меняется. Scoped `quick --module assistant.judge`: **8 unit / 74 corpus / 339 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-judge-a3-symbol-path-capture-quick-final-20261203.json`. Начальные 119 focused PASS не выдаются за итоговую приёмку.

Actual uniformly folded push command содержит 34 targets, включая весь исходный A3 reference и новую suite; финальный post-documentation run сохраняется в `release-0.10.1-judge-a3-symbol-path-capture-push-post-documentation-final-20261203.json`. Exact byte reconstruction исходного A3 test допускает только imports и локальный transport/roundtrip перед прежними D131/equality строками; LF сохранены, SHA256 `f3da13485a8179ec60aa52dabeddcdd91478a46d5ad7dc5d4484db04dafb46b8`. Все 90 frozen A3 files побайтно прежние; manifest/catalog SHA256 `21a6ebed5c61d0eb85365e2cf359b0ef5daf33656dd6e642c5bf01c1fb59cfe1` / `45d300c2865952d22f65851aa5ddd131b9d651c1e5a8adb1cef94703c990d83c`. Generic observer, production IO, source proofs, installed EXE, native exclusions и mandatory security tests не менялись; rebuild не нужен.

**A3 symbol-plan transport подтверждён на native Linux.** Exact-source push `47051737815`, job `144065105556`, на `e3e987af42283395ab7327fd7d4fba8e8cfc408e`: **1730 PASS / 8 deselected**, без ошибок/пропусков. Включены весь исходный A3 reference, reversible transport, восемнадцать payload-corruption checks и 33 genuine unadapted POSIX executions. Evidence: `push-a3-symbol-path-e3e987a-_7h37efi/diagnostic.json`; локальный SHA256 quick-log `5014748b5ea0f0a6e14aa969506cc1bb81777742be9c0cbd0a8f79814bef486e`, не официальный artifact digest. Финальный Windows 34-target post-documentation run дал **1738 PASS**. Это scoped GREEN, `native_complete=false`, не полный gate.

**Project/settings переносит только один pinned metadata slot.** Для 15 точных inputs по ADR-0109 разрешён только `result.project_file` с suffix `project/project.godot`. Полный manifest pin, authoritative row и весь типизированный record проверяются до transport; неизвестные input, ошибочные carrier/root/suffix/separator и изменённая provenance отвергаются. Genuine normalize/prepare и неизменённый observer выполняются первыми; reverse roundtrip возвращает весь observation. Исходное полное сравнение с POSIX metadata дало **15 failed**, `project-settings-path-capture-red-20261203.xml`; после локального transport исходные equality, policy/preview/hash/editor-required/reverse-digest assertions сохранены. Тринадцать deliberate snapshot/action/state/hash/UUID/public/digest corruptions по-прежнему роняют полное сравнение; opaque path-shaped payload не переносится.

Отдельные 15 unadapted host executions проверяют настоящий абсолютный путь до prefix normalization, same-file identity, raw project bytes/SHA256, preview, deterministic UUID, public hashes/digests, editor-required marker и неизменность проекта. Focused suite вместе со всеми 110 исходными settings records: **241 PASS**, без errors/skips, `project-settings-path-capture-focused-20261203.xml`. Test-only scoped `quick`: **241 selected PASS**, guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-project-settings-path-capture-quick-final-20261203.json`. `project_ops.settings_set` остаётся planned scaffold, поэтому фиктивный module selfcheck этой harness-серии не заявляется.

Actual uniformly folded push command содержит 36 targets: добавлены вся исходная settings suite и новый capture файл. Финальный post-documentation run сохраняется в `release-0.10.1-project-settings-path-capture-push-post-documentation-final-20261203.json`. Exact byte reconstruction исходного test допускает только imports и локальный transport/roundtrip; LF сохранены, SHA256 `a56c66e509a226cdcf869b6d491f97cca0afdba6cd5307e558140af1fddbaabc`. Все 306 frozen project files побайтно прежние; manifest SHA256 `bc440d0b232fa638b4b974d3240076a30080dac0ce55325ec6a3260ad55848ed`. Generic observer, runtime IO, source proofs, installed EXE, native exclusions и mandatory security tests не менялись; rebuild не нужен.

Первая folded-command попытка прервана внешним tool timeout 120 с после static guards, без итогового отчёта; это не завершённый pytest и не PASS. Перед повтором подтверждено отсутствие runner/pytest процессов этой попытки. Повторный post-documentation запуск использует тот же scalar и достаточный внешний timeout, без изменения набора или assertions.

**Project/settings metadata transport подтверждён на native Linux.** Exact-source push `47054834627`, job `144075494948`, на `496f149918ba7e35149930835dea596c700bfd04`: **1971 PASS / 8 deselected**, без ошибок/пропусков. Включены все 110 исходных settings comparisons, пятнадцать transport inputs, reverse roundtrip, тринадцать payload-corruption checks и пятнадцать genuine unadapted POSIX executions. Evidence: `push-settings-path-496f149-67vlgzie/diagnostic.json`; локальный quick-log SHA256 `468eddc4cdf917557a6ccdc177191360a679177c9d6badb707be5e5d3ef8e318`, не официальный artifact digest. Финальный Windows 36-target post-documentation run после прежнего внешнего timeout дал **1979 PASS**. Это scoped GREEN, `native_complete=false`, не полный gate.

**Project/security переносит metadata, а не полномочия.** По ADR-0109 объявлены 102 точных pinned inputs: 100 classification-absolute slots и 89 строковых resolve slots; history resolve errors и invalid classification у empty/NUL не переносятся. Полный manifest, authoritative row, raw record bytes/hash/newlines и типизированное содержимое проверяются до transport; genuine classify/resolve/access/read и неизменённый observer выполняются первыми. Reverse roundtrip возвращает весь observation. Все исходные equality, unchanged-snapshot, history/outside/settings denials и отдельный symlink-privilege capture сохранены. Исходная POSIX-metadata regression дала **102 failed**, `project-security-path-capture-red-20261203.xml`. Восемь дополнительных malformed partial-slot carriers сначала дали **8 failed**, `project-security-path-carriers-red-20261203.xml`; после строгой carrier validation неизвестные структуры отвергаются, а policy payload не заменяется.

Новая suite проверяет literal transport в обе стороны и identity directions, nonmutation, opaque/resource/error-path preservation, изменённые input/provenance и все 24 input вне registry. Восемнадцать deliberate snapshot/classification/permission/read/error corruptions по-прежнему роняют полное исходное сравнение. Отдельные 102 genuine unadapted host executions проверяют абсолютное spelling до prefix normalization, same-file target либо явно missing target, junction alias identity, policy decisions, настоящие read bytes/hash и отсутствие эффектов. Empty/NUL не приобретают прав; history resolve остаётся настоящим ValueError. Начальный focused набор — **811 PASS**; финальный `quick --module project_text.read` после восьми carrier regressions — **38 unit / 35 corpus / 819 selected PASS**, без errors/skips, guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-project-security-path-capture-quick-final-20261203.json`.

Actual uniformly folded push command содержит 38 targets: добавлены вся исходная security corpus suite и новый capture файл. Финальный post-documentation run сохраняется в `release-0.10.1-project-security-path-capture-push-post-documentation-final-20261203.json`. Exact byte reconstruction исходного security test допускает только imports и локальный transport/roundtrip; LF сохранены, SHA256 `13bd27268335a0a904a08a00e41fc99344e10b140bbd9abf5b839692e3ad05f8`. Все 306 frozen project files побайтно прежние, manifest pin прежний. Generic observer, production IO/policy, source proofs, installed EXE, native exclusions и mandatory containment tests не менялись; rebuild не нужен.

**Security metadata: native Linux отказ сохранён, не объявлен GREEN.** Exact-source push `47057931961`, job `144085893284`, на `c760bf4fd32b21001a9584fe08bfa03dfdf0e691` дал **85 failed / 2705 passed / 8 deselected**, без errors/skips, 291,33 с. Из них 28 исходных corpus failures и 57 новых-suite failures; полный уникальный index сохранён в `push-security-path-c760bf4-gdhpbuj6/failure-index.json`. SHA256 quick-log `33f064edae61352f8575550dd2712daccb1b520b51babee1e5fe3935556424eb` — локальный digest, не официальный artifact digest. Двадцать семь inputs требуют настоящего captured case identity; ещё один — отличающегося legacy NUL-realpath входа. Эти условия не являются separator metadata и не добавлены в transport. Independent host probe раньше выводил target из captured suffix и выполнял assertions внутри observer `attempt`; теперь genuine host realpath/ошибка измеряются заранее, actual results сохраняются, а assertions выполняются снаружи catch boundary. Реальная отсутствующая POSIX case-name и NUL-ошибка не заменяются captured ответами.

**Security input preconditions отделены по ADR-0108.** Только 27 точных pinned inputs получают настоящие относительные case aliases к проверенным fixture targets; на case-insensitive host уже существующее имя обязано быть тем же физическим файлом. Контекст принимает только свежий внешний sandbox и один неизменённый operation input, проверяет полный прежний manifest/record pin, замораживает пары при входе и удаляет только собственные ссылки до after snapshot. При чужой замене cleanup сохраняет foreign entry, но всё равно очищает остальные доказанно собственные aliases. Только `security-101-nul` получает один точный module-local legacy lexical realpath call; genuine classifier и read/write/reference по-прежнему отказывают. Global OS, production policy/IO, generic observer, metadata transport, security-126 privilege context и mandatory containment tests неизменны.

Новый input suite сохраняет все 28 полных frozen сравнений, отдельно проверяет 27 real alias lifecycles, changed input/provenance, fresh sandbox, wrong/repeated operation, restoration после ошибки и узкий NUL port. Контролируемая POSIX-style NUL view не считается native Linux evidence. Cleanup fault regression сначала дала **1 failed**, `security-input-cleanup-red-20261203.xml`: foreign replacement оставлял предыдущую owned alias; после исправления она сохраняет foreign identity и убирает остальные owned entries. Эта unit fault injection не выдаётся за настоящий symlink test. Initial quick до этой регрессии — **38 unit / 35 corpus / 898 selected PASS**, `release-0.10.1-security-input-capture-quick-final-20261203.json`; окончательный reviewed quick — **38 unit / 35 corpus / 899 selected PASS**, без errors/skips, guards PASS, одно прежнее limits warning, `native_complete=false`, `release-0.10.1-security-input-capture-quick-reviewed-final-20261203.json`. Сохранены все 306 frozen project files; точная реконструкция исходного security test допускает только helper import и input context, SHA256 `90485a8131d6614dd346dbb8864f60ec823a340823317efda9b6b2cb0788b2e7`, прежние LF и все assertions сохранены. Новые helper/suite — 138/243 строки, без изменения runtime/EXE.

Actual uniformly folded push command теперь содержит 39 targets, включая весь новый input suite; post-documentation run сохраняется в `release-0.10.1-security-input-capture-push-post-documentation-final-20261203.json`. Native Linux результат исправленной серии ещё не получен. Отложенная default-ask диагностика с тремя RED cases сохранена побайтно вне checkout: `C:\Users\Lich\AppData\Local\Temp\opencode\deferred-default-ask-diagnostics-k49jr2qw\manifest.json`; исходный public test восстановлен точно. Это не установленная причина Windows FRAGMENTS-отказа и не принятое исправление.

**Security input серия подтверждена на native Linux.** Exact-source push `47063574008`, job `144104783435`, на `bbafb49680da9e8bf32fe50b6133723da8a6c774`: **2870 PASS / 8 deselected**, без failures/errors/skips. Исполнены все три security test files, 28 исходных capture comparisons, настоящие relative aliases для 27 входов, узкий NUL input, исправленные независимые POSIX host probes и ownership-safe cleanup regression. Evidence: `push-security-inputs-bbafb49-p6w75u_m/diagnostic.json`; SHA256 скачанного quick-log `9f26da1f6c67a7870483a06ee444616f21adcd0b49b862096237014f898aeab9` — локальный digest, не официальный artifact digest. Окончательный 39-target Windows folded command дал **2878 PASS**, без ошибок/пропусков. Прежний `c760bf4` результат **85 failed / 2705 passed / 8 deselected** сохранён, не переименован. Это scoped evidence, `native_complete=false`, не complete/release acceptance.

**Default ask: восстановлена и проверена диагностика, не заявлено исправление причины.** Все три owned файла восстановлены из проверенного deferred manifest; public test отличается от исходного только tracing context и failure messages. Настоящий второй/default-composition agent, запрос `take_damage`, budget 6000, строгие MAP/FRAGMENTS и unchanged-project assertions сохранены. Три контролируемых `search_error/search_empty/fragments_empty` случая сначала дали **3 failed**, `default-ask-diagnostics-red-20261203.xml`: исходное исключение не сохраняло причину/нулевые counts. Это воспроизведение недостаточной диагностики, не исторического Windows root cause.

Test-only helper делегирует настоящие fragment/search/policy/open вызовы, сохраняет bindings, counts, ошибки, до/после scan-filter и полный synthetic answer только в сообщении проваленного assertion. Обёртки ставятся на отдельные атрибуты и восстанавливаются; чужое module state не откатывается. Event limit ограничивает только trace, не genuine delegation. Дополнительный RED **1 failed**, `default-ask-scan-policy-diagnostics-red-20261203.xml`, выявил отсутствие actual cached-scan port evidence: нынешний search использует `_path_access_allowed/_filter_project_scan_entries`, а не `can_read_project_path` внутри обхода. Это пробел diagnostic helper, не найденная причина пропажи FRAGMENTS. Сохранён и промежуточный `default-ask-diagnostics-expanded-20261203.xml` (**1 failed / 15 passed**) с неверным ожиданием старого scan port; corrected focused — **16 PASS**. Проверяются настоящий неизменный ответ/IO, полное восстановление bindings, чужое module state, отказ при несоответствии registered globals, идентичность return/exception, лимит и полный synthetic failure payload.

Окончательный `context.ask` quick — **104 unit / 213 corpus / 82 selected PASS**, без errors/skips, guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-default-ask-diagnostics-quick-expanded-final-20261203.json`. Прежний 81-case quick сохранён отдельно. Public-test SHA256 `6ae78e6f3df3ff84a82aadfb9fdedd47097e762e964371dc54aaf2e3e8f0b0e5`, исходные LF и обе строгие проверки сохранены. Frozen files, runtime IO, доступы, generic observers, installed EXE и native exclusions не изменены. Workflow теперь включает 41 target: добавлены весь diagnostic suite и исходный default-composition node; post-documentation actual scalar report — `release-0.10.1-default-ask-diagnostics-push-post-documentation-final-20261203.json`. Его результат подтверждается отдельно; scoped GREEN не объясняет прежний Windows отказ.

**CI routing диагностики: сохранён отказ, покрытие усилено.** Первый actual 41-target folded run дал **1 failed / 2894 passed**, без skips/errors; `release-0.10.1-default-ask-diagnostics-push-post-documentation-final-20261203.json` сохранён как FAIL. Отказ принадлежит старому routing guard, который запрещал default-composition node при прежнем ограниченном public-IO push scope, а не MAP/FRAGMENTS или новому helper. Теперь guard по-прежнему требует четыре настоящих public IO/link probes и дополнительно требует одновременно strict default node и diagnostic suite. Две мутационные проверки удаляют по одному target только из private workflow-копии и требуют отказ с именем отсутствующего target. До исправления guard эти случаи вместе с исходным guard дали **3 failed**, `default-ask-workflow-routing-red-20261203.xml`; после исправления `quick --module context.ask` с обоими context/public файлами и verification-profile tests — **104 unit / 213 corpus / 108 selected PASS**, без errors/skips, guards PASS, одно прежнее limits warning, `native_complete=false`; `release-0.10.1-default-ask-diagnostics-workflow-quick-final-20261203.json`. Никакое исходное MAP/FRAGMENTS, policy или полное сравнение не удалено; историческая Windows причина всё ещё неизвестна. Повтор actual 41-target post-documentation scalar сохраняется отдельно в `release-0.10.1-default-ask-diagnostics-workflow-push-post-documentation-final-20261203.json`, не заменяя failed report.

**Точный Linux push `ab92ae2` — FAIL, причина нового отказа установлена.** Run `47069568783`, job `144125202446`: **5 failed / 2884 passed / 8 deselected**, без errors/skips, 232,90 с. Все пять случаев останавливаются до fragment/search: настоящий default agent возвращает `unavailable`, Godot не найден, diagnostic `calls=[]`. Это отсутствие engine dependency в прежнем push-job, а не воспроизведение исторического Windows ответа с MAP без FRAGMENTS. Evidence и проверенный индекс пяти уникальных nodes: `push-default-ask-diagnostics-ab92ae2-ehquur50/{diagnostic.json,failure-index.json}`; local quick-log SHA256 `58cec45cd82b5867cb29b691da6b434b1a1c66df021ddb184a34c3b3c3984745`, не официальный artifact digest. Windows actual 41-target run на этой серии дал **2897 PASS**; failed Linux evidence сохранён отдельно и не переименован в успех.

**Quick CI получает настоящую закреплённую зависимость.** Перед неизменной 41-target командой добавлена установка в `runner.temp` того же `Godot_v4.6.3-stable_linux.x86_64`, URL и archive SHA256 `d0bc2113065e481c9c2c2b2c37daa4e8be3fe9e27f0ab9ab0b6096e9a37907f3`, что уже используются полным Linux gate. SHA256 проверяется до распаковки; обязательны executable check, настоящий `--headless --version` и обе environment variables. Новый routing guard до изменения workflow дал **1 failed**, `default-ask-godot-preparation-red-20261203.xml`. Девять private-copy мутаций требуют отказ при отсутствии/поздней установке, другом checksum, распаковке до проверки, отсутствии executable/version probes, каждой environment variable и извлечении в исходники вместо временной папки. Все прежние routing и strict MAP/FRAGMENTS assertions побайтно сохранены. Production, default composition, observer, frozen bytes, installed EXE и native scope не меняются; runtime rebuild не требуется. Scoped quick и post-documentation actual 41-target run сохраняются отдельно в `release-0.10.1-default-ask-godot-preparation-quick-final-20261203.json` и `release-0.10.1-default-ask-godot-preparation-push-post-documentation-final-20261203.json`; результаты подтверждаются после завершения.

**Scoped GREEN для engine-preparation серии:** `quick --module context.ask` с diagnostic suite, всем исходным public-test файлом и verification-profile tests — **104 unit / 213 corpus / 118 selected PASS**, без errors/skips; guards PASS, одно прежнее limits warning, `native_complete=false`. Report `release-0.10.1-default-ask-godot-preparation-quick-final-20261203.json`. Это Windows execution с настоящим явно заданным Godot, не доказательство Linux установки; actual folded command и точный native push проверяются отдельно.

**Полный gate не отправляется повторно из-за сетевого отказа waiter.** Full для точного `ab92ae233e9e11a2d498fb8d3a3cbc5fa34f1a12` запрошен один раз 3 декабря 2026 в `08:46:44.379509+00:00`, run `47069625705`. Первый waiter завершился `URLError`, не результатом CI. Ожидание только существующего run возобновлено по прежней receipt; recovery journal `full-native-ab92ae2-waiter-recovery-20261203.json`. Не считать transport error провалом/успехом полного gate и не dispatch заново; этот gate не включает последующую CI-dependency правку.

**Pinned engine подтверждён на exact-source Linux.** Push commit `c7c5246e4b821d9dbc79109df00982c35102ef00`, run `47072830640`, job `144136356206`: **2899 PASS / 8 deselected**, без failures/errors/skips, `native_complete=false`. Настоящий installation step успешно проверил `godot.zip: OK` и выполнил `4.6.3.stable.official.7d41c59c4`; diagnostic suite и исходный strict default-composition node прошли. Evidence: `push-pinned-godot-c7c5246-970hzjdx/diagnostic.json`; local downloaded-log SHA256 `920bc60b373e6511c877e8b84dc198793c050a253744545f59ac16f1c727ee51`, не официальный artifact digest. Windows actual 41-target command дал **2907 PASS**. Это scoped GREEN, не полный gate; прежние пять отказов `ab92ae2` и необъяснённый исторический Windows MAP-without-FRAGMENTS не переименованы в исправленную root cause.

**A2 file-refactor: separator metadata отделены от case-only identity.** Для 13 точных pinned inputs по ADR-0109 переносятся только объявленные `absolute`/`dest_absolute` в reference hits либо обоих prepared file lists. Упорядоченные action/resource/destination carriers и suffix проверяются явно, включая `.import` companion. Полные manifest/catalog/observation pins и типизированный input обязательны; genuine find/prepare и неизменённый observer выполняются первыми. Reverse roundtrip возвращает весь observation. Исходное полное сравнение с POSIX metadata дало **13 failed**, `judge-a2-refactor-path-capture-red-20261203.xml`; initial connected combination — **234 PASS**. Восемнадцать deliberate snapshot/raw-bytes/hash/diff/count/reference/companion/directory payload corruptions по-прежнему роняют исходное полное сравнение. Opaque paths и error text не переносятся; malformed carrier/root/suffix/separator, неизвестный input и изменённая provenance отвергаются.

Тринадцать отдельных unadapted host executions измеряют genuine absolute paths и физическую identity до normalization, actual raw bytes/SHA256, отсутствие destination, повторную одинаковую подготовку и неизменные snapshots; BOM/CRLF/invalid UTF-8 остаются точными raw bytes. Промежуточный expanded run сохранён как **1 failed / 357 passed**, `judge-a2-refactor-path-capture-focused-20261203.xml`: новая host-проверка ошибочно читала `allow_self` вместо настоящего `allow_self_edit`; исправлен только test input lookup. Final `quick --module assistant.judge` с новым suite и всем исходным A2 reference file — **8 unit / 74 corpus / 358 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`. Report: `release-0.10.1-judge-a2-refactor-path-capture-quick-final-20261203.json`. Два inputs `file_refactor-case-only`/`file_refactor-directory-case` запрещены в separator helper и остаются обязательными в full: destination casing нельзя исправлять separator transport.

Все **236 frozen A2 files** побайтно равны HEAD. В original reference test разрешены только новый import и локальный transport/roundtrip; все source/corpus proofs, прежний action transport и полное equality сохранены. SHA256 original test `a5bf1107238efa6c7158dee82c31027c41cf713b6d3f7829e6272f76cda82d7f`, старый/новый CRLF — 0. Production, generic observer, frozen answers, native exclusions, mandatory security tests, installed EXE и два посторонних UID неизменны; rebuild не нужен. Workflow добавляет новый suite к прежним source/corpus proof targets, всего **42 targets**. Actual post-documentation report: `release-0.10.1-judge-a2-refactor-path-capture-push-post-documentation-final-20261203.json`; scoped Windows GREEN и separator model не являются native Linux GREEN или полным acceptance.

**A2 refactor metadata подтверждены на exact-source Linux.** Commit `6a990584139387090b88fffbd0d30249922fedc4`, run `47077803152`, job `144153506406`: **3036 PASS / 8 deselected**, без failures/errors/skips, `native_complete=false`; genuine pinned Godot installation/checksum/version подтверждены. Evidence: `push-a2-refactor-path-6a99058-6jwc5_5x/diagnostic.json`; local downloaded-log SHA256 `4fa1c45e03097b8c88734c20c53763a819589fedb09c6f570e8ea2c542c10e54`, не официальный artifact digest. Это только 13 metadata inputs и отдельные unadapted host probes; два case-only inputs остаются обязательными отдельно.

**Full `ab92ae2` завершён FAIL; waiter не перезапускается.** Уже существующий run `47069625705` для точного `ab92ae233e9e11a2d498fb8d3a3cbc5fa34f1a12` завершился после same-receipt recovery. Windows offline: **2 failed / 11839 passed**, native: **111 PASS**; Linux offline: **41 failed / 11786 passed / 14 deselected**, native: **113 PASS**, без native skips. Индекс `native-evidence-47069625705-qs86mhbn/failure-index.json` сохраняет все 43 узла: Windows public ask и genuine diagnostic; Linux 24 history, 15 A2, 2 project casing. Official evidence ZIP digests проверены; кандидаты не приняты и не установлены, Linux server artifact отсутствует. Это исторический exact-source gate, не результат более поздних source repairs; оба полных gate остаются FAIL.

**Default ask: Windows alias-root причина воспроизведена настоящим IO.** Полный failure trace показал short root `RUNNER~1` при long canonical root `runneradmin`: genuine open/индекс работали, но scan filter удалял все записи. На текущих исходниках `scan-root-short-alias-red-20261203.json` воспроизвёл **1 row через long root / 0 через distinct physical 8.3 root**, без изменения проекта. `_ScanPolicyContext` уже доказывал input/absolute/canonical root identities в `_canonical_dirs`, но `_rel_dirs` знал лишь canonical spelling. Единственная runtime-правка инициализирует relative cache всеми уже доказанными root keys. Политика, classifier, reparse checks и per-entry IO не меняются; две initial realpath операции и ноль дополнительных для обычных entries сохранены.

Шесть permanent genuine junction/POSIX-symlink root/ancestor regressions сначала дали **6 failed**, `scan-root-aliases-red-20261203.xml`; пять source-transition regressions — **5 failed** до добавления строгого inverse, `scan-root-alias-source-proof-red-20261203.xml`. Connected source/security combination — **42 PASS**. Исторические source endpoints и pins не переписаны: inverse возвращает reviewed foreign-drive endpoint, затем прежнюю цепочку. Exact one-line byte reconstruction: **102839 bytes**, SHA256 `4cb523dc91722950caab0d18757cd750dca8bb66412e56e1525d66b7d2c76427`, все **1964 CRLF** сохранены; text-patcher потерял CR только на изменённой строке, guarded byte restoration проверил полную идентичность остальных bytes. Whitespace check использует прежние default checks плюс `cr-at-eol`, без изменения Git configuration.

Два genuine default-agent materialization tests проходят исходный strict MAP/FRAGMENTS node с настоящим aliased temporary root. Положительный вариант проходит; deliberate legacy-cache fault воспроизводит успешный MAP без FRAGMENTS и zero-row scan. Промежуточные новые test defects сохранены: **2 failed** из-за `contextmanager` wrapper globals (`default-ask-real-root-alias-focused-20261203.xml`), затем **1 failed / 1 passed** из-за pytest suffix после diagnostic JSON (`...-focused-corrected-20261203.xml`). Исправлены только introspection через `__wrapped__` и JSON-prefix decoding; final `default-ask-real-root-alias-final-20261203.xml` — **2 PASS**. Query, budget 6000, complete genuine IO и исходные assertions неизменны.

`quick --module project_text.read --module project_text.search --module project_text.tree --module context.ask` с source/security/context/routing/provenance tests — **194 unit / 286 corpus / 306 selected PASS**, без ошибок/пропусков; guards PASS, одно прежнее limits warning, `native_complete=false`. Два xunit2 `record_property` warnings информативны; native 8.3 proof записывается отдельно от junction/POSIX evidence. Report: `release-0.10.1-scan-root-alias-quick-final-20261203.json`. Routing RED — **3 failed / 2 passed**, `scan-root-alias-routing-red-20261203.xml`; workflow теперь включает оба новых suite, всего **44 targets**, и private-copy mutations требуют их присутствия. Actual post-documentation report: `release-0.10.1-scan-root-alias-push-post-documentation-final-20261203.json`; до завершения запуска он не является PASS.

**Windows candidate выявил отдельный security blocker и не установлен.** External build `release-0.10.1-scan-root-alias-build-20261203`, request `release-0.10.1-scan-root-alias-build-request-20261203.json`: **30367614 bytes**, SHA256 `d0da6668eb22d1cdaa8ced9351b4593b50daacd6869f01927126affe63e6700c`, source identity до/после совпала. Private six-case genuine MCP probe сохраняет project/outside snapshots и требует history denial. Прежний installed EXE: **5 failed / 1 passed** (`scan-root-alias-packaged-old-red-20261203.xml`), новый candidate: **3 failed / 3 passed** (`scan-root-alias-packaged-candidate-20261203.xml`). Все три ask режима (canonical, junction, distinct real 8.3 TEMP) восстановлены; два прежних alias FRAGMENTS failures исчезли. Но все три MCP search проверки обнаружили разрешённый `Addons/other/hidden.gd` при default denied addons: ported `PathPolicy.is_addon` проверяет case-sensitive prefix. Это отдельный существующий security defect, не тестовая ошибка; ожидаемый запрет не ослабляется. Кандидат остаётся quarantined; установленный EXE по-прежнему `afb8eb5299fd5b4beea2bc1d7c4898ecfcba3ce6e19415b7efb90a6f9a6026ec`. Ни partial ask GREEN, ни полный source quick не являются принятием кандидата.

**Root-alias checkpoint сохранён, а не объявлен релизом.** Actual 44-target command завершился **3059 PASS**, без ошибок/пропусков, `native_complete=false`; report `release-0.10.1-scan-root-alias-push-post-documentation-final-20261203.json`. Семь source/test/docs paths закоммичены и отправлены в `development` как `047d544aa1054f57f33c0bd41cc51c5a3b219093`, remote HEAD сверён. Source digest перед commit совпал с report; installed EXE не изменён из-за отдельного MCP blocker. `scan-root-alias-packaged-boundary-index-20261203.json` сохраняет оба exact-binary результата, hashes и два настоящих distinct 8.3 proofs; failed search assertions не ослаблены. Нового полного native acceptance ещё нет.

**Case-sensitive PathPolicy исправляется у владельца kernel, без изменения fixture answers.** Permanent `test_path_policy_case_identity.py` воспроизвёл **28 failed / 17 passed** (`path-policy-case-red-20261203.xml`): reserved addon/history names теряли роль при смене регистра, а Windows agent identity не сохраняла независимость capability flags. Шесть настоящих CLI/MCP read/search checks используют genuine default ports, файлы и unchanged snapshots; два uppercase Addons поиска реально выдавали закрытый snippet, хотя read уже отклонялся независимым IO boundary. Исправление ограничено тремя predicates: reserved первый компонент сравнивается независимо от регистра; agent identity использует native `normcase`, не глобальный case-folding POSIX путей. Unknown agent root остаётся fail-closed; own-agent и other-addon capabilities не выдают друг друга. Similar/nested public names остаются доступны. Kernel endpoint: **4225 bytes**, SHA256 `ccaf728493e6945a281efa776e67c50e4b9b4ed52229db4a0047408169190e0b`, LF сохранены. Workflow добавляет только этот security suite, всего **45 targets**, без новых exclusions.

**Exact-source Linux root checkpoint подтверждён, не повторно запущен.** Existing automatic push `047d544` — run `47086420792`, job `144183592368`: **3051 PASS / 8 deselected**, без failures/errors/skips, `native_complete=false`. Evidence `push-scan-root-047d544-tm28u99v/diagnostic.json`; quick-log SHA256 `e59dea7cd67a9a21eb3ffd896d5919b0b044ee3976221dc34fa64cd0c81f9df7` локальный, не official artifact digest. Настоящие POSIX aliases и unchanged strict default ask проверены; это scoped push, не полный gate.

**Получен и установлен конкретный исправленный Windows EXE.** Ограниченный dependent quick `release-0.10.1-path-policy-case-quick-20261203.json` — **194 unit / 286 corpus / 73 selected PASS**, без ошибок/пропусков, guards PASS с одним прежним limits warning; `native_complete=false`. Он включает все 45 новых case/capability проверок и существующие write/MCP/index boundaries. Один новый candidate собран в `release-0.10.1-path-policy-case-build-20261203`; неизменённый six-case packaged probe — **6 PASS**, затем после установки тот же probe на фактическом `python/dist/godot_agent_server.exe` — **6 PASS**, без ошибок/пропусков. Оба runtime defects закрыты на настоящем EXE: canonical/junction/distinct 8.3 ask содержит FRAGMENTS, search не выдаёт запрещённый Addons snippet. Direct protected reads по-прежнему denied. Итоговый EXE: **30366932 bytes**, SHA256 `314f157b2aa4f140f8829b54bac13ac84ce4cd673eb6254c2b546b7304a4cba6`.

Установка имеет pre-effect `journal.json`, проверенный backup прежнего `afb8eb5299fd5b4beea2bc1d7c4898ecfcba3ce6e19415b7efb90a6f9a6026ec`, atomic replacement и `installation.json` в `release-0.10.1-path-policy-case-install-20261203`. Hash пользовательского mmorpg EXE и PID/start identity listener порта 5000 до/после совпали; HTTP startup и управление этим сервером не выполнялись. Build/quick/installed checks относятся к `047d544` + working-tree identity `a00a2c6a3ca1501d36798ac25406d53baf296990f34930237d3c967c968a6aa5`, с одинаковыми runtime/kernel bytes; последующее обновление только этого журнала не переименовывает их в clean-commit/full acceptance. Quarantined предыдущий candidate и все RED сохранены; новый установленный файл — scoped checkpoint, не принятый релиз.

**Exact-source `646b3e0` проверен; полный run завершён, ожидание закрыто.** Automatic scoped Linux push `47091041493`, job `144199740737`: **3096 PASS / 8 predefined host deselections**, без failures/errors/skips, с настоящим pinned Godot; это не full. Единственный уже запрошенный full `47091128653` завершился **FAIL** 3 декабря 2026; evidence собран один раз в `native-evidence-47091128653-_vupyv_y`, оба official ZIP digests проверены. Windows job `144200061287`: offline **12042 PASS / 6 setup errors**, без assertion failures; native/live **111 PASS**. Linux job `144200061672`: offline **12000 PASS / 28 failed / 6 setup errors / 14 predefined host deselections**, native/live **113 PASS**. Предварительные native/archive/Mint stages Linux прошли. Оба отчёта `native_complete=false`; aggregator FAIL не отдельный дефект. CI binaries не приняты; Linux executable artifact отсутствует. Это текущий exact-source результат, не исторические 43 отказа `ab92ae2`.

Конечный индекс `native-evidence-47091128653-_vupyv_y/failure-index.json` сохраняет точные nodeids, исходные log hashes и четыре группы без переименования результатов:

| Группа | Windows | Linux | Состояние после разбора |
|---|---:|---:|---|
| `security/test_scan_root_aliases.py`, три теста × root/ancestor | 6 setup errors | 6 setup errors | Недостающая изоляция поколения reference-registration; локальный RED → GREEN ниже, полный gate не переобъявлен |
| `engine_cache/test_history_reference.py::test_history_corpus` | 0 | 24 failed | Открыто; проверить различия хранения/захвата отдельно от runtime |
| `judge_a2/test_reference.py::test_native_parity`, case-only и directory-case | 0 | 2 failed | Открыто; не подменять проверкой separator metadata |
| `project/test_project_tools_casing.py`, commit и rollback_failure | 0 | 2 failed | Открыто; реальные case-sensitive filesystem effects требуют отдельного разбора |

**Общий setup collision воспроизведён и исправлен только в тестовом окружении.** Новый `test_scan_root_alias_isolation.py` запускает исходные root-alias tests с чужим legacy parent: до правки получены те же **6 setup errors** с `legacy parent already bound: minilich` (`root-alias-generation-red-20261203.log`). Root-alias suite теперь использует существующую autouse `isolated_chat_native_generation`; production `bind_parent` и все исходные security/FRAGMENTS assertions неизменны. Регрессия требует исполнения всех шести root/ancestor cases и восстановления чужого объекта/его атрибутов, а не удаления конфликтующей проверки. Focused combination с прежними conflict/restoration tests — **19 PASS**, без failures/errors/skips (`root-alias-generation-green-20261203.xml`). Новый suite включён в scoped push и защищён existing missing-target mutation test; всего **46 targets**. Это test/tooling-only правка: установленный EXE `314f157b…` не меняется и не пересобирается.

Bounded `quick` по этой test/tooling правке — **58 PASS**, без failures/errors/skips; layers/limits/contract/security PASS, одно прежнее limits warning и два информативных xunit2 warnings. Report `release-0.10.1-root-alias-generation-quick-20261203.json`, `native_complete=false`; проверены исходные boundary cases, foreign-parent regression, strict binding/restoration и CI routing с private-copy mutation. Последующая запись только фактического результата в журнал не требует повторного broad quick и не превращает working-tree report в clean-commit full.

**Следующее действие:** сохранить проверенную изоляцию в development и сверить remote HEAD; затем разбирать **24 history + 2 A2 + 2 project casing** из этого конечного индекса. Не запускать новый full до точечных воспроизводителей и не повторять завершённый collector. Frozen inputs/observations/source proofs, pins и mandatory assertions сохраняются. Full/release/artifact и применимая manual/provider-приёмка всё ещё обязательны; Linux binary и final ZIP не приняты. Пользовательские серверы/браузеры не останавливать, protected порт 5000 не занимать. Никакой публикации или переноса в main без владельца.

Ручные сценарии и ожидаемые результаты вынесены в [чеклист перед релизом](release-manual-checklist.md); это не выполненная приёмка и не замена оставшимся автоматическим gate.

### Регрессионный минимум запроса

- **Холодный запуск:** медленная готовность, старый refresh, отмена/повторный вход и видимая настоящая ошибка — [dock](../tests/py/live/test_cold_start_dock.py), [установленный EXE](../tests/py/live/test_installed_server_start.py).
- **Новая навигация после ошибки:** старое уведомление исчезает сразу; progress и ошибка текущей попытки не теряются — [настоящий dock/HTTP](../tests/py/live/test_loading_notification_dock.py), [точная однострочная ревизия](../tests/py/panel_tf/test_loading_notice_inputs.py).
- **Полная подсказка ввода:** browser/API, русский/английский, узкая панель, обе темы/увеличенный шрифт; Enter/Shift+Enter — [компоновка](../tests/py/live/test_input_hint_layout.py), [клавиатура](../tests/py/live/test_enter_to_send.py).
- **DeepSeek после маркера:** завершённые полные кадры без лишнего ожидания; генерация, stale/incomplete JSON и необъяснённая высота не принимаются — [pipeline](../tests/py/browser/test_deepseek_settle_latency.py), [Chrome layout](../tests/py/live/test_deepseek_list_completion.py).
- **Постоянный живой ввод:** сохранённый `0` не отключает ввод, checkbox отсутствует; keyboard diff, Unicode/новые строки без отправки, route/fallback guards — [dock](../tests/py/live/test_arena_dock_settings.py), [клавиатурные события](../tests/py/live/test_deepseek_keyboard_mirror.py), [HTTP](../tests/py/panel_tf/test_deepseek_delivery.py).
- **Godot API:** missing/same/changed version, полный ClassDB, ошибка/повтор, bounded gzip и неизменённая авторизация — [dock](../tests/py/live/test_api_cache_dock.py), [security](../tests/py/security/test_api_cache_transfer.py).
- **Библиотекарь:** первое построение; create/edit/move/delete, внешняя same-size/same-mtime правка, свежие main/semantic-факты без лишнего разбора; повреждённый индекс, отказ refresh и очистка снимка — [публичный ask](../tests/py/context/test_librarian_freshness.py), [изоляция](../tests/py/security/test_librarian_index_views.py), [EXE](../tests/py/live/test_installed_server_start.py).

Для новых задач: воспроизведение на текущей версии → владелец и потребители → красный регрессионный случай → минимальная правка → тот же зелёный случай и профильный `quick`. Запись проверять во временном проекте. После сдачи удалять закрытую строку из очереди: результат остаётся в тесте и коммите, а не в параллельном журнале. Этот минимум не заменяет полный native gate и ручные проверки настоящих сайтов.

## 1. Ручные сценарии на сайтах моделей

- **Проверить:** диапазоны чтения, создание/изменение сцены, ресурс, Input Map и перенос скрипта с UID по листу D137; отдельно наблюдать обычные busy-turn/Enter/Qwen-сценарии при воспроизведении жалобы.
- **Последний результат:** соответствующие изолированные Godot/HTTP-регрессии проходили. Подтверждённого закрытия всех пяти сценариев на настоящем сайте в текущей версии нет.
- **Блокер:** тестовая страница и synthetic backend не доказывают поведение авторизации, DOM и ответа реального провайдера.
- **Следующее действие:** выполнить пять сценариев с обычным подтверждением, записать результаты по номерам; запись и откат делать только во временном проекте.

## 4. Самый первый холодный запуск Windows

- **Воспроизведение:** в прежнем совместном прогоне Windows-кандидат не создал endpoint за 45 секунд после запуска из Godot. Точный источник жалобы на совершенно первый вход не доказан.
- **Последний результат:** изолированный повтор и installed-EXE panel → standalone проходили. В трёх инструментированных запусках процесс создавался за 3,81–3,85 секунды; это не измерение времени до готовности endpoint. Отдельная доказанная ошибка отмены/повторного входа исправлена сохранением исходного 110-секундного deadline и не объясняет автоматически первый случай.
- **Блокер:** нет измеренного повторения первоначального сбоя.
- **Следующее действие при повторении:** снять времена от клика до создания процесса, endpoint и готовности `/init` на холодном запуске. Не увеличивать тайм-аут без измерения.

## 5. Исторический сбой стартовой авторизации API

- **Воспроизведение:** в прежнем временном проекте перед экспортом был одиночный HTTP 403 на `/project/api_cache_status`; последующий HTTP 413 большого экспорта был отдельным дефектом.
- **Последний результат:** в актуальном реальном dock/HTTP-сценарии status возвращает 200. Исправление 413 проверено исходным `quick` (140 случаев), свежим Windows-кандидатом и установленным EXE (141 случай без пропусков), включая большой API и сохранение версии после panel → standalone. Общий HTTP-лимит и авторизация не изменены.
- **Блокер:** точная причина исторического 403 не установлена, воспроизводимого повторения нет.
- **Следующее действие при повторении:** снять фазу готовности, наличие токена и project/profile identity без раскрытия секрета. Не ослаблять авторизацию и не повышать общий лимит.

## 6. Полная приёмка перед main и релизом

- **Проверяемая версия 2 декабря 2026:** `8a57a23f4c562e47750797d4b7c8977e30b15fee`; перед запуском локальная и удалённая `development` совпали. По запросу пользователя проводились только тесты и диагностика, без исправлений продукта, тестов или workflow, слияния и публикации. Отдельная среда: Python 3.11.16 с точными CI-зависимостями, Godot 4.6.3, Chrome/Driver 158.0.8127.88. Локальный source fingerprint `458f0c28af0c3dc4c601d49f2e0f00cc019bbf69833de9e0966d1459d01178b2` включает предварительную запись этого плана и два прежних untracked UID. Windows EXE SHA256 `2a67a4ed2a44a6ca79dc61a6506e74c54b8f06b8eaa07e2d3e1cbd3f4d60b033`. Исходники и EXE во время проверок не менялись.
- **Итог:** полный допуск **не получен**; локальный `full`, оба native CI job и `Strict verification` завершились неуспешно. Контрольные `quick` ниже этого не отменяют.

| Проверка | Фактический результат | Ограничение |
|---|---|---|
| Локальный `tools/verify.py full` | layers/limits/contract/security прошли; discovery и 7 модульных корпусов не прошли | Полный отчёт — `full-windows-8a57a23-20261202.json` |
| Общий offline-набор | pytest code 3 при collection, **ни один тест не выполнен** | Observer proof из раздела 2; проверка не отключалась |
| Локальный Windows live-набор | **99 passed / 3 failed**, без skips | Updater и два console-сценария; это результат именно первого полного запуска |
| Дополнительные offline-группы | **7495 passed / 1217 failed / 73 errors / 3 skipped**; 45 попыток для 351 файла | Не полный gate и не замена провалившемуся общему сбору. В 73 errors входят 72 setup-ошибки и одна ошибка collection. `test_scene_deps_facts.py` остаётся неисполненным; отдельная группа `python/modules/project_ops` пуста, pytest code 5 |
| Контроль Windows console | Оба неизменённых теста прошли на базовом CPython 3.11.16 с теми же зависимостями | Venv-launcher создаёт два процесса и другой PID; базовый интерпретатор — один. Не доказательство поломки shutdown продукта и не исправление полного gate |
| Контроль Chrome autodetect | Неизменённый тест прошёл без внешнего `GODOT_AGENT_CHROMEDRIVER_PATH` | Его fixture очищает только Chrome path, а ожидает отсутствие также driver path; исходное падение сохранено |
| Windows CI `full-windows` | Кандидат собран; runner остановился на `'charmap' codec can't encode characters` | Тестовые группы не запущены, verification JSON отсутствует; artifact содержит только EXE |
| Linux CI `full-linux / build-and-test` | **18 passed / 1 failed**, без errors/skips, native pytest code 1 | Updater timeout; последующие archive/install/rollback, Mint и complete Linux full не выполнялись |

**Блокеры по причинам, а не по количеству параметризованных падений:**

1. **Windows/Python 3.11 test helpers:** 1188 failures и 72 setup errors повторяют `WindowsPath.is_junction` в `tests/py/{context,project,engine_cache,judge_a1,judge_a2}/observations.py`. Прямые вызовы найдены в тестовых helpers, не в production-коде. Нужно согласовать их с объявленной CI-средой, не ослабляя проверку ссылок. Это одна повторяющаяся несовместимость, не 1260 отдельных дефектов продукта.
2. **Полный collection и исторические доказательства:** первоначальные collection/scope, четыре native semantic-расхождения и восемь Python byte/pin-отказов исправлены отдельными сериями выше. Новый полный набор исполнился с 74 отказами; после него A3 report metadata закрыты отдельной серией, semantic judge и другие контрактные расхождения ещё не закрыты. Нельзя обновлять frozen bytes или обходить collection hook ради зелёного статуса.
3. **Discovery:** 13 папок не предоставляют `MODULE` по R-05. Полный список в JSON; среди них `engine_kb.api_cache_refresh`, где manifest пока TODO. Это не тот же путь, что уже проверенный нативный экспорт ClassDB через HTTP.
4. **Модульные корпуса:** не прошли `assistant.judge`, `context.ask`, `editing.split_gd`, `editing.split_py`, `engine_kb.class_api`, `verification.api_check`, `verification.check`. Наблюдались расхождения JSON/action, порядка ссылок, cache fallback и доступности Godot; причины и корректный контракт ещё нужно установить, эталоны не изменялись.
5. **Остальные offline-расхождения:** index/binding из раздела 8; cold-start module composition, split scan/plan/native inventory, три README/CLI-ожидания. Все node ID, сообщения и пути JUnit перечислены в `failure-inventory.json`; это не заключение, что все найденные расхождения — новые продуктовые регрессии.
6. **Updater fixture и Linux gate:** `test_addon_update_ui.py` копирует updater/release notes, но не `agent_theme.gd`, который updater preload-ит; на Linux в логе parse error, на обеих ОС тест завершился timeout. Пока это указывает на неполный тестовый комплект, а не доказывает поломку поставляемого updater. В Linux workflow также остаётся assertion на 18 случаев при реально собранных 19; он не был достигнут. Состав нужно проверить, не просто менять счётчик.
7. **Права и изоляция среды:** три security skips вызваны WinError 1314 при создании symlink. Console launcher и внешняя driver-переменная отдельно проверены контролями выше; полный запуск всё равно неуспешен. Windows CI encoding остаётся самостоятельным блокером.
8. **Неисполненное:** complete Linux gate с archive/install/rollback и Mint, пять настоящих Qwen-panel сценариев раздела 1 и применимые ручные проверки остаются открыты. Synthetic backend, локальная Chrome-страница и отдельные контроли их не заменяют.

- **Доказательства:** [CI run 46875478832](https://github.com/zzzlichzzz/Godot_agent/actions/runs/46875478832), head SHA проверен; оба artifact ZIP и job logs сохранены локально. Корень локальных результатов — `C:\Users\Lich\AppData\Local\Temp\opencode\`: `full-windows-8a57a23-20261202.json`, `offline-diagnostics-8a57a23-20261202\summary.json` и `failure-inventory.json`, `console-basepython-quick-20261202.json`, `chrome-autodetect-clean-env-quick-20261202.json`, `full-ci-46875478832\`. В Linux ZIP только `tests.xml` (19 случаев); в Windows ZIP только кандидат EXE. Источники и бинарник проверены на неизменность; числа разных запусков не суммировать как один успешный набор.
- **Следующее действие:** согласовать порядок устранения перечисленных блокеров, затем повторить оба полных native gate на точной версии. Перед выпуском отдельно нужны release-проверки точных артефактов и ручная приёмка по [development.md](development.md). Этот этап не давал разрешения исправлять код, переносить в `main` или публиковать релиз.
- **Защита ветки:** GitHub API 1 декабря 2026 подтвердил `main.protected=false`. Владелец отдельно включает обязательный **Strict verification** и защиту от обхода; YAML сам по себе не запрещает прямой push. Предположение о необходимости первого PR для ручного full не подтвердилось: 2 декабря API принял dispatch существующего Verification на `development` без изменения `main`.

## 7. Конкретный внешний MCP-клиент

- **Последний результат:** stdio, bundled executable и границы preview/approval/rollback проверялись автоматикой; подключение в конкретном стороннем MCP-клиенте остаётся отдельной проверкой.
- **Блокер:** тест протокола не доказывает показ diff человеку и получение согласия интерфейсом выбранного клиента.
- **Следующее действие перед заявлением поддержки клиента:** подключить его по [инструкции](clients.md), проверить чтение, показ предпросмотра, отказ и подтверждение записи/откат на временном проекте. Автоматическую интеграцию во все клиенты не обещать.

## 8. Прежние соседние падения index/binding

- **Воспроизведение:** расширенный `quick` пункта 6 получил 263 passed/3 failed: `test_policy_denied_files_are_skipped_not_indexed` и `test_minimal_project_index_is_repeatable` в `tests/py/code_intel/test_symbol_index.py`, а также `test_production_bootstrap_and_profiles_do_not_import_binding` в `tests/py/browser/test_browser_runtime_binding.py`.
- **Последний результат:** все три отдельно воспроизведены без правок в архивной копии исходного `f89c591a022fccc0cc6482851bf6eeaf4250744a`. В первых двух `skipped=[]` вместо ожидаемых запрещённых addon-путей; в третьем AST-проверка требует import непосредственно внутри `JudgeRead.judge`, но получает 0. Отдельный профильный `quick` установленного EXE прошёл: 256 случаев без пропусков, `context.ask` 104 unit/213 corpus, `assistant.write` 49 unit/10 corpus; `native_complete=false`. Кандидат и установленный файл сверены по SHA256, публичный ask проверен после внешней правки/удаления во временном проекте. Неудачный расширенный прогон остаётся неуспешным; тесты и pin не изменялись.
- **Блокер:** старые ожидания и фактическое поведение соседних владельцев не согласованы доказательством. Это не разрешение обходить их в полном gate.
- **Следующее действие:** отдельно установить владельца расхождений и подтвердить корректное поведение/регрессию, сохранив исторические факты. Перед `main` обязательны полный набор и устранение этих падений; профильный прогон текущего исправления ограничен реальным `context.ask`, HTTP/dock и установленным EXE.

## Где результаты закрытых работ

Подробные протоколы исправлений, сборок и перенумерации выпуска сохранены в [PROGRESS до этой очистки, commit f62e1e5](https://github.com/zzzlichzzz/Godot_agent/blob/f62e1e50676b006eb2f4f7e938eab14f74c4295f/docs/PROGRESS.md). Например: `git show f62e1e5:docs/PROGRESS.md`.

Более ранняя таблица этапов переноса доступна в [снимке e0e0758b](https://github.com/zzzlichzzz/Godot_agent/blob/e0e0758bd58da147c0f8eca818fde26f3514fcca/docs/PROGRESS.md). Старые «следующие шаги» и SHA256 в этих снимках — исторические свидетельства, не текущая очередь или идентификаторы установленной сборки.
