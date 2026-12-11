# Открытые проверки

Здесь незавершённые проверки (воспроизведение, последний результат, блокер и следующее действие) и компактный регрессионный минимум. Порядок разработки и приёмки — в [development.md](development.md), идеи без воспроизведённого дефекта — в [future.md](future.md).

## Интеграция release/0.10.4 в development — 11 декабря 2026

По запросу владельца перенесён `release/0.10.4` (`2a11ab66`) в development
(`93f60002`) с приоритетом релизных MCP-исправлений. Graphics/Modeling и static-raster
rollback сохранены: 240 защищённых feature-файлов совпадают с development-базой.
При финальной сверке источник продвинулся до `d7536fa8`: этот дополнительный commit
о локальных overrides связанных сцен также включён отдельным merge checkpoint.
Приведённые ниже 110 source cases относятся к первому checkpoint `9fa3c8b2`, а не
к повторной проверке новых исходников. Его installed Windows EXE прошёл 26 native
cases без ошибок/пропусков; свежие сборки и overrides-регрессии выполняются отдельно.
Повторный source `quick` после `d7536fa8` прошёл: 74 unit, 8 corpus и 122 выбранных
случая без ошибок/пропусков, включая реальные Godot-регрессии instance overrides,
повторной композиции и Node3D ports. Новый Windows EXE собран из этих исходников,
SHA256 `3741c8f81751c3533876502f7a9567225c6a22bac0ad288031c57a1b880c645f`;
его 920 embedded inputs совпали с runtime sources. Installed-проверка этой сборки
прошла: 29 MCP/update native cases и два packaged Graphics/Modeling smoke без ошибок
и пропусков. Точный Linux artifact получен из source `66f27a79`: SHA256
`1b0e3928fd1a3346c2b423e108a36feb5372fc6d5e2e83ce50d04c3443f86779`, mode `100755`.
Все 920 embedded inputs обеих сборок совпали с объединёнными runtime sources.
MCP использует релизные delegated consent, local editor context, installation lease,
scene composition и Node3D position persistence; optional feature bridges сохранены.
Предел `assistant_turn.max_turns` — релизные 8, не прежние development 32.

При настоящем Godot/MCP-прогоне обнаружен также дефект самого release: селектор
PackedScene ссылок принимал массив `edit_resource.target` за строковый путь узла и
падал с unhashable list до preview. Селектор теперь ограничен scene actions; новые
тесты сохраняют отказы для внутренних узлов инстанса и reparent. После исправления
scoped `quick` для `assistant.write`, `editing.rollback`, `deployment.updates` прошёл:
76 unit, 14 corpus и 110 выбранных случаев без ошибок/пропусков, включая source MCP
preview/reject/stale/apply/rollback с неисполняемым project-local plugin canary.

Сохранены development missing-helper guard и release progress/shutdown updater;
fixture прогресса проверяет существующий, но некорректный helper, а не обходит guard.
Новая точная обратимая composition proof восстанавливает исходные branch endpoints
entry/updater; исторические manifests, business goldens и pins не переписывались.

Native patch [48825277089](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48825277089)
для `08e393b0` завершился **FAIL**: Windows — 210 выбранных PASS, Linux — 208 PASS / один
FAIL в fixture прогресса. POSIX запускал дочерний процесс для некорректного helper,
а тест проверял ошибку до его завершения. Ожидание теперь охватывает и launcher, и
PID в прежнем пятисекундном бюджете; требуются ровно одна ошибка и отсутствие
активного helper. Production updater и missing-helper guard не менялись. Локальный
`quick --module deployment.updates` прошёл: два unit, шесть corpus и два native
теста без ошибок/пропусков. Повторный native patch
[48829338018](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48829338018)
для `66f27a79` прошёл на обеих платформах: Windows — 210, Linux — 209 выбранных
случаев без ошибок/пропусков, все guards и проверки трёх владельцев также PASS.
Linux candidate установлен и проверен в CI до упаковки; полученные байты сверены
с SHA256 этого отчёта. Предыдущий провал не переобъявляется успехом; candidate
artifact на нём не был опубликован.

Полный gate **не пройден**: отдельно воспроизведены старые development tool-count/
capture-inventory/current-source-pin долги и release capture для прежнего
`scene_property_adapter.gd`; CLI-only readiness в selfcheck также требует отдельного
исправления. Смешанный широкий запуск остаётся FAIL и не заменяется scoped PASS.
Синхронизация артефактов завершена в `36863d8a`. Точная проверка committed SHA256
через [48833149008](https://github.com/zzzlichzzz/Godot_agent/actions/runs/48833149008)
с `reuse_run_id=48829338018` прошла на обеих ОС: общие guards выполнены заново,
совпадающие owner/selected tests переиспользованы только при точном совпадении
поведения, состава проверок, окружения и бинаря; оба отчёта `patch_complete=true`.
Локальная development-папка fast-forward обновлена до этого commit после повторных
clean/ref/process checks. Три проверки именно установленного в ней EXE прошли без
ошибок/пропусков: packaged Graphics, Modeling и MCP preview/reject/stale/apply/rollback
с project-local plugin canary. Все 920 committed embedded inputs совпали с исходниками;
игнорируемые локальные файлы сохранены и не включались в сборки.
Main, другие ветки, их ручные проекты и чужие процессы не изменялись. Следующее
действие — отдельно исправить перечисленные capture/tool-count/readiness долги и
получить полный gate; scoped patch PASS не заменяет full и не является допуском
к main или релизу. Итоговый `full` исходного integration checkpoint ещё не получен.

## Native pixel-animation workspace — 8 декабря 2026

В detached worktree G015 создан отдельный `graphics.animation`: timeline и playback
32×32 RGBA, frame editing/history, текущие previews, scoped MCP-consent для AI draft
и транзакционная четырёхфайловая публикация. File publication для анимации по умолчанию
выключена; опубликованные PNG/ресурсы Godot прошли импорт и rollback на установленном
Windows EXE. Общее поведение остаётся в native editor, а серверные решения и операции
над кадрами — в отдельном модуле; существующий static Graphics workflow сохранён.
Публичные правила: [animation-workspace.md](animation-workspace.md), архитектурное
решение: [ADR-0130](adr/0130-pixel-animation-workspace.md).

Установленные проверки на Windows / Godot 4.6.3 прошли: native timeline/export
roundtrip, native MCP consent/apply/refresh/undo/redo/revoke, и replay artist attempt 10
с пятью отдельными кадрами, захваченными прямо с native canvas во время playback.
`tools/verify.py quick --module graphics.animation` с этими тремя live tests — `ok`:
989 файлов архитектурных стражей, шесть известных limit warnings, 44 tool contracts,
security guards, 28 animation unit cases, live-corpus readiness и три выбранных теста
без пропусков. Installed EXE SHA256:
`4db68209abd2dda74b1243085677d10d65443a70e347b7076b2aa082c9e1d143`.
Это scoped development verification, не full/release acceptance. После сборки свежего
кандидата из integrated sources установленный EXE и кандидат сверены по SHA256; native
timeline, MCP и attempt-10 replay повторно прошли из integration worktree.

Независимые попытки 01–10, три ревизии последней попытки, feedback и provider/replay
failures сохранены вне checkout в `../artist-trials-20261208/`. В попытке 10 artist
открыл исходный референс и PNG-ревизии, описал обнаруженные проблемы, сделанные после
просмотра изменения и ограничения; он не использовал Godot/MCP. Хост отдельно проверил
оригинал и все пять native canvas captures во время playback и считает результат
удовлетворительным для компактной 32×32 анимации. Вывод опирается на согласованные
кадры/тайминги, но не на непрерывную видеозапись или внешнее пользовательское одобрение.
Замеченная ранее рассинхронизация выбранного кадра и его свойств исправлена и покрыта
native probe. `native_complete: false` ожидаемо для профиля `quick`; это scoped
development verification, не full/release acceptance. Код проверяется в изолированной
development worktree; staged Modeling/docs и другие посторонние изменения должны
остаться вне animation commit. Перед публикацией требуются выборочная фиксация только
animation changes и сверка remote HEAD согласованной ветки.

## Слияние релизных исправлений в development — 7 декабря 2026

Владелец явно подтвердил конечную ветку `development`, с сохранением новых
Graphics/Modeling возможностей и без изменения `release/0.10.1`. Используется
прежняя integration-worktree и единственная ветка переноса; новые ветки не созданы.
Объединены опубликованный кандидат `c6c0a6dc` и development
`75066f8517ebab2c1a917b0b9e756889dd16c850`. Release-исправления включены до
`5c0edd1ca20a2ecf18eeb0a089325a8eea881730`; сама release-линия не обновляется.
Это интеграция в линию разработки, не допуск в main или выпуск.

Новые mesh-intent/topology, rigid animations, transactional GLB, indexed texture
handoff, native/MCP continuation, Graphics silhouette/wide-canvas сохранены.
Независимая трёхсторонняя сверка подтвердила 86 входящих путей; отдельно проверены
полный auto-merge progress, бинарная сборка и тестовая оркестрация. Остальные
изменения ограничены pruning fix, его регрессиями и обновлением frozen development
anchor до полного `75066f85`. Исторические goldens, entry/server pins и отдельные
consent/preview/confirm/WAL/conflict/rollback не ослаблялись. Отчёт:
`reports/verification/merge-development-75066-composition-and-archive.json`.

Оба Modeling-блокера предыдущего checkpoint теперь имеют воспроизведение и проверку:

- **Pruning:** реальное чтение старого completed draft меняло только atime;
  сравнение всего `lstat` ошибочно сохраняло файл при переходе через целую секунду.
  `_file_identity()` исключает время чтения, но сохраняет identity, permissions,
  размер, write/birth metadata и reparse attributes. Проверки одинакового payload,
  completed status/age и отсутствия intent остаются. Детерминированные тесты сначала
  воспроизвели отказ; после исправления pruning/safety/atomic/contention — 59 passed.
  Новый pruning suite содержит 14 случаев, включая foreign-change/WAL refusal.
- **Native MCP budget:** холодный packaged MCP запускался после освобождения native
  fixture и расходовал её 30-second rendezvous. Только тестовая оркестрация теперь
  инициализирует принадлежащий fixture MCP до запуска native, пишет connection
  marker до fixture-ready и закрывает клиент при startup/native failure. RPC,
  native watchdog, budget/consent/replay и остальные limits не увеличивались.
  Четыре orchestration-регрессии, настоящий native budget и pruning — 19 passed;
  все три async-action случая повторены в финальном профиле ниже.

Windows EXE собран из combined sources Python 3.11.16 / PyInstaller 6.21.0.
Проверены прежний SHA256, внешний install intent/backup до замены и built/installed
byte equality в `development-release-merge-build-20261207-01` под approved temp.
Установлен только integration-worktree EXE: SHA256
`c485b9ee687df9f10f0652458be6c0c984f6d4fa880835e932144fccc10e0180`,
31 114 871 байт. Все 874 packaged Python/editor/contract inputs совпадают с текущими
sources, включая оба scene-примитива и pruning fix. Linux не пересобран и не
принимается как соответствующий текущим источникам.

Scoped quick выполнены последовательно, на стабильных sources/binary, с реальными
Godot 4.6.3 и явно установленным EXE. Guards и все выбранные owner module/unit/corpus
checks прошли. Количества — отдельные selections, не суммарное число уникальных
тестов; отчёты находятся в `reports/verification/`:

| Область | Результат | Отчёт |
|---|---|---|
| Chat/write/context/scenes, mixed packages, continuation/receipt, Control.position и source proofs | 664 passed | `merge-development-75066-core-win32.json` |
| Шесть Modeling owners, pruning/recovery, safety, animation/GLB/topology, MCP continuation/security, static export | 233 passed | `merge-development-75066-modeling-win32.json` |
| Graphics silhouette/wide canvas, packaged readback/transfer/comparison, native consent/Undo | 127 passed | `merge-development-75066-graphics-win32.json` |
| Настоящие native async/budget, export/GLB/texture, safety/precision, packaged runtime, installed scripted scenes и start/responsiveness | 51 passed | `merge-development-75066-native-installed-final-win32.json` |

В этих четырёх профилях нет failures/skips; каждый сохранил пять limits warnings
и `native_complete=false`. Порт 5000 был свободен перед installed launch checks;
чужие процессы не останавливались. Предварительный native selection дал 47 passed
и один skip, поэтому **не принят**: ручной `test_actual_external_mcp_native_modeling`
требует специально подключённого внешнего MCP-клиента. Финальный автоматический
selection задан отдельно; этот ручной сценарий и real-provider/game acceptance
не объявляются пройденными. Предыдущий Graphics `DRAW_….INTENT.tmp` diagnostic
debt также остаётся: нынешние проверки прошли, причина старого отказа не доказана.

До main/релиза остаются full, оба native CI gate, соответствующие Linux/Windows
артефакты и обязательные ручные сценарии. Публикация в development не заменяет их.
Основной checkout development содержит три пользовательских документа и два
untracked UID, а Godot продолжает использовать эту папку. Их байты сохранены;
checkout и работающие сервисы не переключаются. Обновление development на GitHub
выполняется из integration-worktree без force; локальную папку следует обновлять
после закрытия редактора и сохранения собственных изменений.

## Forward-port: release 5c0edd1c и development da51878e — 7 декабря 2026

**Статус: кандидат обновлён, общий допуск заблокирован двумя Modeling-сценариями.**
Обновляется только `forward/release-fixes-into-development-20261204` в прежней
изолированной worktree. Включена development-история до
`da51878e02381284ac997f92ccd0596f56282da2`; release-исправления перенесены с
`cherry-pick -x` до `5c0edd1ca20a2ecf18eeb0a089325a8eea881730`.
Shared development/release, их рабочие копии и чужие сервисы не изменялись;
новые ветки не создавались. Это checkpoint кандидата, не merge в development.

Сохранены новые Modeling safety/UV/schema-5 editable topology и Graphics
revision comparison/local-batch guards. Qualification остаётся условным
математическим свидетельством, не renderer acceptance или разрешением ремонта.
Из release перенесены Control.position persistence, строгая terminal-card
граница, cold replay isolation, hermetic proof readers и native evidence checks.
Build содержит **оба** `core/modeling_scene_io` и `core/scene_property_adapter`.
HTTP mode scopes, gateway Graphics/Modeling methods, отдельные consent/preview/
confirm, WAL/conflict/rollback сохранены. Runtime HTTP в этом refresh не менялся.

Независимая трёхсторонняя сверка от опубликованного `1ab893ac` подтвердила
170 путей; 12 proof/test/parser/build/progress исключений рассмотрены отдельно,
оба артефакта исключены. Отчёт:
`reports/verification/forward-da518-5c0edd-independent-composition.json`.
После этой сверки отдельно изменена только deep-input тестовая фикстура,
описанная ниже, и добавлена эта запись. Исторические goldens/pins не ослаблялись:
общий task/release-workflow переход обращается один раз, обе независимые
проверки сохранены; development anchor — полный `da51878e`.

Windows EXE собран Python 3.11.16 / PyInstaller 6.21.0 и установлен только в
integration-worktree с проверкой старого SHA256, внешними backup/install intent
в `release-forward-build-20261206-08` и built/installed byte equality.
SHA256 `63f16d1579062fe7c02e9e05a678d404031cd17f8b1ea4ac6e0e340855bef525`,
31 002 344 байта. Проверены 860 упакованных Python/editor/contract inputs,
включая оба scene-примитива и safety API; точное совпадение с исходниками:
`reports/verification/forward-da518-5c0edd-installed-archive.json`.
Ни release-built, ни development-built EXE не подменял объединённую сборку.
Linux здесь не пересобирался и не принимается как соответствующий новым sources.

Scoped quick выполнены последовательно, с неизменными repository/MCP timeout,
реальными Godot 4.6.3, offline Chrome/ChromeDriver и установленным EXE.
Во время каждого профиля sources/binary не менялись. Количества ниже — отдельные
selected suites, не суммарное число уникальных тестов или selfchecks:

| Область | Фактический результат | Отчёт в `reports/verification/` |
|---|---|---|
| Chat/write/context/scene owners, proofs, parser/receipt/continuation, Control.position, local Chrome/native controls | 781 passed, 1 platform case deselected; guards и owners OK | `quick-forward-da518-5c0edd-core-final-win32.json` |
| Graphics revision comparison/security, workspace atomic/contention, packaged MCP/native consent/Undo | 54 passed; 178 owner-unit, 4 corpus cases и guards OK | `quick-forward-da518-5c0edd-graphics-win32.json` |
| Modeling safety/UV/editable mesh/binary64, native/packaged boundaries | **290 passed, 2 failed**; все шесть owners module/unit/corpus и guards OK | `quick-forward-da518-5c0edd-modeling-final-win32.json` |
| Установленный EXE: scripted scenes separate/mixed package, start/responsiveness | 4 passed; guards/owners OK, свободный порт 5000 | `quick-forward-da518-5c0edd-installed-win32.json` |

Первый core launch имел неверные пути двух тестов и завершился без selected
tests; повтор использовал настоящие `tools/test_frozen_capture_sources.py`
и `browser/test_reference_inputs.py`. Первый Modeling профиль имел 12 unit
failures до вызова safety API: фикстура использовала Python-3.14 JSON decoder
для глубины 16385, которую штатный Python 3.11 decoder отвергает. Тест и API
сверены с frozen development. Фикстура теперь строит **тот же** вложенный список
итеративно, не меняя recursion limit; отдельный тест проверяет точные 16385
уровней и leaf 0. Все 41 adversarial tests прошли; в повторном профиле все
103 safety owner-unit cases прошли. Runtime и protective limits не менялись.

**Открытые блокеры; повторный Modeling профиль остаётся FAIL:**

1. `test_modeling_safety_workspace.py::test_prunes_only_old_completed_drafts_before_preparing_new_one`:
   старый rejected draft один раз не удалился. Отдельный повтор прошёл, причина
   пока не установлена. Исходники store и теста совпадают с frozen development;
   это не доказательство отсутствия runtime дефекта. Перед исправлением снять
   payload/status и оба `lstat` вокруг точной проверки prune, сохранив foreign-edit
   safeguards; не подменять отказ или assertions ради зелёного результата.
2. `test_modeling_async_actions.py::test_whole_png_completion_and_available_native_mcp_budgets[budget]`:
   повторно воспроизведён TimeoutError; native log содержит missing
   `mcp-connection.marker` и SCRIPT ERROR. В сохранённом fixture native-ready был
   в 00:08:17.361, fixture-ready — 00:08:17.413, connection marker появился только
   в 00:08:47.544, уже после native 30-second rendezvous. Это данные о границе
   синхронизации, не доказанная причина медленного запуска или успешный budget
   сценарий. Тест, native probe и их лимиты не менялись. Свидетельства сохранены
   вне checkout: `forward-da518-modeling-refusal-evidence-20261207-01` под approved
   temporary directory; отдельный результат — `forward-da518-5c0edd-modeling-targeted-win32.xml`
   (1 passed, 1 failed). Следующее действие — воспроизвести время initialize/
   resource и rendezvous на тех же источниках, не повышая таймауты и не ослабляя
   budget/consent/replay checks.

Прежний Graphics `DRAW_….INTENT.tmp` diagnostic debt ниже также не закрыт:
в текущем Graphics selection не повторился, runtime fix по догадке не добавлялся.
Все quick имеют `native_complete=false`; сохранены пять limits warnings.
Это не full/Linux/release/real-provider/game acceptance. Историческая успешная
приёмка release относится к её sources/artifacts, не к этому combined tree.
**До согласованного merge в development** закрыть оба Modeling блока, выполнить
соответствующие scoped повторы и ручной dock/provider/game путь. Публикация
checkpoint в существующий forward branch не означает такого допуска.

## Forward-port: release 7ad757cd и development cfa8cc1d — 6 декабря 2026

Обновляется только существующий кандидат
`forward/release-fixes-into-development-20261204` в его изолированной worktree.
Включена история development до
`cfa8cc1dde25dd0a70dc456562c4870c15604fce`; release-исправления перенесены с
`cherry-pick -x` до `7ad757cdd6169976879a968f708225ec1b66f9a7`.
Shared `development`, `release/0.10.1`, ручная release-копия, чужие рабочие файлы
и сервисы не изменялись; новая ветка не создавалась. Это подготовка к будущему
согласованному merge в development, а не выполненный перенос в shared development.

Сохранены Graphics/Modeling, включая диагностику поверхностей, материалы/метровые
UV, opt-in static-group export, точные region masks и атомарный region transfer.
Из release добавлены инертная проекция scripted-scene зависимостей, компактное
продолжение без повторной передачи задачи и module-owned mixed-package очередь.
Известные стадии пакета продвигаются по настоящим COMMITTED receipts без нового
запроса модели; каждая запись всё равно требует собственного preview/confirm.
Stop, отказ и durable rollback закрывают хвост. Исходные game scripts не исполняются
при подготовке сцен, а изменение зависимости до confirm даёт отказ без эффектов.

Конфликты объединены по владельцам, а не заменой файлов одной из веток:

- HTTP сохраняет оба mode-consent scope, Graphics limits, compact continuation,
  отдельное read-согласие и защиту действующего ticket от чужого ID/chat; `after`
  передаётся только для committed package. ToolSpec и сгенерированный контракт
  сохраняют maximum 32, Modeling/Graphics fields и закрытый receipt-bound `after`.
- Updater сохраняет release background worker. Из development добавлен только
  точный missing-helper guard до `_job` и внешних эффектов. Историческая пара
  security pins сохранена; новая пара разрешена только для точных updater/worker
  hashes. Отдельный обратимый source overlay и mutation tests сохраняют goldens.
- Frozen development anchor обновлён до `cfa8cc1d`; прежние entry/server pins
  не ослаблены. Независимая трёхсторонняя сверка прошла для 105 путей; отдельно
  рассмотрены progress, EXE, updater/security, HTTP и объединённый ToolSpec/contract.
  Development является предком кандидата; unresolved entries и tracked `examples/`
  отсутствуют. При проверке gateway сохранены Graphics/Modeling методы.

Windows EXE собран из объединённых исходников Python 3.11.16 / PyInstaller 6.21.0
и установлен только в этой worktree. Built/installed SHA256 совпадает:
`1414ab929dd93e3431012b078d16dfb8e3aa5b9aff4b86c906f6ca7e32590d11`,
30 885 701 байт. Проверены 843 упакованных Python/editor/contract inputs — точное
совпадение с текущими исходниками. Предыдущий EXE, install intent и build output
сохранены вне checkout в `release-forward-build-20261206-07` под approved temporary
directory. Ни release-built, ни development-built EXE не использован вместо сборки
объединённых исходников.

Финальные scoped `quick` выполнены последовательно ограниченными группами, без
увеличения repository timeout 900 секунд и MCP timeout 30 секунд. Каждый профиль
прошёл layers/limits/contract/security и выбранные owner module/unit/corpus checks;
limits сохраняет четыре предупреждения. Все девять профилей проверили один source
fingerprint `1fd35153b59ab5c752eee68a5efc99072ecec7d0105a342878cda95a0e239cb7`
и указанный EXE. Во время прогонов sources/binary не менялись. Отчёты находятся в
`reports/verification/`; результаты выбранных тестов приведены раздельно, без
суммирования с selfchecks, промежуточными повторами или историческими прогонами:

| Область | Результат | Отчёт |
|---|---|---|
| Chat, mixed package, task/read/receipt, scene/security | 227 passed | `quick-forward-cfa8-7ad-core-win32.json` |
| Exact source/reversal/mutation proofs, paired updater security, verification tooling | 593 passed | `quick-forward-cfa8-7ad-proofs-win32.json` |
| Parser regressions, controlled wait и настоящий локальный Chrome | 175 passed, 1 platform case deselected | `quick-forward-cfa8-7ad-parsers-win32.json` |
| Graphics integration/security, packaged MCP, native consent/Undo, frozen Sonic assets | 103 passed | `quick-forward-cfa8-7ad-graphics-win32.json` |
| Modeling/AI/consent/compiler, malformed DTO security, real rendering/export | 58 passed | `quick-forward-cfa8-7ad-modeling-win32.json` |
| Packaged Modeling bytes/runtime, native diagnostics/static publication, frozen chest assets | 9 passed | `quick-forward-cfa8-7ad-modeling-boundaries-win32.json` |
| Installed scripted scenes: separate proposals и mixed package, WAL/conflict/canary/rollback/tail closure | 2 passed | `quick-forward-cfa8-7ad-installed-scenes-win32.json` |
| Installed process restart: точный rollback и отказ после чужой правки | 2 passed | `quick-forward-cfa8-7ad-installed-restart-win32.json` |
| Real Godot panel continuation/read controls, updater отказ без эффектов, editor/Undo | 9 passed | `quick-forward-cfa8-7ad-native-win32.json` |

Дополнительно именно установленный EXE прошёл **2 launch/responsiveness tests**
на Godot 4.6.3: `forward-cfa8-7ad-launch-win32.xml`. Порт 5000 был свободен перед
запуском; чужие процессы не останавливались. Другие installed checks использовали
свои disposable projects/state и owned ephemeral ports. Local Chrome использовал
изолированный HTML и offline ChromeDriver, не реальный аккаунт DeepSeek.

Предыдущие ошибки не переписаны как успех. Старый большой selected-test прогон
достиг 900-секундного лимита и оставил только свои fixture children; cleanup был
ownership-checked. Предварительный mixed-package pytest отдельно прерван внешним
120-секундным harness timeout. Старые prompt-assertions исправлены под принятый
compact-continuation контракт: цель отправляется один раз, остаётся локально,
продолжение содержит только последний COMMITTED metadata без тел файлов; binding,
consent, replay refusal и точный rollback сохранены. Изолированные packaged MCP
initialize timeout прошли при последовательных прогонах без повышения лимитов.

**Открытый диагностический долг:** прежний Graphics aggregate
`quick-forward-12e860-098-graphics-win32.json` зафиксировал один `not_found` на
обычном `draft_read` с отсутствующим `DRAW_….INTENT.tmp`. Он не повторился в focused
rerun и текущем полном Graphics selection, но причина не установлена. Проверены
source и compiled archive: `_atomic` уже использует уникальный `mkstemp`, fsync,
replace и cleanup только своего staging; reusable staging не найден. Таймауты и
assertions не ослаблялись, runtime-fix без воспроизведения не добавлялся. При повторе
нужно сохранить полный ответ, owned fixture/state и process ownership до cleanup,
затем воспроизвести межпроцессную последовательность read/recovery в disposable state.

`native_complete=false`: это scoped Windows acceptance, не full/Linux/release gate
и не ручная live-provider/game приёмка. Старый ручной FAIL в release-копии остаётся
открыт. **Следующее действие перед согласованным merge в development:** сверить
новые refs, выполнить реальный dock/provider mixed-package replay с отдельными
подтверждениями и проверить игровой запуск; Graphics diagnostic debt не считать
исправленным только из-за зелёного rerun. Все результаты ниже относятся к своим
историческим снимкам и рабочим копиям.

## Forward-port: release 7cd9b31a и development 9dd71fc3 — 6 декабря 2026

Обновлён тот же кандидат `forward/release-fixes-into-development-20261204` в
изолированной worktree. В него перенесены release-коммиты `5c579d23`, `34e9598e`
и документация `7cd9b31a` с `cherry-pick -x`; release-built EXE не импортировался.
Также включена история development до
`9dd71fc39d14fcd4ef5d64b627c4ba70bb6a5ae0`, включая Graphics skill 1.3.1 и диагностику
защищённых локальных правок. Shared `development` и `release/0.10.1`, чужие
рабочие файлы, процессы и артефакты не изменялись; новая ветка не создавалась.

Совместимость проверена отдельно: сохранены все 19 неизменённых методов gateway
из development, включая Graphics/Modeling; два намеренных отличия — релизный
offline-cache-first запуск и безопасное чтение текущего selected chat. Чужой read
ID/chat отвергается без поглощения действующего read ticket; канонический terminal
frame сохраняет DONE перед отдельной action-карточкой. Continuation использует
исходную задачу и одноразовый chat/receipt-bound ticket, не заменяя отдельного
read-согласия, preview и подтверждения каждой записи. Все семь новых development
путей совпадают с frozen Git-снимком; остальные runtime-изменения проверены
трёхсторонним сравнением с прежним кандидатом и release. Tracked `examples/` нет.

Новый внешний continuation source-proof сохраняет исторические goldens и точные
байты до/после изменения `agent_panel_part2.gd`, воспроизводится из frozen Git и
отвергает мутации. Development source-proof anchor обновлён до `9dd71fc3` без
ослабления entry/server pins. HTTP-регрессии проверяют отдельный второй preview,
реальную запись только после confirm, replay/expiry/chat/receipt/pending/envelope
отказы, финальную очистку, rollback и лимит восьми подтверждённых шагов.

Свежий Windows EXE собран из объединённых исходников Python 3.11.16 / PyInstaller
6.21.0 и установлен только в этой worktree. Built/installed SHA256 совпадает:
`7084e8aa27c13c6a09b7caeb51450dac109de3e5d9e5c0ce7d2fa08d2d65df75`,
30 795 802 байта. Предыдущий EXE, install intent и build output сохранены вне
checkout в `release-forward-build-20261206-02` под approved temporary directory.

Итоговый scoped quick на стабильном дереве — **PASS: 851 passed, 1 platform case
deselected**, без ошибок или skips. Layers/limits/contract/security и module/unit/
corpus шести владельцев прошли; limits сохранил четыре предупреждения. Включены
parser/HTTP/security, source/native facts, headless Godot continuation/read controls,
packaged Graphics/Modeling, restart/WAL/rollback на owned ephemeral ports и примеры
из frozen внешних снимков. Отчёт:
`reports/verification/quick-forward-development-9dd71-release-7cd9-win32.json`.
Отдельные проверки запуска установленного EXE из Godot и отзывчивости — **2 passed**;
`reports/verification/forward-9dd71-launch-win32.xml`. Ранее занятый чужим release
сервером порт 5000 не освобождали принудительно; к этому прогону он был свободен.
Эти два случая не включены в число 851; отдельные промежуточные прогоны не суммируются.

`native_complete=false`: full/Linux/release и настоящий browser/provider continuation
не приняты. **Следующее действие после публикации:** перед согласованным переносом
кандидата в `development` сверить новые refs и выполнить ручной dock/provider replay
исходной задачи с отдельным согласием на чтение и подтверждением каждой записи.
Все результаты ниже относятся к своим историческим снимкам и рабочим копиям.

## Открытая ручная проверка релизной копии

**Ближайший ручной шаг:** проверить через панель release-копии реальный ответ DeepSeek из `MyLog.txt`: после первого подтверждённого preview агент должен продолжить исходную задачу, а каждую следующую запись снова показать отдельным preview. Записать отдельно время ответа модели и паузу после ответа. Не считать синтетический HTTP-smoke или проверку запуска заменой теста настоящего сайта модели.

### Уточнение ручного сценария из release 28d5774e

**Ближайший ручной шаг:** проверенный Windows-кандидат установлен; повторить в новом чате панели этой release-копии задачу на маленькую игру: два скрипта, сцена с ними и назначение главной сцены. Подтверждать каждый preview и проверять не только наличие файлов, но и запуск игры. Записать отдельно генерацию модели и обработку после ответа. До успешной ручной проверки прежний FAIL остаётся открытым.
### Дополнение ручного сценария из release 7ad757cd
**Ближайший ручной шаг:** на установленном проверенном mixed-package Windows-кандидате повторить в новом чате панели этой release-копии задачу на маленькую игру: два скрипта, две сцены с ними и назначение главной сцены одним пакетом. Подтверждать каждый preview; между известными стадиями не должно быть новых запросов к модели. Проверять не только наличие файлов, но и запуск игры. Записать отдельно генерацию модели и обработку после ответа. До успешной ручной проверки прежний FAIL остаётся открытым.
### Дополнение ручного сценария из release 9cca804c

**Ближайший ручной шаг:** на установленной исправленной сборке повторить в новом чате панели этой release-копии задачу на маленькую игру с Label счёта: скрипты, сцена и назначение главной сцены одним пакетом. Подтверждать каждый preview обычным «Принять»; между известными стадиями не должно быть новых запросов к модели. Уже принятые скрипты не удалять. Старый остановленный пакет не возобновляется. Проверять не только наличие файлов, но и запуск игры. До успешной ручной проверки прежний FAIL остаётся открытым.
### Дополнение подготовки из release 8eb62db3

**Ближайший шаг:** подготовить v0.10.1 к GitHub Releases: полные native Windows/Linux проверки точного кандидата, актуальные поставляемые сборки, platform ZIP/manifest/SHA256 и release-профиль. Ручной сценарий создания игры одним запросом владелец подтвердил; это не закрывает остальные обязательные ручные сценарии. Работа только в `release/0.10.1`, без переноса в `main`, тега или публикации.
### Дополнение подготовки из release 5c0edd1c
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


## Текущий refresh кандидата до development 8ec8b2b6 — 5 декабря 2026

В ту же ветку `forward/release-fixes-into-development-20261204` добавлена вершина
`8ec8b2b6350f3e3bedc1b5d035163013ecd0f268`; release fixes сохранены. Новое изменение
Graphics вводит замороженную маску локальной правки и persisted feedback. Добавлены
unit/integration/security проверки, включая packaged MCP и native Godot/HTTP.
Source-proof anchor и facts используют frozen снимок `8ec8b2b6`; **508 source/native-facts
тестов прошли**. Свежая Windows-сборка, установленная только в этой worktree,
совпадает с output: SHA256
`45d175c0c68ccd61332feaa36b56666c22761d4f143c470935e7631a76f0d0d9`, 30 781 104 байта.
Scoped quick и live-запуск установленной версии ещё выполняются; их результаты
записаны ниже. Первый scoped quick завершился fail: во время параллельного
обновления дерева source-stability обнаружила изменения и Graphics corpus дал
одно расхождение `undo.can_redo`; после стабилизации отдельный replay Graphics
corpus прошёл 4/4. Неуспешный отчёт сохранён как историческое свидетельство и не
считается приёмкой.

Повторный scoped quick на стабильном дереве — **PASS: 677 passed, 1 platform
case deselected**; layers/limits/contract/security и module/unit/corpus шести
выбранных владельцев прошли без ошибок. Отчёт:
`reports/verification/quick-forward-development-8ec8b2b-stable-win32.json`;
`native_complete=false`.
Запуск установленного EXE из Godot и проверка отзывчивости — **2 passed**;
порт 5000 был свободен до тестов. SHA256 установленного EXE совпадает со
сборкой: `45d175c0c68ccd61332feaa36b56666c22761d4f143c470935e7631a76f0d0d9`
(30 781 104 байта).

Аудит merge-base `991bbedc` подтвердил сохранение 67 путей release-интеграции,
четыре изменённых source-proof пути проверены отдельно, 31 новый development-путь
совпадает с `8ec8b2b6`. Изменёнными с обеих сторон были только `docs/PROGRESS.md`
и Windows EXE; исходная история development в журнале сохранена. Конфликтов и
tracked `examples/` нет. Следующий шаг — проверить refs, создать merge-коммит и
отправить только эту ветку-кандидат. Shared `development` и `release/0.10.1`
не изменялись; full/Linux/release и ручная browser/provider приёмка не заявлены.

## Промежуточная приёмка снимка development 0b306b7d — 5 декабря 2026

В единственной изолированной ветке `forward/release-fixes-into-development-20261204`
включена полная история development до `0b306b7d`, сохранив пять release fixes.
Merge-base был `991bbedc`; 26 development-only путей совпали с новым development,
пересечение изменений — только `docs/PROGRESS.md` и собранный Windows EXE. Локальная
`examples/` не добавлена в Git. Общие `development` и `release/0.10.1` не изменялись.

После обновления source-proof anchor и трёх фактов GDScript до точного frozen Git
снимка `0b306b7d` source/native-facts проверки прошли: **508 passed**. Scoped quick
на объединённом дереве — **669 passed, 1 platform case deselected**, без ошибок;
layers/limits/contract/security и module/unit/corpus у шести владельцев прошли.
Отчёт: `reports/verification/quick-forward-development-0b306-win32.json`.
Установленный только в этой worktree Windows EXE: SHA256
`aa4d94eb3b913e934f59a74ca031329b3c6ad05d321d30078cd0aa183ed07638`, 30 777 921 байт.
Тесты установленного EXE из Godot и отзывчивости запуска — **2 passed**; порт 5000
был свободен. `native_complete=false`; это не full/Linux/release-приёмка и не ручной
browser/provider acceptance.

Эти результаты относятся только к `0b306b7d`. После них `development` продвинулась
до `8ec8b2b6`; см. отдельную текущую запись выше. Они не являются приёмкой нового
снимка.

## G014 — картина по референсу 128×64 — 7 декабря 2026

Стандартный 2D/Sonic/source-edit цикл закрыт по решению пользователя;
V001/G011 сохранён как его наиболее удачный неплохой результат. Анимация
ещё не реализована. Узкая поддержка 128×64 и wide-tile 64 вошла в существующий
`graphics.editor`, без расширения согласия 32/300, freshness, masks/WAL/Undo,
PNG-edge 256 и transport caps; старые холсты по-прежнему имеют tile ≤32.

Свежий Windows-кандидат и установленный EXE проверены на раздельных временных
проектах: packaged128×64/8192positions, реальный автоматизированный Godot consent,
protected manual pixels, Apply/Undo/Redo r3/r4/r5. Complete scoped quick —
**266 unit / 4 corpus / 235 selected PASS**, без ошибок/пропусков. Windows SHA256:
`ac1c90c6d8d00c2e7aaa145734f8fe67ef8a65cf92df83b59c3f9324d93ec37b`.
Прежний EXE и обе неудачные native-фикстуры сохранены; полный RGBA oracle
не ослаблен. Это не full/Linux/release/native-complete приёмка.

G014-A001: одна независимая картина **128×64**, технически завершена; r9. Graphics-команд 21/32, потреблено 21; возвращено PNG 10.
Один синтетический тестовый допуск 32 команды/300 секунд, без продления;
это не пользовательское нажатие native consent. Transcript, адресованные плитки
и реальные PNG проверены по точным RGBA; canvas-view не заменял current-revision
coverage. Результат отклонён в пробе, соединение закрыто; рабочий документ
остался пустым на r0. Нет offer/apply/export и родительской правки рисунка.
Визуальное наблюдение родителя: Узнаются затопленная станция, левая платформа со скамьёй, поезд справа, лестница и растительность. Сходство с референсом остаётся схематичным: объём поезда, глубина станции, световые лучи и отражения сильно упрощены. Это наблюдение, не пользовательское художественное одобрение.
Точные originals/PNG, transcript, feedback, sealed manifest и доказательства:
внешний `sonic-lab-20261205/tool-improvement-G014/`. Краткий итог и инварианты:
[G014](graphics-ai-plan.md#g014--проверка-пиксельной-картины-по-референсу-12864).
Художественное одобрение не объявлено. Следующий шаг — пользовательская оценка
показанной картины, без автоматической новой попытки или начала анимации.

## Персонаж 32×32: экспериментальный цикл — 5 декабря 2026

По запросу пользователя возобновлён цикл «правка общего Graphics → отдельный
рисующий субагент → визуальное сравнение с `assets/sprites/sonic.jpg`».
Уточнённая цель — строго **32×32** с прозрачным фоном и чёткими глазами;
48×48/64×64 не считаются заменой. Первоначальная рекомендация увеличить холст
исправлена до новой отрисовки: guidance теперь уважает заданное разрешение.

Общий `draft_preview` получил whole-canvas контекст и целочисленный
nearest-neighbor zoom. Текст/coverage остаются адресованными: полный PNG не
даёт права пропустить обязательный просмотр остальных tile. Для обеих правок
получен RED до реализации, затем локальные 24 preview/skill/dispatcher случая
PASS. Windows-кандидаты собраны с реальным return code 0; первый прошёл два
packaged-теста до доработки zoom. Финальный scoped quick на build02 —
**PASS: 20 selected / 68 unit / 4 corpus**, без ошибок и пропусков;
layers/limits/contract/security — PASS (4 limits warnings). Включены реальные
Godot/native Graphics, startup, stdio, turn, security и packaged Graphics/Modeling.
После установки build02 оба packaged-теста повторены именно на установленном
EXE — **PASS, 2 случая**. SHA256 установленной и проверенной сборки:
`a0cb428823553f2afa6e21db8d59983e47a0e530ffb62b8f212a9a501cdcda09`.
Предыдущая сборка сохранена и проверена; intent/result — `install-build02.json`
в evidence-каталоге. Пользовательские редакторы и MMORPG-процессы не остановлены.

Артист C001 сначала подготовил ручные кластеры, затем в отдельной subagent-сессии
нарисовал их настоящими staged MCP-вызовами после native consent родителя:
16/32 Graphics AI calls и 3 skill loads, без ошибок. Ready RGBA совпал с планом
и native PNG; 477 непрозрачных / 547 прозрачных пикселей, 24 используемых цвета.
Публикация — COMMITTED, шесть слоёв и настоящий один Undo/Redo проверены.
Родитель посмотрел реальный PNG рядом с референсом и **не принял художественное
качество**: потеря выражения/убедительного ближнего глаза, выпрямленная поза,
прямоугольные ботинки и упрощённые scoop/glove. C001 сохранён как отрицательный
baseline, не как достигнутая цель. C002 поручен отдельному артисту с этими
конкретными замечаниями; сам выдавать native consent субагент не вправе.
Временные native-проекты — только acceptance fixtures; единственная реализация
агента остаётся в этом checkout. Результаты C001… и provenance локальны:
`examples/graphics/sonic-lab/`. Коллектор сверяет source composite / настоящий
ready / native PNG / planned RGBA, сохраняет код/patch, хеши EXE и референса,
конструкцию, этапы, MCP transcript и parent review. PNG не возвращаются в Git.

Evidence: `C:/Users/Lich/AppData/Local/Temp/opencode/sonic-lab-20261205/`;
C001 и первая попытка C002 — `runs/R002`, EXE `sonic-lab-build02-20261205/dist/` рядом.
Первый пустой fixture штатно закрыт без artwork/consent при переходе на новую
сборку; он не создавал artwork. `quick-build02.json` и
`sonic-lab-installed02-20261205/` фиксируют отдельные scoped/installed проверки.
Вспомогательный PowerShell presentation script был отклонён execution policy;
политика не менялась. Сравнение создано обычными Godot Image API, не изменяя
PNG рисунка. Не заявлены качество уровня референса, 15 часов непрерывной работы,
browser/full/Linux/release-приёмка; `native_complete=false`.
Дальнейшие попытки и завершение C002 записаны ниже; отрицательный baseline
и исходные неудачные evidence не заменяются успешными результатами.

### Краткая межпроцессная занятость workspace: C002 / build03

Первая MCP-попытка C002 остановлена без offer: на первом `draft_advance`
получен `conflict` с текстом `Recovery моделирования заблокировано другим процессом.`
Подтверждён только силуэт revision 1, 521 opaque pixels: 4 AI calls, из них
3 успешны, и 3 skill loads. Лицо/цвета не проверены настоящим MCP. Старая область
согласия считается истёкшей; завершённые вызовы и approval не переигрываются.
Исторический владелец lock не установлен; более поздняя свободная блокировка
не доказывает причину прошлого сбоя. Не удалён ни один lock/чужой процесс.

В общем `ModelingStore`, используемом обоими workspace, OS lease раньше
проверялся однократно. Реальные subprocess-регрессии сначала дали RED; после
ограниченного ожидания до 2 s — GREEN, вместе с соседними state/security
проверками **41 случай PASS**. Ожидается только получение прежнего OS lease,
не повторяются пользовательские команды. Долгая занятость по-прежнему даёт
`conflict` без входа в операцию, подмены lock или изменения checkpoint;
вложенный отказ не освобождает внешнюю lease. OSLease/WAL/consent не изменены.

Добавлена проверка настоящего MCP child во время короткого native read:
на прежнем build02 воспроизведён **тот же точный conflict (RED)**; build03
прошёл этот сценарий, пакетную сверку исходников/skill и процессные регрессии —
**9 случаев PASS**. Evidence: `contention-{red,green}.xml`,
`packaged-contention-{red,green}.xml` и одноимённые pytest-каталоги.
Build03 собран с return code 0 и установлен с проверкой хеша/конфликта,
без остановки пользовательских сервисов. EXE SHA256:
`58803df18071ecb2b6a8c7dc77c6166c8fbef2664b3021495d1dd19dd415cd5d`.
Backup/journal: `installed-before-build03.exe`, `install-build03.json`.
После штатного закрытия R002 создан owned fixture `runs/R003` для новой
отдельно согласованной попытки C002; её итог и следующий fixture — ниже.
Итоговый scoped quick на **установленном build03 — PASS: 59 selected /
260 unit / 11 corpus**, без ошибок/пропусков. Layers/limits/contract/security
PASS, 4 limits warnings; включены реальные HTTP/MCP, оба packaged runtime,
Graphics native/startup и жизненный цикл Modeling-панели в Godot 4.6.3.
Отчёт — `quick-build03-installed.json`, `native_complete=false`.
Художественный результат и browser/full/Linux/release не приняты.

### C002 завершён через MCP; художественная цель не достигнута

В R003 внешний исполняющий драйвер ошибочно потребовал `image_scale` у
успешного native32 preview: в совместимом ответе scale 1 поле необязательно.
Это **локальная ошибка acceptance-оркестрации**, не отказ Graphics. Сохранены
исходный stop report и снимок драйвера. Родитель отдельно разрешил продолжение
из четырёх сохранённых успешных ответов, без повторов, новой области согласия
или изменения её timestamp. Всего получены 10 успешных AI calls и 3 guide loads,
shading revision 5; последний ответ — через 275.520 s от исходного approval.
Драйвер остановился по исходному lease guard до details/ready/offer. R003 закрыт
штатно; незавершённый private draft не назван готовым рисунком. Evidence:
`candidates/C002/actual_mcp_attempt02/execution_report_expired.json`,
`local_recovery_001/` и `reviews/C002-attempt02-parent-checkpoint.json`.

Перед новым consent подготовлен и проверен исправленный внешний драйвер.
В свежем R004 C002 выполнен полностью: **18 Graphics AI calls + 3 guide loads**,
все успешны, offer принят через **153.261 s**, draft revision 8 / working
revision 1. Лимиты 32 calls / 300 s, проверка каждой стадии и резерв offer
сохранены. Настоящие native32, nearest8 и eye-crop PNG просмотрены; RGBA точно
совпал с ручным planned v4: 521 opaque / 503 transparent pixels, 22 цвета.
Native публикация COMMITTED, шесть слоёв и один настоящий Undo/Redo проверены.
PNG SHA256:
`2bcb26c8c36ded0eb61274d5f1dfaed6b1dcf6a0d3715860f5f12a52f9c16ea3`.

Коллектор сохранил проверенный вариант в локальном
`examples/graphics/sonic-lab/C002/`; `catalog.json`/`README.md` связывают C001/C002
с кодом, EXE/референсом, операциями, этапами и неизменными хешами. В базе C002 —
commit `82071a824005018cb1d7d482a4dcfb6e6af76551`, build03. Сам PNG и исходники
artwork по-прежнему исключены из Git. Новая сборка для отчёта не требовалась.

Родитель посмотрел `C002-parent-comparison.png`: слева референс, в центре C001,
справа C002. У C002 лучше отдельные формы позы/обуви/scoop, но голова и quills
остаются слишком массивными, pupil/iris слабо разделены, выражение и улыбка
теряются, glove/jaw грубые, ноги зажаты. Статус — только субъективный
`PROVISIONAL_LOCAL_BEST_NOT_TARGET`; пользователь рисунок не принимал.
Новому артисту C003 передана конкретная гипотеза: нативный landmark/row budget,
заострённые quills с negative space, контрастные pupils/улыбка, место для ног
и формы ботинок. На том checkpoint это была **offline-подготовка**, без
MCP/consent C003. Уточнение исходника и выполненная попытка записаны ниже.
Цель всё ещё
строго 32×32; качество референса, 15 часов и full/Linux/release не заявлены.

### Добавлен настоящий исходник для C003 — 5 декабря 2026

Пользователь добавил `assets/sprites/sonic_ishodnik.jpg` родительского игрового
проекта. Файл открыт и визуально проверен: это гладкий исходный рисунок,
определяющий позу, форму, выражение и перекрытие мороженого/перчатки.
`assets/sprites/sonic.jpg` остаётся образцом желаемого пиксельного результата,
а не входным изображением. Цель — **32×32 с прозрачным фоном и чёткими глазами**.
В тот же C003 subagent отправлено уточнение: сверяться с обоими изображениями,
пересмотреть подготовленную геометрию/выражение и сохранить предыдущие studies,
если они уже созданы. MCP/consent C003 этим не выдавались.

Роли, пути и SHA256 записаны локально в
`examples/graphics/sonic-lab/source-reference.json`; pre-effect/result journal —
`sonic-lab-20261205/source-update-20261205.json` во временном каталоге OpenCode.
SHA256 нового исходника:
`382c94d27e9a89870d362faa22a228a50f26ab5ebac315b22c1013fd61b8f787`.
Хеш прежнего референса не изменился; оба изображения оставлены без правок.
C001/C002 и их provenance сохранены как выполненные до появления исходника,
не как доказательство преобразования именно этого входа. Уточнение входных
данных само по себе не меняет production/runtime и не означает художественную
победу. Итоги актуализированной попытки — ниже.

### C003 выполнен; следующая гипотеза — координаты исходника

Артист сохранил studies до/после получения исходника и выбрал `prepared32_v6`.
Родитель проверил SHA256 всех 79 файлов handoff и обоих изображений, повторил
28 offline self-checks внешнего драйвера, затем отдельно создал/согласовал новый
32×32 документ в R005 на прежнем build03. Это не повтор старого scope.

Выполнение C003: **18 Graphics AI calls + 3 guide loads**, все успешны;
accepted/applied offer через **164.819 s** от исходного approval mtime. Каждая
стадия и actual ready/native/eye-crop просмотрены; RGBA точно совпал с планом.
536 opaque / 488 transparent pixels, 22 цвета; native публикация COMMITTED,
шесть слоёв и один настоящий Undo/Redo проверены. Evidence:
`candidates/C003/actual_mcp_R005/`, `runs/R005/C003-publication.json` и
`reviews/C003.json` в прежнем временном каталоге Sonic lab.

Родитель посмотрел новое сравнение с подписанными колонками ORIGINAL / STYLE /
C001 / C002 / C003. Вердикт — `ARCHIVED_SOURCE_AWARE_STUDY_NOT_TARGET`:
диагональ рожка улучшена, но убедительного общего улучшения относительно C002
нет. Голова/глаза угловаты, выражение и розовая линия рта грубые, рука и
мороженое слишком далеко справа, ноги зажаты, обувь и контуры всё ещё блоковые.
Точная передача PNG не доказывает сохранение композиции или художественную цель.

Проверенный архив — локальный `examples/graphics/sonic-lab/C003/`; каталог
перепроверил хеши C001/C002/C003. Новое сравнение —
`examples/graphics/sonic-lab/comparison-original-style-C001-C002-C003.png`.
Оригинал и стилистический образец различены, старые provenance не переписаны.

Для следующей гипотезы родитель построил **аналитическую**, не выходную картинку:
гладкий исходник помещён в координатную сетку 32×32 с единым масштабом.
Грубые внешние bounds `[282,148,386,547]` получены порогом цвета, а смысловые
области глаз/руки/обуви оценены визуально; это не точная сегментация или новые
эталонные пиксельные пины. Анализ и код сохранены отдельно от sealed-кандидатов
в `examples/graphics/sonic-lab/analysis/source-grid-v2/`.
C004 поручен новому артисту: сначала удержать положение глаз, центральной руки,
диагонального рожка и обуви по исходнику, затем стилизовать. На этом checkpoint
это ещё offline-подготовка без согласия/MCP; завершение записано ниже. Метод
не объявлен доказанным улучшением или критерием автоматической красоты.

Production-код и установленный build03 не менялись. Для этой отчётной серии
проверяются сохранённые артефакты, их хеши, документация и отсутствие
отслеживаемых `examples/`; прежний scoped quick не назван новым запуском.
Художественная, browser/full/Linux/release-приёмка и 15 часов работы не заявлены.
Следующее действие — проверить offline C004, затем выдать отдельный новый scope
только для подготовленного исполняющего драйвера и оценить фактические PNG.

### C004 выполнен; C005 проверяет другой способ преобразования исходника

C004 `prepared32_v4` прошёл R006 на прежнем build03: **18 Graphics calls +
3 guides**, все успешны, accepted/applied offer через **192.778 s** от
первоначального approval mtime. Actual native/8×/eye crop просмотрены; RGBA
точно совпал с планом: 433 opaque / 591 zero-transparent pixels, 24 цвета.
Native публикация COMMITTED (`plan_1b3134378af1cf77c7a8ffb03f1dc7eb#1`),
шесть слоёв и один настоящий Undo/Redo PASS. Все 63 preparation baseline и
исходный approval hash/mtime сохранены. R006 затем штатно закрыт своим `finish`.
До исполнения родитель неверно прочитал форму уже успешного approval-ответа
(`KeyError: context`); сохранённый resource восстановлен по `scope.context.identity`
без повторного согласия/изменения времени. Это локальная ошибка контроллера,
не отказ Graphics; уточнение общего guide ниже не расширяет полномочия.

Родитель просмотрел ORIGINAL / STYLE / C001 / C002 / C003 / C004. Вердикт —
`PROVISIONAL_SOURCE_COMPOSITION_BEST_NOT_TARGET`: центральная рука, предмет,
ноги/обувь и общие пропорции смещены меньше; это предпочтение по композиции,
не пользовательский выбор победителя. Quills, глаза/рот, перчатка и обувь ещё
грубые; желаемое качество **не достигнуто**. Локальные C001–C004 и их хеши
проверены каталогом; архив C004 впервые явно фиксирует original и style
отдельными input roles. Board: `examples/graphics/sonic-lab/` +
`comparison-original-style-C001-C002-C003-C004.png`; evidence и квитанции —
в прежнем временном Sonic lab, `actual_mcp_R006`, `reviews/C004.json`.

Для C005 разрешена проверка source-derived геометрии/квантизации палитры с
осмысленной native-grid правкой **исходника**, а не очередное свободное
перерисовывание. Прежний запрет sampling был условием ручных экспериментов,
не запретом пользователя. Стилевой образец не подменяет исходник; derivation
описывается отдельно. На checkpoint сборки build04 C005 готовился offline,
без scope и live вызовов. Выполненный затем staged MCP/native проход записан
ниже; новый image-import инструмент или художественная приёмка не заявлены.

Отдельно уточнён общий read-only `graphics_skill` **1.1.1**, без смены API/прав:
`resource.scope.context.identity` / `resource.scope.draft_id`, корневые consent
и remaining_commands; существующие brief≤160 / 1–16 roles / light enum;
необязательные native-preview metadata (отсутствующий scale означает 1), без
повтора успешной команды; разные роли original/style и отдельное разрешение
на чтение/передачу иных файлов. RED — четыре отсутствовавшие подсказки; GREEN —
**37 source checks**, без ошибок/пропусков. Candidate build04 и два packaged
теста PASS, включая discovery/all-three-guides equality и реальный MCP при краткой
занятости workspace. Установленный build04 SHA256:
`14d5a0c2ce76e8f6ab6a62a4ec06dfdeb0bad48b23f84144247a08eab138f316`;
backup `installed-before-build04.exe`, journal `install-build04.json`. Процессы
пользователя не останавливались. C004 сохраняет прежний guide 1.1.0 provenance.

Локальный collector больше не ставит всем будущим receipts версию 1.1.0:
сверяет skill source в выбранном EXE с текущим исходником, получает discovery
version и повторно проверяет runtime/source до sealing. RED 4 / GREEN 9 без
skips; реальный build04 принят как 1.1.1, для build03 collector отказал из-за
несовпадения с новым source.
Старые sealed архивы не менялись. Helper/tests/evidence сохранены локально в
`analysis/archival-runtime-version-v3/`; это не production-функция рисования.

Итоговый frozen-tree scoped quick на **установленном build04 — PASS:
59 selected / 264 module unit / 11 corpus**, без ошибок и пропусков. Guards
layers/limits/contract/security PASS, четыре прежних limits warnings; проверены
реальные HTTP/MCP, matching packaged source/discovery/guides, native Graphics,
startup и Modeling lifecycle в Godot 4.6.3. Отчёт —
`quick-build04-installed.json` в прежнем Sonic lab, `native_complete=false`.
После завершения профиля изменена только поясняющая документация.

### C005 выполнен; следующая гипотеза — локальные правки source-derived основы

C005 `prepared32_v3` сравнил три способа получения геометрии/материальных областей
из **original**, выбрал area coverage и добавил 200 документированных native-pixel
правок: 183 изменения тона/материала, 10 foreground additions и 7 removals.
STYLE использован визуально для качества/палитры, не как скопированный bitmap.

Родительская offline проверка сначала остановилась до consent: Python 3.11.16 /
zlib 1.3.2 дал другое сжатие только для 8× PNG — 1598 вместо 1599 bytes,
при одинаковых scanlines/RGBA. Подготовка использовала неприкреплённый тогда
`python`; среда восстановлена по текущему разрешению и точному воспроизведению:
**CPython 3.14.6 / built-in 1.3.1.zlib-ng**. Это recovered provenance, не выдуманный
contemporaneous version dump. Неизменные verifier и driver прошли все прежние
byte-equality assertions и **42 self-tests** с pinned runner; проверки не ослабляли.
Все 71 preparation file сохранили hash/mtime. Старый отказ и оба encoding proof
сохранены; cross-codec PNG-byte воспроизводимость не заявляется.

Свежий scope R007/build04, guide **1.1.1**: **18 Graphics calls + 3 guide loads**,
все успешны; accepted/applied offer через **125.217 s** от исходного approval mtime.
Actual stage/native/8×/eyes просмотрены. RGBA точно совпал с планом и editable
composite: **426 opaque / 598 zero-transparent pixels, 25 цветов**, native 32×32.
RGBA SHA256: `4abf76d549dc2bfde938fc43d90cbc36a3b22f2ef216a458f8f86ee091c10a05`.
Native публикация COMMITTED (`plan_b7a724f15d77097622f821973a7cccf6#1`), шесть
слоёв и настоящий один Undo/Redo PASS; pixel-context затем отозван. Исходные
approval hash/mtime не менялись. Runtime остался build04, опубликованный в
`f1060367ba7cde4e6482d41e5fa794440f0ddae2`, без новой реализации/пересборки.

Родитель реально сравнил ORIGINAL / STYLE / C004 / C005. Вердикт —
`PROVISIONAL_SOURCE_DERIVED_BEST_NOT_TARGET`: исходная композиция, ноги и
разделение основных форм лучше удержаны, но quills/crown, выражение глаз/мордочки,
перчатка и cuff/toe curves ещё грубы. Это субъективное промежуточное предпочтение,
не пользовательский выбор победителя и не желаемое качество. C005 сохранён
с recipe/driver, environment proof, actual transactions, публикацией и обоими
input roles в локальном `examples/graphics/sonic-lab/C005/`. Каталог C001–C005 и
все sealed hashes проверены, старые архивы не менялись. Board:
`comparison-original-style-C004-C005.png` в том же локальном каталоге.

Отдельный анализ STYLE JPEG обнаружил сильнейший проверенный edge-repeat period
11 presentation pixels по обеим осям (correlations около 0.830/0.818), foreground
примерно 308×440: **около 28×40 логических клеток**. Это inference из JPEG/crop/
threshold, не восстановленная точная исходная матрица. Весь 40-рядный рисунок
нельзя повторить клетка-в-клетку внутри 32 строк; **цель остаётся 32×32**.
Нужно осмысленно сокращать детали, а не увеличивать canvas или выдавать это за
оправдание плохого качества. Analysis-only helper/evidence сохранены в локальном
`analysis/style-grid-v1/`; стилевые пиксели не превращены в новый artwork.

Независимый readback: PNG/composite/scene/alpha/counts, все 71 preparation baseline,
approval hash/mtime, 18+3 вызова и 8 image replies, неизменность original/style и
installed EXE PASS. Evidence: `C005-final-review-verification.json`,
`C005-preexecution-validation.json`, `C005-parent-validation-stop01.json`,
`C005-publication-intent.json`, `C005-comparison-collect-intent.json` в прежнем lab.
Новый runtime quick для этой отчётной серии **не запускался**; прежние результаты
build04 выше не переобъявляются новым прогоном. `/examples/` остаётся в игноре.

### C006 выполнен: локальные правки не дали убедительного скачка качества

Выбран `prepared32_s02_v2`: ровно **47 изменённых пикселей C005** — три foreground
additions, семь removals и 37 opaque-color changes. Canvas и bounds сохранены;
итог native **32×32, 422 opaque / 602 zero-transparent pixels, 25 цветов**.
Драйвер прошёл 43 offline self-tests и 12 CLI checks. Родитель независимо проверил
79 preparation entries плюс manifest, 27 read-only dependencies, PNG/raw RGBA/
six-layer composite и неизменность hash/mtime всех 80 подготовительных файлов.
Pinned runner — прежний Python 3.14.6. В ранней offline проверке исправили только
ожидание verifier (`RuntimeError`, не `SystemExit`); драйвер и pixel checks
не ослаблялись, исходное свидетельство сохранено.

Свежий документ/consent в **том же R007**, build04/guide 1.1.1:
**18 Graphics calls + 3 guide loads**, все успешны, accepted/applied offer; отчёт через **157.029 s**
от исходного approval mtime. Все actual stage/native/8×/eyes просмотрены;
ready RGBA точно совпал с выбранной подготовкой. RGBA SHA256:
`361983bda72497d0f6a22eb869f97a795f66e70ade10f36ca021aecf8750d918`.
Кодирование 8× PNG отличается от offline, decoded pixels совпадают; cross-codec
byte identity не заявляется. Native публикация COMMITTED
(`plan_216f627ecbd53f55632945bb7014dbec#1`), шесть слоёв, настоящий один Undo
к нетронутому документу и Redo PASS; pixel-context отозван. Повторов команд,
продления lease, смены approval hash/mtime не было.

Родитель реально сравнил ORIGINAL / STYLE / C004 / C005 / C006. Вердикт C006 —
`ARCHIVED_LOCAL_REPAIR_STUDY_NOT_TARGET`, **не автоматически лучше C005**.
Композиция, раздельные глаза и просвет между ногами сохранены, но широкая ступенчатая
крона/quills, угловатые глаза, слабые нос/улыбка, polygonal/star-like glove и сжатая
обувь всё ещё не достигают образца. Технические совпадения/число правок не являются
мерой красоты, пользовательского выбора победителя нет.

Архив `examples/graphics/sonic-lab/C006/` сохраняет recipe/driver, studies,
actual evidence, публикацию, parent review, runtime/guide и оба input roles.
Все sealed C001–C006 hashes проверены; C006 содержит 182 collected files.
**Общий R007 transcript включает C005:** C006 относится к sequences **26–49**
из 49 records, внутри интервала независимо сверены именно 18+3 tool calls и
8 PNG replies, без tool errors. Весь transcript нельзя приписывать C006.
Board — локальный `comparison-original-style-C004-C005-C006.png`; evidence:
`C006-preexecution-validation.json`, `C006-final-review-verification.json`,
`C006-publication-intent.json`, `C006-comparison-collect-intent.json` в прежнем lab.
Installed build04 и original/style inputs не менялись. Новый runtime quick
для этой отчётной серии **не запускался**, старые результаты не переобъявляются.

На этом checkpoint следующей гипотезой C007 было сравнение source-composition-preserving вариантов
выборочного однопиксельного контура и feature ink: ритм quills/кривых, нос/маленькая
улыбка, открытые глаза, форма ладони и обуви, без универсальной тяжёлой обводки
или новых шумных деталей. Отдельный артист получил offline C007; никакого
нового production defect/primitive ради следующего рисунка не объявлено.
R007 остаётся owned fixture без действующего drawing scope; новому исполнению
нужны готовый проверенный driver и отдельный свежий контекст выбранного документа.
Цель остаётся 32×32; нет заявления о 15 часах, художественной/browser/full/Linux/
release-приёмке. `/examples/` остаётся в игноре.

### C007 выполнен: локальные contour-правки вышли на плато

Выбран `prepared32_s02`: **48 изменённых RGBA coordinates относительно C006**,
один foreground addition без removals; native **32×32, 423 opaque / 601
zero-transparent pixels, 24 цвета**, прежние bounds. Сохранены три studies.
Родитель независимо проверил 48 preparation files, 30 external dependencies,
pure-workflow replay, PNG/raw RGBA/six-layer composite и неизменность hash/mtime.
Pinned Python 3.14.6 driver self-test — 44 checks PASS; расширенные offline recipe/
workflow/CLI/reproduction checks остаются отдельным свидетельством подготовки.

Свежий C007 документ/consent в общем R007, **исторические build04/guide 1.1.1**:
18 Graphics calls + 3 guide loads, все успешны, accepted/applied offer с draft
revision8 / working revision1; отчёт через **263.157 s** от исходного approval
mtime, без replay/renewal. Все actual stages/native/8×/eyes просмотрены; ready
RGBA совпал с подготовкой. RGBA SHA256:
`6e3f6d2d79d0e0762367eef898fc4c629a132f088d5ab8fefae11e12cf1f61e9`.
Native публикация COMMITTED (`plan_aeefec908f5a3100e816ee4825cf5cde#1`), шесть
слоёв, настоящий один Undo к нетронутому документу и Redo PASS; контекст отозван.

Родитель реально сравнил ORIGINAL / STYLE / C005 / C006 / C007. Вердикт —
`ARCHIVED_CONTOUR_STUDY_PLATEAU_NOT_TARGET`, **не новый автоматически лучший**.
Небольшая правка непрерывности ладони не исправила широкую ступенчатую крону,
угловатые глаза, слабую выразительность носа/улыбки, геометричную перчатку и
сжатую обувь. C005–C007 слишком близки; подсчёт pixel edits и техническое
совпадение не заменяют художественный прогресс. C008 получил offline задание
на существенно разные feature/contour studies, а не ещё одну малую цветовую замену.

Локальный ignored архив `examples/graphics/sonic-lab/C007/` содержит 150 sealed
files; hashes C001–C007, подготовка, original/style и исходный approval сохранены.
**Общий R007 transcript содержит 74 records:** к C007 относятся sequences51–74,
внутри них независимо сопоставлены все18 AI + 3 skill requests/responses и
8 PNG replies. C005/C006 и preflights нельзя приписывать C007. Board:
`comparison-original-style-C005-C006-C007.png`; proof:
`C007-final-review-verification.json`. Ранний parent preflight ошибочно вызвал
guide load с `sections`, а не `section`, и не распаковал MCP text: отказ был
до journal/native effects; исправлен локальный wrapper без повтора команд.
R007 завершён своим `finish`, без остановки пользовательских процессов.

### Нейтральная подложка только для MCP preview, не для спрайта

При просмотре actual PNG тёмный контур теряется на тёмной подложке viewer;
подписанный checkerboard board позволил его рассмотреть. Это проблема удобства
представления, **не повреждение alpha и не причина всех художественных дефектов**.
В shared `graphics.editor.ai_preview` добавлен optional
`background:'checkerboard'`: только PNG presentation получает нейтральные клетки
4 source pixels и `image_background:'checkerboard'`. Исходный document, alpha,
palette/indices/mask, tile-local inspection, размеры и one-Undo не меняются.
Default и explicit `background:'transparent'` сохраняют прежний exact PNG/response;
ready raw transparent preview обязателен для проверки самого рисунка. Подложка
не является слоем и не должна попасть в экспортированный игровой asset.

RED до реализации: 8 ожидаемых failures / 7 refusal passes в
`preview-matte-red.xml`. GREEN source/dispatcher/security/actual stdio:
**54 tests, zero failures/errors/skips**, `preview-matte-green.xml`.
Проверены tile/canvas, nearest scales, source-anchored pattern, partial alpha,
нулевые/opaque pixels, отсутствие мутаций и невозможность approve unseen tiles.
Старый build04 через реальный child-process MCP ожидаемо отказал новому query
(`packaged-matte-red.json`), а build05 candidate прошёл оба packaged tests,
включая checkerboard → raw ready → transparent applied source и brief contention.

Guide discovery **1.2.0** сохраняет workflow/tools/review и прежние authority/
limits. Candidate собран с return0 и установлен atomically после process/hash
preflight, без остановки сервисов. SHA256:
`4ddedf88a223b7887e9c56f7adcf11bf4a1867da43d465b992314ee5019c0f60`;
backup `installed-before-build05.exe`, journal `install-build05.json` в прежнем
lab. Финальный **installed scoped quick PASS: 61 selected / 278 unit / 11 corpus**,
без failures/errors/skips; layers/limits/contract/security PASS, 4 limits warnings.
Проверены matching packaged source/discovery/guides, реальные MCP checkerboard/
contention/alpha/Undo, workspace/security и Godot native/startup/lifecycle.
Report `quick-build05-installed.json`, `native_complete=false`: это не full,
Linux или release-приёмка. После прогона менялась только запись его результата
в документации. На том checkpoint R008 был подготовлен отдельно на build05 без
drawing approval, пока C008 делал offline studies/driver; завершённое исполнение
записано ниже. Старые scope не переиспользуются.
Свидетельства C007/build04 не переписаны под новую версию. Цель остаётся 32×32;
нет заявления о target-quality, 15 часах или browser/full/Linux/release-приёмке.

### C008 выполнен: новый contour-study не исправил ключевые признаки лица

Выбран S02 SWEPT LOCKS V2, `final_02/`: сохранены три studies и первые проходы.
Parent независимо проверил все 66 preparation files, exact native PNG/raw RGBA/
six-layer composite, исходный blank layer и pure shared-workflow replay. Pinned
Python 3.14 driver self-test — 46 checks PASS; дополнительные offline проверки
артиста остаются отдельными свидетельствами, не новым runtime profile.

Свежий документ и consent в R008, **build05/guide1.2.0**: 18 Graphics + 3 guide
loads, все успешны; accepted/applied offer, draft revision8 / working revision1,
через **156.263 s** от исходного approval mtime, без replay/renewal. Actual stages
просмотрены до advance/offer. Enlarged previews используют checkerboard, native
и eyes остаются raw; независимый parent oracle подтвердил source-anchored matte
и nearest zoom. Native **32×32, 447 opaque / 577 zero-transparent pixels,
21 цвет**, zero mismatches. RGBA SHA256:
`3cf54cb62bc776a66cc4ce99f07d74b14adefde209e3df3bf2276cc2f9cd4be2`.
Native PNG SHA256:
`0f6d728b128ba5038843d99bdb443e9d4fafbc334b7a24bd3fb44da41dd83a92`.
Native publication COMMITTED (`plan_a30b4508cdeb170dbc9a4180661dc9fe#1`), шесть
слоёв, настоящий один Undo к нетронутому документу и Redo PASS; scope отозван.

Parent реально просмотрел raw/native/eyes и подписанный wrapped contact sheet
ORIGINAL / STYLE / C001–C008. Вердикт `ARCHIVED_FORM_STUDY_NOT_TARGET`:
не доказанный общий выигрыш над C005–C007 и не пользовательский выбор.
Некоторые точки/кластеры стали осмысленнее, но крона похожа на шлем, near-eye
остаётся большой белой массой, нос/улыбка плохо читаются, ладонь/рука и обувь
геометричны. Новая source-specific проверка различает **отсутствующие чёрные
зрачки и присутствующий в ORIGINAL тёмный овальный нос**: синяя перемычка лба
не является носом. Approximate feature anchors — визуальный анализ, не
segmentation truth, обязательные pixel pins, пороги приёмки или новая функция.

Ignored `examples/graphics/sonic-lab/C008/` содержит 168 collected files;
независимый audit всех sealed C001–C008 hashes, 66 original preparation
hashes/mtimes, approval bytes/mtime, original/style и installed build05 PASS.
R008 transcript содержит 25 records: C008 creation-through-publication —
sequences2–25, внутри ровно 18 AI + 3 skill calls и 8 PNG replies; каждый saved
relay request/response сопоставлен с transcript, tool errors нет. Это не
доказательство художественного качества. Proof `C008-final-review-verification.json`.
Board `examples/graphics/sonic-lab/contact-sheet-C001-C008.png` и helpers/analysis
`analysis/contact-sheet-and-feature-anchors-v1/` сохранены отдельно от sealed
candidate archives. Все ресурсы остаются локальными под `/examples/` ignore.

Ранний parent wrapper упал **после успешного native approval** на
`KeyError: canvas`: размеры/revision находятся прямо в `scope.context`, не `context.canvas`.
Сохранённый ответ восстановлен без повторного consent и изменения его timestamp;
это ошибка локального wrapper, не новый production defect.

Гипотеза отдельных studies носа/открытых глаз, округлой ладони поверх
диагонального конуса и обуви далее проверена в C009 ниже. Исходник управляет
формой, STYLE — визуальным качеством; готовый driver/parent review предшествуют
отдельному свежему consent. Исторический C008 scope отозван. В этой отчётной
серии production/installed bytes не менялись, новый runtime profile не
запускался; scoped PASS build05 не становится художественной приёмкой.

### C009 выполнен: уточнение признаков также не преодолело плато

Сохранены три C005-derived studies: S01 — 22 изменённых пикселя без изменения
силуэта/палитры/обуви; выбранный **S02 ROUNDED** — 110 изменений, из них 15 alpha
changes; S03 — та же геометрия S02 с семью заменами palette ramps. Parent
просмотрел offline board и независимо проверил все **57 preparation files**,
шесть snapshot dependencies, exact native/raw RGBA/six-layer composite,
исходный blank layer и pure shared-workflow replay. Pinned Python 3.14 v2-driver
self-test — 47 checks PASS. Дополнительные 92 offline checks артиста не выдаются
за отдельный parent runtime profile. Retained v1 и ранние evidence не переписаны.

Свежие native32 document/consent в R008, **build05/guide1.2.0**; выполнены
**18 Graphics + 3 guide calls**, все успешны. Offer accepted/applied, draft
revision8 / working revision1 через **166.305s** от исходного approval mtime,
без replay/renewal. Семь отдельных invocations сохраняют immutable phase reports;
actual guides/stages просмотрены до продолжения. Raw ready/native/eyes остаются
прозрачными; checker enlargements проверены независимо. Результат **32×32,
439 opaque / 585 zero-transparent pixels, 24 цвета**, zero mismatches.
RGBA SHA256:
`5754f04240d92a5337f76cd5c222bbcef517a6b0ec61c0b64309db00763741c1`.
Native PNG SHA256:
`d8bb1a5ad39edd4e89df953831bb9b153de7902c853f155aa6352c32e6f25c91`.
Native publication COMMITTED (`plan_d65b287f3ff1bd865173324b2da37d3d#1`),
шесть слоёв, настоящий один Undo к нетронутому документу и Redo PASS;
export совпал с raw ready. Scope отозван.

После реального сравнения ORIGINAL / STYLE / C005 / C008 / C009 вердикт —
`ARCHIVED_FEATURE_STUDY_PLATEAU_NOT_TARGET`, без автоматического предпочтения
над C005/C008 и без пользовательского выбора. Связный iris и общая композиция
сохранились, но крона/quills всё ещё похожи на шлем, near-eye угловат и почти
пуст, ладонь/конус и короткая обувь грубы. **Тёмный нос уже был в C005 на
`(7,12),(8,12)` и сохранён C009**, а не добавлен заново; он сливается с краем
мордочки, улыбка слаба. Наличие признака не равно его читаемости. Чёрные зрачки
не добавлялись, STYLE artwork не семплировался/не подставлялся.

Ignored `examples/graphics/sonic-lab/C009/` содержит **165 collected files**;
все sealed C001–C009 hashes, 57 preparation hashes/mtimes, исходные approval
bytes/mtime, оба references и installed/committed build05 независимо проверены.
Shared R008 transcript — **50 records**, C009 creation-through-publication —
**sequences27–50**: внутри ровно 18 AI + 3 skill calls, 8 PNG replies, каждый
saved relay request/response сопоставлен, tool errors нет. Первые records
принадлежат также C008/preflights, не C009. Proof
`C009-final-review-verification.json` не является художественной приёмкой.
Board `examples/graphics/sonic-lab/contact-sheet-C005-C008-C009.png` и parent
method notes/helpers под `analysis/native-contour-reset-v1/` сохранены отдельно
от immutable candidate archives. Один локальный notes-wrapper остановился до
эффектов из-за Cyrillic path в PowerShell pipe; путь затем получен от cwd,
исходные файлы не менялись. Это не production defect.

Гипотеза нового geometry/contour метода проверена offline в C010 ниже;
это не стало доказательством художественного улучшения или production defect.

### C010: все три offline studies отклонены, без MCP-прогона

C010 построил **новую ORIGINAL-coordinate semantic Bézier geometry**, а не
очередную перекраску унаследованных C005/C009 rows. Три matched controls имеют
одинаковые semantic geometry, силуэт и палитру: S01 — тонкие feature curves;
S02 — selective material-aware native ink; S03 — S02 с inward one-cell outer
contour. Ранние partial/полные studies и исправления offline compiler сохранены.
Это исследование рецепта рисунка, не новый production importer или primitive.

Parent просмотрел сохранённый ORIGINAL / STYLE / actual C005/C008/C009 /
S01/S02/S03 board и согласился с **NO WINNER**. S01 теряет границы глаза/мордочки;
S02 оставляет нос плохо отличимым от соседнего контура, ладонь угловата;
S03 усиливает шлемоподобную голову и блочную обувь. Больше ink и другое
распределение footwear rows сами по себе не исправили форму. Диагностика
артиста поддерживает потерю тонких source lines при одном конкретном majority
reduction, но не доказывает общую причину, segmentation truth или необходимость
обводить каждый тёмный source cell. Anchors/row budgets не стали pixel pins.

Независимая parent проверка — **PASS: 119 sealed content files / 122 preparation
files вместе с metadata**, исходные SHA256/размеры/mtimes сохранены. Pinned
Python 3.14.6: seal verify, **141 driver self-checks** (47 для каждого study) и
три current shared pure-workflow replays PASS. Saved native/raw RGBA/six-layer
composites совпали, original blank layer неизменён. Все три study — **32×32,
402 opaque / 622 zero-transparent pixels, 21 цвет**, binary alpha. Отдельные
24 unittest cases артиста не выдаются за новый parent runtime profile.

Вердикт `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`: **не выбрано ни одного study,
0 actual MCP calls, новый document/consent не создавался, offer/publication/Undo
не выполнялись**. Нельзя выдавать подготовленный driver за actual integration
или гонять заведомо отклонённый рисунок лишь ради счётчика кандидатов.
Proof `C010-offline-rejection-verification.json`; archive journal
`C010-offline-rejection-archive-intent.json`. Все **126 archive files** сохранены
в ignored `examples/graphics/sonic-lab/analysis/offline-rejections/C010/`, включая
board `preparation/studies_v3/10_comparison.png`, parent review и evidence.
Это отдельный offline archive, не MCP-published candidate; sealed C001–C009 и
их catalog не переписаны. Оба reference и installed/committed build05 неизменны.

C011 проверил ограниченную native feature-allocation гипотезу ниже; художественно
оправданного варианта для подготовки executable MCP driver не нашлось.

### C011: feature allocation воспроизводимо, но все варианты отклонены

Свежие вручную заданные native clusters, не C005 matrix и не уменьшенный STYLE,
сравнили три размещения глаза/iris/носа/мордочки/ладони при одном силуэте и
палитре. A — более узкое source-ratio лицо и диагональные nose cells;
B — более заметный 2×2 нос и увеличенное расстояние глаз; C — peach separator,
опущенные нос/мордочка и более вертикальная ладонь. Earlier v3 и failures
сохранены. Эти allocations/row budgets — experiments, не новые pixel pins.

Parent просмотрел actual saved offline board с ORIGINAL/STYLE/actual controls
и согласился с **NO WINNER**: в A нос распадается на отметки, в B становится
квадратом, в C лицо тяготеет к клюву/отдельному подбородку. Ладонь занимает более
компактную область, но читается как плоская варежка/чашка; большая пустая near-eye
область, шлемообразная голова и клиновидные носки остаются. Не показано общего
улучшения над controls; это не «лучший C011» и не user artistic approval.

Независимая parent проверка — **PASS: 62 manifest entries / 63 preparation files**,
SHA256/размеры/mtimes и записанные read-only inputs неизменны. Три current shared
pure-workflow replays, native PNG/raw RGBA/saved six-layer composites, exact
nearest8/eye/palm crops и независимый source-anchored checkerboard oracle PASS.
Original blank layer не менялся. Каждый вариант: **32×32, 487 opaque / 537
zero-transparent pixels, 24 цвета**, binary alpha. Encoded PNG reproduction
ограничена pinned Python 3.14.6/zlib-ng; decoded RGBA — межкодековая основа.
`audit.py` не перезапускался: он записывает evidence/manifest, а не является
read-only verifier. Проверка выполнена отдельным read-only wrapper.

Вердикт `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`: **0 actual MCP calls**, driver
не готовился, новый document/approval/offer/publication/Undo не создавались.
Proof `C011-offline-rejection-verification.json`, journal
`C011-offline-rejection-archive-intent.json`; **66 archived files** находятся в
ignored `examples/graphics/sonic-lab/analysis/offline-rejections/C011/`, board —
`preparation/v4/comparison.png`. Sealed C001–C009/catalog, оба reference и
installed/committed build05 не изменены. Новый runtime profile не запускался.

C012 проверил finished pixel styling ниже: более насыщенные цветовые массы,
semantic contour hierarchy и более смелое упрощение форм для 32×32. Приблизительные
source ratios не стали обязательными pixel pins; STYLE остался visual finish
reference, не sampled/pasted answer. C011 при этом остался offline rejection.

### C012-A: новый finish сохранён, локальные protocol stops не скрыты

Два свежих вручную заданных native32 study не наследуют candidate matrix и не
копируют JPEG. После просмотра board ORIGINAL/STYLE/actual controls parent выбрал
**A cobalt sweep** для технической подготовки, не как target-quality winner.
По фактическим raw native32/checker8/eyes и board ORIGINAL/STYLE/C005/C009/C012
насыщенные cobalt clusters, компактные глаза и более широкая красная обувь дают
полезную альтернативу finish. Но cap-like crown, ступенчатый нос/мордочка, слабая
улыбка, схематичный grip, смещённый вправо prop/ладонь и bar-like cuffs/soles не
совпадают с исходником/STYLE. Вердикт **`PROVISIONAL_FINISH_CANDIDATE_NOT_TARGET`**:
это субъективный finish candidate, не доказанный overall source-fidelity win,
target achievement или выбор пользователя. B и ранние studies сохранены.

75 art files сохранены; **44 v1 preparation files** и selected A независимо
проверены current shared-domain replay; 96 memory-only checks PASS. Затем parent до нового согласия
воспроизвёл local driver defect: ожидалась несуществующая JSON-обёртка `resource`,
тогда как saved approval сам является resource с root `scope`. Успех mock tests
не выдавался за фактическую protocol compatibility. V1/proofs не исправлялись.
В отдельном **46-file v2** parser исправлен на direct `scope.context.identity`,
context width/height/revision и root allowance; wrapper/hybrid запрещены.
**105 offline checks PASS**, сохранены все 119 прежних файлов. Parent повторил
verify-only replay, self-test и pure-memory actual historical keyshape regression
без использования старого scope как authority. Всего **165 preparation files**,
их hashes/sizes/mtimes неизменны; selected PNG/raw/six-layer composite совпадают.
Recipe: 8 roles с допустимым padding существующих оттенков, **63 operations
(42 silhouette / 8 flats / 12 shading / 1 details)**, original blank неизменён.

Отдельное fresh native согласие в R008: actual **18 Graphics + 3 guide loads**,
шесть review gates, восемь PNG replies. Все реальные guide sections совпали с
shared source; version **1.2.0** подтверждена отдельно packaged-source/discover,
не выдуманным version field в load replies. Ready строго совпал с A: **32×32,
502 opaque / 522 zero-transparent pixels, 20 цветов**, binary alpha; raw indexed,
source-anchored checker8 и raw 96×72 eye crop проверены независимо.

Единственный `draft_offer` сервер **принял и применил**: `accepted`, `applied:true`,
draft revision 8 / working revision 1. После сохранения этого успешного ответа
v2 остановился на втором local contract defect: ожидал `offered`. Stopped
checkpoint с active offer и отсутствие `offer.report.json` сохранены; успешный
ответ не переотправлялся и report не фабриковался. Approval age saved response
**209.031 s**, ниже исходного 285-second guard; file timing windows не называются
server processing time. Parent сверил saved result, без resume/replay/renewal
выполнил native one-Undo/Redo и publication: **COMMITTED**, revision 3,
`plan_2ca913ec8f49684b4a69f65084745699#1`; pixel context отозван.

Guarded collection и независимый audit **PASS**: sealed C001–C009/C012,
**279 C012 collected files**, все 165 preparation files/approval bytes/mtime,
references, exact composite/raw/export, Nearest scene/path и checker/eye oracles.
RGBA SHA256 `fcd79eb411409bb589a1815099f76acc115861c0486af782d8419ccfd71fcdd2`;
native PNG `9bafd52af609dd3ce00d262bc15fb2dd81dc7c20df5833c444a9fbf31aad4536`.
Archived R008 transcript: **76 records**, C012 creation-through-publication —
**53–76**, 24 records; ровно 18 AI/3 skill calls и восемь PNG replies сверены с
каждым сохранённым relay request/response. Tool errors — 0; local post-success
assertion отдельно отмечен выше. Earlier records принадлежат другим candidates/preflights
того же session, не C012. Base `f36c8395b69d015cf101ad7345a4d4809175e424`,
build05 SHA256 `4ddedf88a223b7887e9c56f7adcf11bf4a1867da43d465b992314ee5019c0f60`;
installed/committed runtime и оба input images не менялись.

Local ignored `examples/graphics/sonic-lab/C012/` содержит sealed art/code/receipts;
board — `contact-sheet-C005-C009-C012.png`. Parent-only protocol stops/reconciliation
и audit отдельно сохранены в **8-file** `analysis/C012-protocol-recovery-v1/`,
не внесены задним числом в sealed artist archive. Proofs/journals под lab:
`C012-v2-preexecution-validation.json`, `C012-accepted-offer-reconciliation.json`,
`C012-final-review-verification.json`, `C012-contact-sheet-analysis-collect-intent.json`.
R008 закрыт своим `finish`, `SONIC_LAB_SESSION_COMPLETE`; user services не тронуты.

C013 отдельно проверил whole-character controls с finish C012 и source-like
palm/cone placement. A был выбран только для placement-focused technical/live
сравнения; завершённый результат и отрицательный overall verdict записаны ниже.
Это art-method эксперимент, не новая production функция. Technical preparation
проверяла реальный direct-resource и accepted/applied result contract, не только
самосогласованные mocks. Новый runtime profile для C012 report не запускался;
прозрачный 32×32 target, authority/inspection/Undo сохранены. Artistic/browser/
full/Linux/release-приёмка и 15 часов работы не заявлены.

### После C012: точные MCP shapes в read-only guidance 1.2.1

Два сбоя C012 принадлежали внешнему driver, не executor: выдуманная resource
обёртка до согласия и ожидание `offered` после сохранённого server `accepted`.
В shared `graphics_skill` уточнено: decoded object сам является resource;
dimensions/revision находятся прямо в `scope.context`, не `context.canvas` или
`identity.revision`. Workflow теперь явно называет `status:'accepted'`,
`applied:true`, `working_revision`, отличает это от художественной приёмки и
file publication. После known applied response local assertion не является
основанием resend/renewal; сохранить failure evidence, не фабриковать report,
отдельная native publication требует отдельной authority. Sections по-прежнему
`workflow`, `tools`, `review`; discovery **1.2.1**. Executor, permissions, limits,
inspection coverage, replay/WAL/Undo и artwork bytes не менялись.

До реализации targeted RED — **4 failures**, 0 errors/skips: три отсутствующих
пояснения и current-dispatcher guide/actual-offer consistency. Actual executor
уже возвращал `accepted` — меняется guidance, не runtime application contract.
После реализации **57 source tests PASS**, 0 failures/errors/skips: skill,
preview, workflow, AI/stdio integration и AI security. Существующие assertions
сохранены; actual stdio теперь также проверяет direct approval resource/context
и accepted/applied/working_revision в единственном offer response. До сих пор
проверяются реальное contention, пять PNG, source alpha, one-Undo и cleanup.
Evidence: `skill-offer-contract-red.xml`, `skill-offer-contract-green.xml`.

Matching Windows **build06 собран, actual build return code 0**. Candidate
packaged Graphics/Modeling checks — **2 PASS**, 0 failures/errors/skips;
`packaged-build06.xml`. Все 21 production Graphics source совпадают с pinned
build intent и packaged bytes; реальный packaged discovery даёт **1.2.1**.
Fresh executable-use preflight не нашёл процессов на installed path; выполнена
atomic installation с fsynced intent, проверенными backup/staging/conflicts и
`os.replace`, без остановки user services. Installed SHA256:
`fb26d9e8d698c5b41ff6a7bc20023b196eaeced51c5af59912b450eaaef6cb3f`.
Backup `installed-before-build06.exe` сохраняет build05;
`install-build06.json` — `INSTALLED_HASH_VERIFIED`.

Intent/log `build06-intent.json`, `build06.log` под lab. **Installed scoped quick
PASS: 61 selected / 281 unit / 11 corpus**, 0 errors/skips; layers/limits/contract/
security PASS, 4 limits warnings, **native_complete=false**. Report
`quick-build06-installed.json` фиксирует actual installed hash выше и все checks
`ok`: packaged/source/guidance consistency, реальные HTTP/MCP workspace/contention,
security, Godot Graphics native/startup и Modeling lifecycle. Это scoped, не
full/Linux/release или browser-provider acceptance. После verification изменено
только пояснение его результата в документации; runtime/source не менялись.
Серия опубликована в development commit
`cc08b2129657f692c19e4b621c5a169a4eb889d9`; local/remote HEAD сверены.

Старые C001–C009/C012 receipts остаются историческими, их versions задним числом
не обновляются. R009 стартовал без drawing approval; отдельные C013 authority и
actual execution описаны ниже. Parent открыл offline boards и независимо проверил
128 manifest entries/129 total art files, все 9 сохранённых studies, raw/PNG/geometry
и presentation oracles без изменения art. A — 507 opaque/517 zero-transparent,
20 colors, 96 changed C012 coordinates; ни A, ни B/C не объявлены overall winner.
Proof `C013-art-review-verification.json`. Улучшение guidance само по себе не
объявляется улучшением рисунка или достижением target.

### C013: inward-grip comparison выполнен, overall win не установлен

После parent nomination A_INWARD_GRIP подготовлена отдельная
`candidates/C013/mcp_preparation_v1/`: 65 новых файлов и 129 исходных art files,
**194 preparation files total**, выбранные pixels не менялись. Parent независимо
проверил hashes/sizes/mtimes, 14 source inventory entries и current production
pure-domain replay всех пяти стадий. Batches **41/8/12/1/0**, восемь ролей,
шесть raster layers, исходный blank сохранён. Read-only pinned Python3.14
`verify_preparation.py` — **32 offline checks PASS**. Это не live acceptance;
проверка выбранных production protocol bodies с memory-only ports отдельно
квалифицирована в `C013-mcp-preexecution-validation.json`.

Matching actual build06/guide **1.2.1**, installed bytes и R009 image capability
проверены parent до отдельного нового native document/context approval. Driver
потребляет direct resource и server `accepted`/`applied:true`, не wrapper/`offered`;
в actual execution выполнены семь отдельных phases с честным чтением guides и
просмотром полученных stage images. **18 Graphics + 3 guide calls**, offer
request/response artifacts — **226.040/226.199 s** от исходного approval mtime,
ниже local guard 285 s; server authority по-прежнему 300 s. Повторов, renewal,
изменения preparation/approval или native controls со стороны child не было.

Сохранённый единственный offer — `accepted`, `applied:true`, ready revision8,
working revision1. Все семь immutable phase reports существуют; checkpoint
не stopped, active/next phase отсутствуют, ready validation завершена.
Actual raw native32/eye и checker8 images прочитаны parent. Независимые raw/indexed,
source-anchored runtime checker/nearest и eye-crop oracles PASS. Runtime checker
232/208, четыре source cells — не старый offline C013 checker 230/201 по две cells.
Строгий результат: **32×32, 507 opaque / 517 zero-transparent pixels, 20 colors**,
binary alpha/zero exterior и exact selected/actual/editable/native equality.
RGBA SHA256 `ce54efad6ea225d5c6be406f5b8e0f73bc60a593d65482680b055a8b28809958`;
native/export PNG `e7ca2f69c152b32d21a028fb21fdeaee6f2804d063413abb4bd315e06f9516d2`.

Parent отдельно выполнил реальный one Undo к untouched single blank layer и Redo
к шести слоям, затем native publication в безопасный `res://art/sonic-lab/C013/`.
Working revision3, COMMITTED `plan_905e3f5c0f8c640fd233c5ccf7cb4cc6#1`; publication
отозвала MCP context. Ни drawing, ни approval/offer не replayed. Receipt
`runs/R009/C013-publication.json`, journal `C013-publication-intent.json`.

Parent открыл actual native/checker/eyes и labelled ORIGINAL/STYLE/C012/C013 board.
Verdict **ARCHIVED_PLACEMENT_COMPARISON_NOT_TARGET**: inward palm/prop и видимая
диагональ cone полезны для сравнения размещения, cobalt finish и разделение обуви
сохранены. Но большой geometric palm теснит torso; grasp/elbow/crossed-arm relation
остаётся schematic. Cap-like quills/crown, compressed eye/nose/smile, короткие legs
и bar cuffs/stepped soles от C012 не исправлены. Обувь не менялась. Overall
предпочтения над C012, target achievement или user artistic approval нет.

Guarded collection/catalog PASS. Ignored `examples/graphics/sonic-lab/C013/`
содержит **310 sealed collected files**, base
`cc08b2129657f692c19e4b621c5a169a4eb889d9`, guide1.2.1 и build06 SHA256
`fb26d9e8d698c5b41ff6a7bc20023b196eaeced51c5af59912b450eaaef6cb3f`.
`C013-final-review-verification.json` независимо проверил все sealed published
C001–C009/C012/C013 hashes, все 194 preparation hashes/mtimes, approval bytes/mtime,
reference inputs, raw/editable/scene и committed/installed runtime equality.
Archived R009 transcript содержит **27 records**; C013 creation-through-publication
— **4–27**, 24 records, ровно **18 AI/3 skill calls и 8 PNG replies**. Каждый saved
request/response сверён, tool errors 0; первые три preflights не выданы за C013 calls.

Board сохранён без overwrite в local `contact-sheet-C012-C013.png`; parent-only
proofs, nomination и оба presentation helpers отдельно в **9-file**
`analysis/C013-placement-comparison-v1/`, не внутри sealed candidate. Journal
`C013-contact-sheet-analysis-collect-intent.json` — `COPIED_AND_ARCHIVED_VERIFIED`.
Новый runtime profile для этого art/report series не запускался; source/runtime
не менялись, guide improvement не выдан за artistic success. R009 пока owned/live,
но C013 consent отозван и не переиспользуется.

### C014: head controls отклонены offline, без лишнего MCP-прогона

Parent открыл `comparison-v3.png` с ORIGINAL/STYLE, actual C012/C013 и тремя
head controls. **NO WINNER**, selected study null; review
`reviews/C014.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`.
A_ARC_SWEEP оставляет удивлённый blank-eye expression; B_OPEN_TURN делает глаз
жёстче/вертикальнее; C_TAPER_LOCKS углубляет quill valley, но нижний кончик может
читаться как зуб. Кривые swept locks и source expression не решены. Все 512 pixels
в rows 16–31 byte-identical C012: grip, crossed arm, cuffs и soles не исправлены.

Независимый `C014-offline-rejection-verification.json` — **PASS**: 102 manifest
entries/103 total preparation files, hashes/sizes/mtime_ns unchanged, три manual
geometry replays, exact PNG/raw и independent nearest/checker/light/dark/eye/palm
oracles. Все native32×32, 20 цветов, binary alpha/zero exterior; A/B — 503 opaque /
521 transparent, C — 497/527. Это art-integrity checks, не новый shared staged-domain
или runtime profile. Исходные reference images и installed/committed build06 не
менялись. Ни C014 document, consent, MCP call, offer, publication, ни Undo не было.

Все исследования сохранены без изменения в ignored **108-file**
`examples/graphics/sonic-lab/analysis/offline-rejections/C014/`; board —
`preparation/comparison-v3.png`, рядом parent review/proof/audit/log. Journal
`C014-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`. Published candidate catalog и sealed
C001–C009/C012/C013 не менялись; rejected art не прогоняется ради счётчика.

### C015: quieter planes — локальный плюс, overall winner отсутствует

Parent открыл `v1/comparison.png`: A_QUIET_PLANES убирает яркую crown ribbon и
часть parallel banding, но helmet-like silhouette и source-unlike face остаются.
B_SELECTIVE_INK имеет те же geometry/face/palette, меняет 22 RGBA cells и не даёт
убедительного native-size преимущества. C_CURVE_SOFT остаётся blank/startled с
bar-like mouth. **NO WINNER**, selected study null;
`reviews/C015.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`.

`C015-offline-rejection-verification.json` — **PASS**: 55 manifest entries/56 total
preparation files, hashes/sizes/mtime_ns неизменны; три deterministic art replays,
exact PNG/raw и independent nearest/checker/light/dark/eye/palm oracles. A/B —
502 opaque/522 zero-transparent, 20 colors; C — 509/515, 21 colors. Все native32×32,
binary alpha/zero exterior. Lower-body **symbol geometry** совпадает с C012, но
общие B/D/L RGB меняют blue body pixels; byte-identical только non-fur RGBA ниже
y16. Это не исправленный grasp/pose и не полностью byte-identical body art.

Ignored **62-file** archive — `analysis/offline-rejections/C015/`, board
`preparation/v1/comparison.png`, parent proof/review/audit/oracle/log отдельно.
Journal `C015-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`. Source images, прежние sealed
published receipts/catalog и installed/committed build06 неизменны. Ни C015
document, consent, MCP call, offer, publication, Undo, нового shared staged-domain
или runtime profile не было; integrity не выдана за artistic success.

### C016: source-pose controls — без отбора и live replay

Parent прочитал `v3/comparison.png` и REVIEW: A_C005_PALETTE_CONTROL сохраняет
точную C005 occupancy/symbol geometry, меняя RGB palette, а не форму. B_SOURCE_CROSS
заново задаёт native spans по ORIGINAL; меньшие white/cyan masses открывают часть
cone, но helmet-like head, blank expression и crossed-arm grasp остаются слабыми.
C_SOURCE_ROUND имеет точные B silhouette/face и 19 lower material/contour changes,
без доказанного преимущества. **NO WINNER**, selected study null;
`reviews/C016.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`.

`C016-offline-rejection-verification.json` — **PASS**: 110 manifest entries/111
total files, hashes/sizes/mtime_ns сохранены; read-only archived-recipe verification
и три final art replays, exact PNG/raw, independent production PNG decoder и
nearest/light/dark/checker/eye/palm/shoe oracles. A — 426 opaque/598 zero-transparent,
25 colors; B/C — 438/586, 24 colors. Все native32×32, binary alpha/zero exterior,
девять roles по ≤3 tones. Offline matte 236/210/four cells не выдан за runtime
checker 232/208. Это art integrity, не shared staged-domain/native acceptance.

Ignored **116-file** archive — `analysis/offline-rejections/C016/`, board
`preparation/v3/comparison.png`; proof/review/audit/log отдельно. Journal
`C016-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`. References, sealed published
receipts/catalog и installed/committed build06 неизменны. Не было C016 document,
consent, MCP calls, offer, publication/Undo или нового runtime profile.

### C017: прямое уменьшение ORIGINAL — NO WINNER

Parent открыл `final/comparison.png`, HANDOFF и automatic controls. Исследование
использует pinned C005 decoded ORIGINAL cache, не новый JPEG decoder или STYLE
pixels. Border-connected near-white exterior, явно описанные material heuristics,
uniform fit всего source crop и coverage интегрируются в native32×32. Final S —
majority coverage, T — material/ink ownership, U — material-shadow relabelling при
неизменной occupancy. STYLE только показан как visual reference.

Одна **ручная source-аннотация** leg-gap seed `[382,538]` удаляет 713 source pixels
через flood; это не автоматическая anatomical segmentation. Ручных native edits
нет. Final fit: height31, dx+0.25, top0.75, alpha cutoff0.45. S→T меняет 95 RGBA
coordinates, T→U — 117, silhouette сохранён. Все три результата — 454 opaque/570
zero-transparent pixels; S/T 11 colors, U 14. Majority теряет выражение, ink priority
перегружает лицо/обувь, более мягкий contour не исправляет grasp/anatomy. **NO
WINNER**, selected study null; `reviews/C017.json` —
`OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`.

`C017-offline-rejection-verification.json` — **PASS**: 124 manifest entries/125
total files, hashes/sizes/mtime_ns сохранены; pinned Python3.14 `reduce.py check`,
fresh source-derived reconstruction, independent PNG/raw/alpha, coordinate,
nearest/background/feature-crop oracles, девять input pins. Offline checker —
223/225/228 versus 246/246/243, two-source-cell squares, не runtime checker.
Это art integrity, не shared staged-domain/native или новая runtime-приёмка.

Ignored **130-file** archive — `analysis/offline-rejections/C017/`, board
`preparation/final/comparison.png`, automatic board
`preparation/automatic/automatic-contact.png`; parent proof/review/audit/log
отдельно. Journal `C017-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`. Source images/cache, все 11 sealed
published candidates/catalog и installed/committed build06 сохранены. Нет C017
document, consent, MCP call, offer, publication/Undo или нового runtime profile;
отклонённая study не добавлена в published catalog.

Owned R009 после revoked C013 context завершён через собственный native `finish`:
`runs/R009/finish-response.json`, `R009-finish-intent.json`,
`OWNED_NATIVE_FINISHED`; session сообщил `SONIC_LAB_SESSION_COMPLETE`. Первый
process guard остановился до journal/native effects: вместо одного процесса
обнаружена проверенная venv/base-interpreter parent-child pair. После read-only
проверки завершён только owned fixture, без остановки пользовательских сервисов.
Исторические approvals не переиспользуются.

### C018: отделка source-grounded geometry — без winner

Parent открыл `study01/comparison.png`, actual saved B native32, HANDOFF и REVIEW.
A_SOURCE_PLANES сохраняет точные C017 T occupancy/materials, добавляя authored
cobalt planes и selective ink tones. Объём заметнее, но stepped bright crown band
по-прежнему читается как cap. B_FEATURE_REPAIR сохраняет A crown, меняет eye,
nose/muzzle, palm/cone и footwear: 103 semantic/symbol coordinates, **102 visible
RGBA changes**, два additions и одно removal. Один ink→nose retag имеет прежний
RGBA; число semantic edits не выдано за число видимых изменений.

A — 454 opaque/570 zero-transparent pixels, 26 colors; B — 455/569, 24 colors.
У B местами яснее white/green eyes и shoe materials, но nose/smile остаются
короткими marks, palm — boxy, exposed cone — слишком вертикальным, toes/cuffs —
схематичными. Ни palette/plane gain, ни closer source placement не доказывают
целостный художественный выигрыш. **NO WINNER**, selected study null;
`reviews/C018.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`.

`C018-offline-rejection-verification.json` — **PASS**: 67 manifest entries/68
total preparation files, hashes/sizes/mtime_ns сохранены; pinned Python3.14
read-only `study.py audit` и manual-recipe replay, independent production PNG
decoder и raw/rows/alpha/nearest/background/true32/eye/palm/shoe oracles. A material
ownership сохранён; B additions `(16,21)`, `(14,25)`, removal `(13,30)` проверены,
первые восемь rows A/B совпадают. До 10 roles/трёх tones; binary alpha/zero exterior.
Offline checker — 223/225/228 versus 246/246/243, two cells, не runtime matte.

Ignored **73-file** archive — `analysis/offline-rejections/C018/`, board
`preparation/study01/comparison.png`; parent proof/review/audit/log отдельно.
Journal `C018-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`. Inputs, все 11 sealed published
candidates/catalog и installed/committed build06 сохранены. C018 не добавлен в
published catalog; не было driver, native document/consent, MCP call, offer,
publication/Undo, shared staged-domain acceptance или нового runtime profile.

### C019/C020: contour и lower-body studies — обе offline rejected

Parent открыл ORIGINAL/STYLE, C019 `comparison.png` и actual B native32,
C020 `study01/comparison.png` и actual PF native32, прочитал оба HANDOFF/REVIEW.
C019 A_HOOKED_LOCK/B_OPTICAL_SWEEP вручную меняют upper16 C018 B: убрана широкая
яркая cap band, B near-eye немного круглее, нос отделён от синего bridge. Но
hook/rear taper всё ещё угловатые, nose — маленькая diagonal slash, smile — слабый
corner mark. Inherited lower16 не решает boxy grasp/footwear. B — допустимая
экспериментальная lineage base, **не winner или пользовательский выбор**.

C020 независимо от C019 проверяет BASE/P/F/PF на C018 B: P меняет palm/cone,
F — footwear, PF — точный disjoint union. P даёт более тёплую cone diagonal,
но сохраняет прямоугольный fist; F/PF делают angular shoes тяжелее. Ни локальная
ясность материалов, ни union не дали убедительного whole-character улучшения.
Оба parent `reviews/C019.json`/`reviews/C020.json` —
`OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`, selected study/live nomination null.

Independent `audit_c019_c020.py` — **PASS**, без импортирования artist generators:
последовательные C019 operations воспроизведены от blank upper/inherited lower,
C020 manual recipe spans/PF union — от pinned baseline. Отдельный production PNG
decoder сверяет PNG/raw/rows/alpha; проверены every exact8 pixel, native/enlarged
feature crops, light/dark/checker, complete coordinate deltas и palette limits.
Child C019 `verify.py` и C020 `verify_saved.py audit` тоже PASS; creation modes не
перезапускались, artist files не менялись. Это art integrity, не runtime acceptance.

- C019: **62 manifest entries/63 total preparation files**; A — 464 opaque/560
  zero-transparent pixels, 24 colors, 145 semantic/visible changes; B — 458/566,
  24 colors, 150 changes; B отличается от A на 48. Lower16 symbols/RGBA и palette
  точно сохранены. ORIGINAL crops — disclosed C005 decoded cache, не новый decode.
- C020: **106 total files**, включая **95-file** numbered study; BASE — 455/569,
  24 colors; P — 455/569, 25; F — 467/557, 23; PF — 467/557, 24. Changes — 0/14/41/55
  semantic/visible; upper16, ice и scope/union точны. True32 panels реально 192×32,
  sprites x0/x48/x96/x144; промежутки прозрачны, STYLE отдельно visual-only.

Оба native32×32/binary alpha/zero exterior. Proofs
`C019-offline-rejection-verification.json` и `C020-offline-rejection-verification.json`
сохраняют SHA256/size/mtime; C020 дополнительно pins 76 external files.
Ignored archives: **68 files** `analysis/offline-rejections/C019/`, board
`preparation/comparison.png`; **111 files** `analysis/offline-rejections/C020/`, board
`preparation/study01/comparison.png`. Parent proof/review/audit/log скопированы
отдельно. Journals `C019-offline-rejection-archive-intent.json` и
`C020-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes сверены.
Inputs, все 11 published candidates/2075 collected files/catalog и installed/
committed build06 сохранены; C019/C020 не добавлены в published catalog. Нет новых
driver/context/consent, MCP/offer/publication/Undo, shared staged-domain/native
или runtime-profile acceptance. Production defect на основании плохого art не заявлен.

### C021: цельный lower-body gesture не дал winner

Parent открыл saved `comparison.png`, оба actual native32 A_GESTURE/B_GESTURE,
ORIGINAL/STYLE и HANDOFF/REVIEW. A яснее показывает cone diagonal, но fist остаётся
сплюснутым white lozenge; footwear распадается на мелкие red/white steps. B даёт
кисти больше вертикальной массы, но она mitten-like и не обхватывает cone
убедительно; toes остаются angular/patchy. Exact inherited C019 B upper16 сохраняет
неудачные head/eye boundaries, tiny diagonal nose и слабый smile. Изменение
silhouette/material ownership и больше edits сами по себе не решили native32 read.
Parent `reviews/C021.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`;
selected study/live nomination null, target/user approval false.

Independent `audit_c021.py` — **PASS**: без artist-generator imports повторены
literal feature spans и полные semantic/visible deltas. Production PNG decoder
проверяет native art; отдельный bounded parent decoder читает большие inspection
boards, не ослабляя production limit. PNG/raw/rows/palette, binary alpha/zero
exterior, every exact8/matte/crop pixel, true32 strips и character/crop blocks на
boards совпали. Read-only child `run.py audit`/`verify.py audit` — PASS; creation
modes не перезапускались. ORIGINAL display — проверенный crop disclosed C005
decoded cache, не новый JPEG decode; STYLE отдельно visual-only, не art data.

- **123 preparation files**, root/nested manifests; все SHA256/size/mtime сохранены,
  **55 protected external files** без изменений.
- A — **460 opaque/564 zero-transparent pixels, 24 colors**, 100 semantic/visible
  changes, 65 material-role changes, occupancy +10/−8 относительно C019 B.
- B — **467/557, 24 colors**, 113 semantic/visible changes, 75 role changes,
  occupancy +15/−6; от A отличается на 43 visible cells. Upper16/ice и palette
  сохранены. Native32×32, root true32 panels 192×32 с transparent gaps.

Proof `C021-offline-rejection-verification.json`; ignored **129-file** archive
`analysis/offline-rejections/C021/`, board `preparation/comparison.png`; parent
review/proof/audit/reused parent utility/log отдельно. Journal
`C021-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`; каждый archived SHA256 сверен.
Все 11 published candidates: 2075 collected files, 11 отдельных provenance receipts
и catalog сохранены; installed/committed build06 и guide source неизменны. C021
не добавлен в published catalog. Нет driver/context/consent, MCP/offer/publication/
Undo, нового runtime profile или production-defect claim; integrity не art acceptance.

### C022: fresh blank-grid clusters тоже не дали winner

Parent повторно открыл actual ORIGINAL/STYLE JPEGs, saved `comparison.png`, оба
native32 `01_A`/`02_B` и HANDOFF/REVIEW. Более цельные red toes и упрощённые color
masses — локальные наблюдения, не whole-character успех. У A far eye слишком узок,
near-eye угловат; B добавляет white area без мягкого исходного expression. Nose
сливается с eye/muzzle boundary, mouth становится ступенчатой pink band. Crossed
arm слишком вертикален, white palm остаётся block-like и не обхватывает diagonal
cone убедительно. Тяжёлый flat sole и stepped straps не дают rounded footwear.
Parent `reviews/C022.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`;
selected study/live nomination null, target/user approval false.

Independent `audit_c022.py` — **PASS**: без artist-generator imports повторены
сохранённые blank-grid segments, порядок overpainting и каждая per-cell operation;
literal constants безопасно прочитаны через AST. Production PNG decoder независимо
сверяет native PNG/raw/rows; binary alpha/zero exterior, все NN/matte/crop pixels,
true32 panel blocks и character/crop blocks на board совпали. Большие inspection
images проверены отдельным bounded parent decoder, production limit не менялся.
Reviewed child `study.py audit` — PASS, inventory/bytes/mtime/modes до/после точны;
creation/seal modes не перезапускались, artist evidence не изменялось.

- **70 preparation files**, root/nested self-excluding manifests и **10 protected
  external inputs** сохранили SHA256/size/mtime; все artist files read-only.
- A — **511 opaque/513 zero-transparent pixels, 18 colors**; B — **522/502,
  18 colors**. Обе studies независимо созданы от blank, не наследуют C019 rows;
  **180 visible A/B differences** — сравнение, не derivation или quality score.
- Native art — transparent **32×32**. ORIGINAL board — exact verified crop
  disclosed C005 decoded cache, не новый JPEG decode. STYLE отдельно visual-only;
  C019 B отображён только как явно rejected comparison, не art lineage.

Proof `C022-offline-rejection-verification.json`; ignored **77-file** archive
`analysis/offline-rejections/C022/`, board `preparation/comparison.png`; parent
review/proof/audit/helpers/log отдельно. Journal
`C022-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, каждый archived SHA256 сверен.
Все 11 published candidates/2075 collected files, 11 provenance receipts/catalog
и installed/committed build06/guide source сохранены. C022 не попал в published
catalog; нет driver/context/consent, MCP/offer/publication/Undo, нового runtime
profile, production-defect claim или artistic acceptance.

### C023: source-space curves не сохранили тонкие границы при native32

Parent открыл actual ORIGINAL/STYLE JPEGs, saved `comparison.png`, оба actual
native32 и HANDOFF/REVIEW. A теряет hook и тонкие eye/muzzle edges, соединяет white
areas и оставляет false dark muzzle bar. B возвращает hook и делает некоторые
palm/cone/cuff crossings различимее, но не восстанавливает gentle expression,
отдельный oval nose и мягкий smile. Palm остаётся hard white cluster, обувь —
geometric seams/steps. Большая blue cap и угловатые face boundaries не дали
убедительного whole-character улучшения над уже rejected C022 B.
Parent `reviews/C023.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`;
selected study/live nomination null, target/user approval false.

Метод действительно другой: **40 authored source-space primitives**, 95 cubic и
17 quadratic segments, ellipses и 13 landmarks, а не source bitmap classification
или large-art resize. Геометрия прямо оценивается в **49 subpoints каждой из 1024
native cells** — 50176 visibility evaluations. При occupancy <17/49 cell прозрачна;
иначе выигрывает palette symbol с наибольшим visible count, z разрешает tie.
Это deterministic sampled coverage, не exact analytic area. Само наличие curved
paths/semantic labels не доказывает округлость итогового рисунка: при таком выборе
symbols тонкая граница может проиграть fill, а общая white область — слиться.

Independent `audit_c023.py` — **PASS**, без artist-module imports: inert AST data
восстановили source model/palette и literal correction groups; отдельная iterative
De Casteljau реализация повторила все source-space samples и 1024 saved ownership/
coverage decisions. Сверены полные A→B operations/reasons/evidence и RGBA deltas.
Production PNG decoder проверил native PNG/raw/rows/binary alpha/zero exterior;
every exact NN/matte/crop pixel и board art/reference blocks точны. Большие PNG
читает отдельный bounded parent decoder; production limit не менялся. Reviewed
child `study.py audit` — PASS, включая entire labelled board и sealed inventory.

- **81 preparation files**, root/nested manifests; **7 protected external files**
  сохранили SHA256/size/mtime. Audit не изменил bytes, mtimes, modes или attributes.
- A — **463 opaque/561 zero-transparent pixels, 14 used colors**; B — **463/561,
  15 colors**. B — один записанный **63-cell** optical pass поверх immutable A,
  occupancy +1/−1; model и render rule не переписывались. Native transparent32×32.
- Actual JPEGs открыты напрямую; ORIGINAL board использует verified disclosed
  C005 cache crop `[282,148,386,547]`, не новый JPEG decode. STYLE — отдельный
  pinned cached display, не palette/model/art data; rejected C022 B — comparison.

Proof `C023-offline-rejection-verification.json`; ignored **88-file** archive
`analysis/offline-rejections/C023/`, board `preparation/comparison.png`; parent
review/proof/audit/helpers/log отдельно. Journal
`C023-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived SHA256 сверены.
C022 preparation, все 11 published candidates/2075 collected files, 11 provenance
receipts/catalog и installed/committed build06/guide source сохранены. Нет C023
promotion, driver/context/consent/MCP/offer/publication/Undo или runtime profile;
poor art не объявлен production defect, integrity не artistic acceptance.

### C024: material-first/feature graph отклонён, даже при 16 passed checks

Parent открыл actual ORIGINAL/STYLE JPEGs, saved comparison, оба native32 и
HANDOFF/REVIEW. B показывает небольшой warm arm crossing и смягчает часть palm
edge, но angular white/green eyes не стали gentle expression. Compact nose и
short mouth не читаются убедительно; grasp остаётся hard white cluster, cuffs/
straps/toes — geometric seams/steps. C024 не стал whole-character winner.
Parent `reviews/C024.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`;
selected study/live nomination null, target/user approval false.

Ровно A/B на **byte-identical unapproved C023 model/evaluator/palette**: сначала
visible samples суммируются по semantic material, затем primitive family и tone.
Это не bitmap sampling/boosts и не larger artwork raster. Graph — 14 nodes/11
relations, source-supported reservations; правила/anchors/lock заданы до A.
**A сохраняет `warm_arm_into_palm` failure**: arm feature есть, но выбран navy,
а не warm tone. B — один **six-cell** optical pass: две warm arm cells и четыре
cool palm-edge cells, model/rules/A/alpha неизменны. **B проходит все 16 checks**,
но глаз/носа/улыбки/скруглённого хвата это не создаёт. Включая check с названием
`palm_white_core_optical_roundness`: он меряет coarse row-width pattern, не art.

Independent `audit_c024.py` — **PASS**, без artist-module imports: отдельный parent
source-space evaluator повторил 50176 samples, затем независимо пересчитаны все
1024 material/feature/tone count groups, chosen tones **при заданных сохранённых
source-supported reservations**, 16 graph pass booleans и literal six-cell B
operations/evidence/deltas. **Exact reservation optimization повторяет reviewed
child, а не независимый parent optimizer**; этот предел проверки записан в proof.
Production PNG decoder сверил PNG/raw/rows/binary alpha/zero exterior, every
NN/matte/crop pixel и board art/reference blocks. Отдельный bounded decoder читает
inspection PNG без изменения art limit. Reviewed `study.py audit` — PASS: полная
детерминированная allocation/reservation replay, entire labelled board и inventory.

- **96 preparation files/10 protected external inputs**, все SHA256/size/mtime и
  sealed file/directory modes/attributes/inventory сохранены; audit не пишет в C024.
- A/B — по **462 opaque/562 zero-transparent pixels, 15 used colors**; ровно шесть
  RGBA differences, silhouette/alpha exact. Native transparent32×32, не art resize.
- Actual JPEGs открыты; ORIGINAL board — disclosed C005 cache crop, не новый JPEG
  decode. STYLE — separate pinned C016 display, не palette/art data; C023 lineage
  явно rejected/unapproved, не автоматически признанная удачная геометрия.

Proof `C024-offline-rejection-verification.json`; ignored **104-file** archive
`analysis/offline-rejections/C024/`, board `preparation/comparison.png`; parent
review/proof/audit/helpers/log отдельно. Journal
`C024-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived SHA256 сверены.
C023 preparation, 11 published candidates/2075 collected files, 11 provenance
receipts/catalog и installed/committed build06/guide source сохранены. Нет C024
promotion, driver/context/consent/MCP/offer/publication/Undo или runtime profile;
poor art не production-defect claim, integrity/graph pass не artistic acceptance.

### C025: fresh native rows тоже отклонены; следующий контроль — только face topology

Parent открыл actual ORIGINAL/STYLE JPEGs, saved ORIGINAL/A/B board, оба native32
и HANDOFF/REVIEW. B перемещает green внутрь white margins, сокращает mouth, меняет
hook endpoint, открывает часть diagonal cone и сдвигает shoe whites. Но broad
light-blue forehead strip и ступенчатый hook всё ещё дают cap/helmet; eyes — mask,
отдельный square-ended dark nose и mouth не передают gentle expression. Near glove
остаётся pale block, cone узкий/вертикальный, cuffs/straps/toes — flat slabs/steps;
весь персонаж squat/wide относительно ORIGINAL. **NO WINNER**. Parent
`reviews/C025.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`; selected study/
live nomination null, target/user approval false.

Ровно два full-character manual native32 studies: A — literal authored coordinate
runs от blank grid, **sealed before inspection**; B — одна explicit **62-cell**
refinement, A не переписан. Нет bitmap reduction/vector coverage/optimizer,
предыдущих art/models/rows или C023 PNG helper; optional C024 comparison **не читали**.
Palette author-chosen: A **14 opaque colors**, B **15**; добавлен только третий red
tone для двух toe cells, прежние tuples exact. Ни один material не больше трёх tones.
Это не новая algorithmic method и не признание C022 manual-row опыта удачным.

Independent `audit_c025.py` — **PASS**, без artist-module imports: AST literal A
runs независимо восстановлены с blank grid, B — из всех 62 before/after/reason
operations. Production PNG decoder сверил native PNG/raw/rows/palettes, binary
alpha/zero exterior, every NN/matte/crop pixel. Отдельный bounded decoder читает
inspection PNG; parent проверил board artwork/reference/contact tiles, reviewed
child `audit.py` — entire labelled boards, все **30 PNG assets**, manifest/seals.
Контактный `clear` tile показан на light canvas; сам clear native PNG transparent.

- **58 preparation files/5 protected external inputs**: SHA256/size/mtime и полный
  sealed file/directory modes/attributes/inventory сохранены; audits не пишут в C025.
- A **531 opaque/493 transparent/14 colors**; B **530/494/15**, bounds обоих
  `[4,1,28,31]`, ровно 62 visible cell changes, одна occupied cell удалена.
- Native transparent32×32, enlargements — exact integer NN inspection, не art resize.
  Actual JPEGs открыты; ORIGINAL board — disclosed C005 cache crop, не новый JPEG
  decode/equivalence test. STYLE — separate verbatim pinned C016 display, не art/
  palette input; five pins не являются runtime/stdlib dependency-closure claim.

Proof `C025-offline-rejection-verification.json`; ignored **66-file** archive
`analysis/offline-rejections/C025/`, board
`preparation/inspection/ORIGINAL_A_B_board.png`; parent review/proof/audit/helpers/
log отдельно. Journal `C025-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived SHA256 сверены.
C024 preparation, 11 published candidates/2075 collected files, 11 provenance
receipts/catalog и installed/committed build06/guide source сохранены. Нет C025
promotion, driver/context/consent/MCP/offer/publication/Undo или runtime profile;
poor art не production-defect claim, integrity не artistic acceptance.

### C026: isolated face study отклонён; пять contrast edits не лечат geometry

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled ORIGINAL/rejected BASE/A/B
board, оба native32, HANDOFF/REVIEW и pre-B intent. A действительно убирает широкую
светлую forehead strip. Но curl и eye/muzzle edges остаются angular, near opening
расширяется низко и читается mask-like; отдельный трёхпиксельный nose square-ended,
warm smile — blunt stepped corner. B делает face details темнее, не меняет их
geometry. Inherited grasp/footwear и squat/wide silhouette остаются. **NO WINNER**.
Parent `reviews/C026.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`;
selected study/live nomination null, target/user approval false.

Ровно A и одна B refinement на **rejected C025 B**. A — literal manual top16 rows,
**60** visible BASE changes; B — **61** vs BASE и ровно **5** A→B `n→d` recolors:
`(8,11),(10,11)` bridge marks отдельно от nose `(5,12),(6,13),(7,13)`.
Новый authored tuple `d=[23,31,52,255]`, прежние colors exact. Нет resized art,
curve/coverage/graph optimizer или hidden full-character trial. Initial runpy
launcher не импортировал local helper и остановился **до art effects**; direct
pinned `-B` invocation создал один A. Оба variants sealed до их actual image review.

Independent `audit_c026.py` — **PASS**, без artist imports: AST literal A/B rows
и единственный added-color declaration независимо replayed; PNG/raw/rows/palettes,
binary alpha/zero exterior, every NN16/matte/crop pixel, complete BASE/A/B deltas.
Parent проверил board artwork/reference/face/contact tiles; reviewed child
`audit.py` дополнительно reconstructs entire labelled boards. Native art использует
неизменённый production decoder bound, большие inspection PNG — отдельный bounded
decoder. **Rows16..31 symbols/RGBA, весь C/c coordinate-symbol-RGBA set, exterior
silhouette и old palette tuples independently exact**, не только existing ice cells.

- **72 preparation files/11 explicit external inputs**: SHA256/size/mtime, sealed
  modes/attributes и full inventory unchanged; audit writes zero, pycache нет.
- A/B оба **530 opaque/494 transparent**, bounds `[4,1,28,31]`, **15/16 opaque
  colors**. B увеличивает detail contrast, не silhouette/feature geometry.
- Native transparent32×32; большие views exact NN only. Clear contact tiles имеют
  light backing, отдельные clear PNG сохраняют alpha. Actual JPEGs открыты;
  ORIGINAL display — disclosed C005 cache crop без fresh JPEG-equivalence claim;
  STYLE — separate exact C016 display, не art/palette input. Eleven pins не full
  machine/runtime dependency-closure claim.

Proof `C026-offline-rejection-verification.json`; ignored **81-file** archive
`analysis/offline-rejections/C026/`, board
`preparation/inspection/ORIGINAL_rejected_BASE_A_B_board.png`; parent review/proof/
audit/helpers/log отдельно. Journal `C026-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived SHA256 сверены.
C025 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет C026 promotion/driver/
context/consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance, earlier rejected studies не повышены задним числом.

### C027: taller native rebuild отклонён; B ухудшает scoop

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled ORIGINAL/A/B board, оба
native32, HANDOFF/REVIEW и declared B changes. Occupied **22×31** composition
вытянутее C025/C026; unequal white/green openings, два dominant rear points и leg
clearance присутствуют. Но curl/eye/muzzle/nose остаются angular, expression rigid;
warm forearm почти вертикален, glove/cone overlap schematic, footwear block-like.
B убирает brown mouth corner и достраивает часть нижней glove curve, но
**регрессирует ice scoop в staircase/wedge**. Это не 29 улучшений и не whole-character
winner. Parent `reviews/C027.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**;
selected study/live nomination null, target/user approval false.

Ровно fresh manual A из once-declared source-landmark/native plan **до A** и одна
predeclared **29-cell B correction** после frozen-A review. A/B sealed до своих
image reviews. `SOURCE_PLAN_SEAL.json` и `B_CORRECTION_SEAL.json` сохранены; B
добавляет **1** и убирает **2** occupied cells, palette unchanged. Нет source bitmap
classifier, curve/coverage/graph optimizer или hidden trial. Artist сообщает, что
earlier candidate art/rows/models не читал; parent не выдаёт это за independently
certified historical read telemetry. Ни narrower bbox, ни semantic labels не likeness
metric; C022/C025 manual и C023/C024 geometric studies остаются rejected.

Independent `audit_c027.py` — **PASS**, без artist imports: JSON scanlines replayed
с blank32, full A→B coordinate/token/RGBA changes independently exact; PNG/raw/rows/
palette, binary alpha/zero exterior, каждый NN/matte/crop pixel. Parent проверил
board artwork/reference/native-background tiles; reviewed child `audit.py --final`
дополнительно reconstructs entire labelled boards. Production art decoder bound
не изменён, большие inspection PNG проверены отдельным bounded decoder.

- **71 preparation files/6 explicit external inputs**, hashes/size/mtime, sealed
  modes/attributes и full file/directory inventory unchanged; audit writes/denied
  effect attempts zero, pycache нет. **35 PNGs**: 2 art, 28 views/crops, 5 presentation.
- A **476 opaque/548 transparent**, B **475/549**, оба **16 opaque colors**,
  exclusive bounds `[5,0,27,31]`, occupied size22×31; это не quality score.
- Native transparent32×32, enlarged views exact NN only. Actual JPEGs открыты;
  ORIGINAL board — disclosed C005 cache crop, STYLE — separate C016 display,
  не artwork/palette input. Нет fresh JPEG/cache-equivalence claim. Six pins не
  full OS/runtime dependency closure; local read-only seals не tamperproof ACLs.

Proof `C027-offline-rejection-verification.json`; ignored **80-file** archive
`analysis/offline-rejections/C027/`, board `preparation/boards/ORIGINAL_A_B.png`;
parent review/proof/audit/helpers/log отдельно. Journal
`C027-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived SHA256 сверены.
C026 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет C027 promotion/driver/
context/consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance, прошлые rejections не повышены задним числом.

### C028: diagonal grasp control отклонён; cone tip в B отделяется сильнее

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled BASE/A/B board, оба native32
и HANDOFF/REVIEW. На **rejected C027 A** warm arm идёт down-right яснее, white glove
более contiguous; B локально срезает square lower-right corner. Но arm остаётся
stiff staircase, glove angular bulb, rear hand omitted. Cool crease в B похож на
chip, clear space усиливает detached appearance слабого cone tip. Inherited rigid
face/brown mouth corner, square scoop и block shoes не исправлены. Parent
`reviews/C028.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**;
selected study/live nomination null, target/user approval false. Пять B edits —
не пять улучшений; локальный taper preference не whole-character selection.

Ровно один manual A и одна predeclared **5-cell B correction** после frozen-A
review, оба sealed до image review. Exact rejected BASE reproduction — не третий
authored output. Все изменения только y15..22 вне ice; **rows0..14/23..31**, весь
**15-pixel C/D coordinate-symbol-RGBA set** и palette tuples exact, без новых цветов.
Scoop regression C027 B не унаследован, но frozen scoop/face/footwear не approved art.
Это controlled revisit C020/C021 body failures при новых proportions, не novelty,
classifier/coverage/graph optimizer или обещание успеха.

Independent `audit_c028.py` — **PASS**, без artist imports: literal JSON scanline
replay, все BASE→A/BASE→B/A→B coordinate/token/RGBA deltas, native PNG/raw/rows/alpha,
каждый NN/matte/crop pixel, frozen rows/full ice/palette/bbox и board art/reference/
native-background tiles. Reviewed child `audit.py --final` проверил entire labelled
boards; zero-write/denied-effect checks PASS. Production art decoder bound unchanged,
большие inspection PNG — отдельный bounded decoder.

- **81 preparation files/15 explicit external inputs**, full hashes/metadata/
  file-directory inventory unchanged; pycache нет. **36 PNGs**: 2 authored native,
  28 view/crop derivatives, 2 BASE presentation, 2 references, 2 boards.
- BASE-visible changes **47/48**, A→B **5**; A **476 opaque/548 transparent**,
  B **474/550**, оба **16 opaque colors**, exclusive bounds `[5,0,27,31]`, size22×31.
  Это measurements, не likeness metric. Transparent native32×32, enlargements exact NN.
- Actual JPEGs открыты; ORIGINAL display — disclosed C005 cache crop, STYLE —
  separate C016 display без art/palette transfer. Нет fresh JPEG/cache-equivalence
  claim. Artist opening log — observation, не independently certified read telemetry;
  pins не OS/stdlib closure, local read-only seals не tamperproof ACLs.

Proof `C028-offline-rejection-verification.json`; ignored **90-file** archive
`analysis/offline-rejections/C028/`, board
`preparation/boards/ORIGINAL_REJECTED_BASE_A_B.png`; parent review/proof/audit/helpers/
log отдельно. Journal `C028-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived SHA256 сверены.
C027 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет C028 promotion/driver/
context/consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не пересматривает прошлые rejections.

### C029: unlocked head отклонён; B даёт pointed eye tip, не gentle expression

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled BASE/A/B board, оба native32
и handoff/review. На **rejected C028 A** A отделяет two-cell dark nose ниже/слева
от blue bridge, убирает broad straight highlight cap и prominent brown mouth corner.
Но near eye остаётся slab-like, green chunky, muzzle flat shelf, nose rectangular
dash. B сужает green и taper cheek, но вводит pointed white lower eye tip и abrupt
muzzle corners. Fixed square scoop, stiff angular grasp/cone и block shoes всё ещё
disqualifying. Parent `reviews/C029.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**;
selected study/live nomination null, target/user approval false. Шестнадцать edits —
не шестнадцать улучшений; local nose separation не whole-character selection.

Ровно manual unlocked-upper16 A и одна predeclared **16-cell B correction** после
frozen-A review, seals до image reviews. Exact rejected BASE reproduction — не третий
authored output. **Lower16 symbols/RGBA**, весь **15-pixel C/D coordinate-symbol-RGBA
set**, все **17 palette entries и palette file bytes** exact, новых цветов нет.
Upper silhouette намеренно не frozen: **11 alpha cells** отличаются от BASE. Это
revisit C019/C026 head failures с shape freedom, не novelty или обещание успеха.

Independent `audit_c029.py` — **PASS**, без artist imports: literal JSON replay,
exact BASE, полные BASE→A/BASE→B/A→B token/RGBA deltas и все16 B operations,
PNG/raw/rows/alpha, каждый NN/matte/crop pixel, lower16/full ice/palette,
board art/reference/native-background tiles, seals/manifests/full inventory.
Reviewed child `audit.py --final` дополнительно reconstructs complete labelled
boards; read-only/unchanged inventory PASS. Один synthetic write-guard denial —
преднамеренная проверка guard, не actual write attempt. Production decoder bound
unchanged; большие inspection PNG проверены отдельным bounded decoder.

- **87 preparation files/12 explicit external inputs плюс отдельно fingerprinted
  runner**, full hashes/metadata/file-directory inventory unchanged; **41 PNGs**
  decoded/replayed, не утверждение, что parent визуально открыл каждый файл.
- BASE-visible deltas **85/89**, A→B **16**; оба **467 opaque/557 transparent**,
  **15 used opaque colors**, exclusive bounds `[5,0,28,31]`, size23×31. Unused former
  mouth color остаётся в palette. Measurements не likeness metric; native transparent32.
- Initial clipped STYLE labels сохранены в `boards/STYLE_LABEL_FAILURE.png`;
  `STYLE_BOARD_REPAIR.json` — presentation-only repair, не sprite rerender. Actual JPEGs
  открыты; disclosed C005 ORIGINAL/C016 STYLE caches inspection-only, без fresh
  JPEG/cache equivalence, artwork/palette transfer или independent historical
  read-telemetry claim. Local read-only/hash seals не tamperproof remote storage.
- Первый parent check остановился **до proof/log writes**: parser ожидал только
  spaced scanlines, хотя inherited lower rows compact. Parent parser исправлен;
  artist/production unchanged. Это checker misuse, не production defect или art retry.

Proof `C029-offline-rejection-verification.json`; ignored **96-file** archive
`analysis/offline-rejections/C029/`, board
`preparation/boards/ORIGINAL_REJECTED_BASE_A_B.png`; parent review/proof/audit/helpers/
log отдельно. Journal `C029-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C028 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет C029 promotion/driver/
context/consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не меняет прошлые rejections.

### C030: fresh whole-character clusters отклонены; scoop/straps не спасают expression/grasp

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled A/B board, оба native32,
`HANDOFF-final.md` и review. B закрывает cyan scoop и делает shoe straps более
continuous, но white/green eyes остаются mask-like, nose/smile слабыми, muzzle
angular. Arm читается почти upright tan bar/wedge, fist — geometric mitten/diamond,
а не rounded diagonal grasp. Удаление forehead highlight уплощает broad blue head;
feet всё ещё широкие/slab-like. Parent `reviews/C030.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selected study/live nomination null,
target/user approval false. Восемьдесят два changed cells не восемьдесят два improvements.

Ровно fresh manual whole-character A from blank и одна predeclared **82-cell B**
после frozen-A review; stage seals до image reviews. Silhouette/face/scoop/grasp/
footwear unlocked вместе; prior candidate artwork/rows/recipes/models не reused.
Disclosed C025 pure helper и C005/C016 inspection resources разрешены отдельно.
Palette одна для A/B; B использует ранее unused tuple, не добавляет новый цвет.
Это deliberate revisit failed manual rebuilds, не novelty или promised solution.

Independent `audit_c030.py` — **PASS**, без artist imports: literal JSON manual-run
replay from blank, полная B declaration и все82 coordinate/token/RGBA/reason deltas,
PNG/raw/rows/palette/binary alpha/zero exterior, каждый NN/matte/crop pixel,
board art/reference/native tiles, stage chronology, оба manifests/full inventories.
Reviewed child `audit-final.py` дополнительно reconstructs complete labelled boards;
local/external entry–exit metadata unchanged. Это scoped consistency, не whole-machine
write attestation. Production decoder art bound unchanged; large inspection PNG —
отдельный bounded decoder.

- **67 preparation files/6 explicit external inputs**, включая runner; hashes,
  metadata/file-directory inventory unchanged. **30 PNGs**: 8 native backgrounds
  (включая2 authored clear sprites), 8 whole NN12 views, 12 crop images, 2 boards.
- A **539 opaque/485 transparent**, **16 used opaque colors**; B **538/486**,
  **17 colors**, exclusive bounds обоих `[5,1,29,31]`, size24×30. Measurements не
  likeness metric; artwork transparent native32, exact NN только inspection.
- `HANDOFF-final.md`/`audit-final.py`/`manifest-final.json` authoritative для final
  command/count/inventory: **66 self-excluded records/67 files**. Исторические
  handoff/audit/manifest retained, все62 original manifest records exact. Initial
  audit failure — Windows Path sorting против case-sensitive strings, не bytes drift;
  repaired audit сравнивает по path key, без изменения read-only evidence/sprite.
- Pre-output STYLE subtitle boundary failure retained в `presentation-initial-failed.py`,
  repair disclosed в `presentation-repair.json`; failed attempt не записал boards.
  Initialization quoting/encoding failures были до art effects. Actual JPEGs открыты;
  disclosed caches inspection-only, без fresh JPEG/cache equivalence или STYLE art/
  palette transfer. Local seals не tamperproof remote storage/read telemetry.
- Первый parent check остановился **до proof/log writes**: JSON path string передан
  в inspection decoder, ожидавший `Path`. Исправлен только caller; artist/production
  unchanged. Это checker misuse, не production defect или дополнительный art trial.

Proof `C030-offline-rejection-verification.json`; ignored **76-file** archive
`analysis/offline-rejections/C030/`, board `preparation/boards/comparison.png`;
parent review/proof/audit/helpers/log отдельно. Journal
`C030-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C029 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет C030 promotion/driver/
context/consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не пересматривает прошлые rejections.

### C031: saved integrity PASS, strict trial protocol FAIL; художественного winner нет

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled A/B board, оба native32,
`HANDOFF.md` и review. B делает cone diagonal и cuff separation яснее локально,
но green eyes превращаются в bars, nose теряет separate identity, expression
остаётся слабым. Forearm/fist angular, toes flat/slab-like; rounded source grasp
не получился. Parent `reviews/C031.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**;
selected study/live nomination null, target/user approval false. Selective interior
contour не дал убедительного whole-character likeness; 104 edits не104 improvements.

**Отдельный protocol failure, не оправданный integrity PASS:** перед единственным
saved A render validation уже собрала unsaved/unopened complete RGBA draft; после
этого исправили cuff spacing. Это **extra complete intermediate** по strict
no-hidden-complete-buffer rule, а не «только два trials» из-за отсутствия PNG-файла.
Два persisted sealed outputs и render counts A=1/B=1 не доказывают strict compliance.
`selection.json` явно ставит `strict_no_hidden_complete_buffer_compliance_claimed:false`;
parent proof/review — `strict_no_hidden_complete_buffer_protocol_pass:false`.
Transient draft независимо не восстанавливается; disclosure сохраняется как
exception/failure, не ретроспективно проверенное отсутствие иных drafts. Ранний
«only complete A» note в `A-author.json` retained и superseded disclosure, не стёрт.

Persisted A реконструируется из manual literal spans from blank; B — одна
predeclared **104-cell** correction после frozen-A review, palette unchanged.
Stage seals до image reviews. C030 artwork/recipes/models не использовались;
negative historical-read claims не independent telemetry. Допущены отдельно
disclosed C025 pure helper и C005/C016 inspection resources, не artwork inputs.

Independent `audit_c031.py` — **saved-artifact PASS**, без artist imports: literal
JSON A span replay и все104 B coordinate/token/RGBA/reason changes, PNG/raw/rows/
palette/binary alpha/zero exterior, каждый NN/matte/crop pixel, inspection/board
art/reference/native tiles, stage chronology, seals/manifest/full inventories.
Reviewed child `cycle.py audit` дополнительно reconstructs complete labelled boards;
local/external entry–exit metadata unchanged. Ни эта проверка, ни opening logs
не whole-machine write/read attestation, strict trial или artistic acceptance.
Production art decoder bound unchanged; large inspection PNG — separate bounded decoder.

- **61 preparation files/6 explicit external inputs**, включая interpreter; metadata,
  bytes и file/directory inventory unchanged. Manifest: **60 self-excluded records**.
- **38 saved PNGs**, не44: child **44 reconstructed artifacts** включает non-PNG
  stage records и boards. Два authored sprites не означают два complete trials.
- A **545 opaque/479 transparent**, **18 used opaque colors**; B **534/490**,
  **17 colors**; exclusive bounds обоих `[6,0,30,32]`, size24×32. Palette одна;
  measurements не likeness metric. Artwork transparent native32, exact NN inspection-only.
- Нет presentation repairs; string-path sorting check passed. Actual JPEGs открыты;
  disclosed ORIGINAL cache/STYLE display только inspection, без fresh JPEG/cache
  equivalence или STYLE artwork/palette transfer. Local seals не tamperproof remote storage.

Proof `C031-offline-rejection-verification.json`; ignored **70-file** archive
`analysis/offline-rejections/C031/`, board `preparation/boards/comparison.png`;
parent review/proof/audit/helpers/log отдельно. Journal
`C031-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C030 preparation,11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет C031 promotion/driver/
context/consent/MCP/offer/publication/Undo/runtime profile или production-defect claim.
Saved integrity PASS, strict trial protocol FAIL и artistic rejection не взаимозаменяемы.

### C032: A-only rejection; saved integrity PASS, mandatory metadata FAIL

Parent открыл actual ORIGINAL/STYLE JPEGs, `HANDOFF.md`, review, saved comparison
и actual `A/native32.png`. Vertical green irises вместо bars — локальный gain,
не likeness: eyes rectilinear/staring, dark nose block-like, mouth — blunt brown bar.
Glove скрывает почти весь cone; orange speck и detached pale fleck не объясняют
rounded grip. Arm/body fragmented, toes shallow/flat, head square/rigid. Parent
`reviews/C032.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selection/live
nomination null, target/user approval false. **B не объявлен и не rendered**;
`B NOT RUN` на board — label, не ещё один authored output.

A — fresh manual spans from blank, не inherited candidate layout. Сохранены
263 span declarations, metadata-only interval/overlap preflight, fixed plan и
pre-A seal, attempt-start и native artifacts sealed до review. No hidden draft
reported; saved chronology согласуется с A=1/B=0, но отсутствие unsaved intermediate
независимо hashes не доказывают. Palette authored; STYLE artwork/palette не source.

Independent `audit_c032.py` — **saved/count integrity PASS**, без artist imports:
AST literal plan/spans replay, полный transparent-baseline delta, PNG/raw/rows/
palette/binary alpha/zero exterior, каждый NN/matte/crop pixel, board art/reference
tiles, stage chronology/seals/manifest. Reviewed child `audit.py` reconstructs
complete labelled boards. Production art decoder bound unchanged; большие saved
inspection PNG проверяются separate bounded decoder. Это не whole-machine write
attestation, trial-history proof или художественная приёмка.

**Mandatory expanded metadata equality — FAIL; aggregate audit pass=false.**
Final child audit вернул **exit2**: content/count checks PASS, но на reads меняется
`st_atime_ns`. Parent независимо наблюдает тот же changed field. SHA256/bytes/
mtime/mode/attributes остаются stable; это **не** full-metadata unchanged. Access
times не восстановлены, filesystem policy не менялась, failed check не ослаблен.
Оба pre-seal failures/original auditor versions retained. Первый stop не содержит
field-level diagnosis: нельзя задним числом назвать его exact field access time;
second diagnostic/final/parent runs дают такую diagnosis. Reporting PASS по pixels
до failing exit не превращает обязательный FAIL в успех.

Отдельная preparation exception: optional exact C016 cache отсутствовал; первый
PowerShell script отказался запускаться из-за execution policy. Artist сообщил
повтор через **process-scoped Bypass**. Это retained exception, **не endorsed setup
или разрешение повторять обход**; parent его не повторял. Нет render/presentation
failure или нового sprite render для ремонта audit. Семь explicit protected files:
actual JPEGs, C025 pure helper, C005 ORIGINAL inspection cache, Python/PowerShell
interpreters и System.Drawing assembly. Не whole-machine exhaustive input telemetry.

- **57 preparation files**, все read-only; path-keyed manifest — **56 self-excluded
  entries**. Content и перечисленные stable pin fields сохранены; full metadata FAIL.
- **16 PNGs** = шесть standalone complete-character views, включая sole authored A,
  шесть crops и четыре boards; не шесть creative trials. **496 opaque/528 transparent**,
  **19 used opaque colors**, exclusive bounds `[5,1,27,31]`, occupied22×30.
  Transparent native32; NN16 inspection-only, не новая art resolution/likeness metric.
- Actual JPEGs открыты. ORIGINAL board использует disclosed C005 cache crop;
  STYLE — separate in-package reference decode. Нет fresh ORIGINAL JPEG/cache
  equivalence claim или STYLE art/palette transfer. Local seals не remote immutability.

Proof `C032-offline-rejection-verification.json`, child stdout/exit сохранены в
`C032-parent-offline-check.log`; ignored **66-file** archive
`analysis/offline-rejections/C032/`, board `preparation/boards/ORIGINAL-A-B.png`.
Journal `C032-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_WITH_METADATA_FAILURE`; все archived hashes
проверены. C031 preparation,11 published candidates/2075 collected files,
provenance/catalog и installed/committed build06/guide source сохраняют hashes и
recorded stable metadata, **не access-time equality**. Нет production-defect claim,
driver/context/consent/MCP/offer/publication/Undo/new runtime profile или promotion.

**Следующее действие:** C033/новый artist не запущен. Сначала разобрать
неудовлетворённое read-only metadata collection condition без timestamp restoration,
policy bypass или подмены прошлого FAIL; любое будущее contract decision фиксировать
prospectively, не выдавать за уже выполненную compliance. Не тратить следующий trial
на маскировку failure или isolated face patch при неисправленном whole pose. Live —
только после worthwhile whole-character nomination/tested driver/fresh owned consent.
Artistic/user/full/Linux/release/15-hour успех не заявлен.

## Оставшиеся скрипты и UID: проверенная серия — 5 декабря 2026

По запросу пользователя в серию включены 33 ранее неотслеживаемых `.gd.uid`
редактора и Godot-тестов, изменения `modeling.skill` 1.0.1 с тестами/документацией,
соответствующая установленная Windows-сборка и игнор локального
`.opencode/opencode.jsonc`. Правило `/examples/` сохранено; модели и спрайты
не возвращаются в индекс. Требования согласия, отдельного разрешения на
сохранение/экспорт и проверки конфликтов не ослаблены.

Проверка UID в изолированном Godot 4.6.3 — **PASS: `SCRIPT_UIDS_OK 33`**;
совпадений среди 155 UID редактора/тестов нет, исходные UID не изменились.
Scoped quick для `modeling.skill`, `modeling.editor`, `graphics.editor` —
**PASS: 22 selected / 246 unit / 14 corpus**, без ошибок и пропусков;
layers/limits/contract/security — PASS (4 limits warnings). Проверены реальные
Godot/native Graphics, жизненный цикл Modeling-панели и установленный Windows
runtime, включая совпадение упакованных исходников и новых правил skill.
SHA256 EXE: `465ffab086ffb31671615343a58db8435b53d83611b7047c5d2779a67ea7f59c`.
Evidence: `C:/Users/Lich/AppData/Local/Temp/opencode/uid-scripts-commit-20261205/`
(`series.json`, `uid-result.json`, `uid-import.log`, `uid-probe.log`, `quick.json`).
`native_complete=false`: не full/Linux/release-приёмка; mesh/UV, texel-density
и будущие z-fighting-проверки не реализуются этой серией.

## Локальный examples целиком исключён из Git — 5 декабря 2026

По уточнению пользователя правило `/examples/modeling/` расширено до `/examples/`:
спрайты и будущие тестовые результаты тоже не входят в исходники. Девять ещё
отслеживаемых файлов `graphics/sonic32/` сняты только с индекса; все 34 локальных
файла examples, включая сундук с пользовательской камерой и import-настройки,
сохранены, SHA256 до/после операции совпали. История Git не переписывается.
Файловая квитанция и снимок прежних спрайтов для проверок:
`C:/Users/Lich/AppData/Local/Temp/opencode/examples-ignore-20261205/`.

Все четыре sprite-проверки сохраняют прежние утверждения; каталог задаётся через
`GODOT_AGENT_SONIC_EXAMPLE_DIR`, по умолчанию `examples/graphics/sonic32/`.
Как проверки внешнего набора они помечены `needs_live`; явный запуск без ассетов
должен отказать, не пропускать тесты. Пять chest-проверок и их переменная каталога
остаются прежними. Реализация агента, runtime и игровые файлы не меняются.

Служебная проверка на неизменявшемся дереве — PASS: `quick` для `graphics.editor`
и `modeling.editor`, **9 selected / 243 unit / 11 corpus**, без пропусков;
layers/limits/contract/security — PASS, четыре limits-предупреждения.
Проверены прежние sprite/chest-снимки и фактический Godot/OpenGL, не изменённые
пользователем локальные ассеты. Негативный запуск без sprite-набора дал ожидаемый
отказ: три setup errors и один failure, ноль skips. Доказательства: `quick.json`,
`missing-assets.log`, `missing-assets.xml`, `missing-assets-result.json` и
`index-journal.json` в каталоге выше. `native_complete=false`: это проверка
исключения ассетов и сохранности прежних тестов, не исправление UV/видимости,
не гарантия против z-fighting и не full/Linux/release-приёмка.

В план и отчёт также внесено уточнение: единый физический размер текселя на всей
модели, с учётом разрешения текстуры, размеров граней и scale родителей.
Смена текстуры/размера детали не должна неявно менять или растягивать пиксели;
будущие проверки включают разные разрешения/пропорции PNG и scale по U/V.
Это требование к будущей доработке, не выполненное исправление.

## Замечания по сундуку: только план, без исправлений — 4 декабря 2026

Пользователь приложил три скриншота: через некоторые детали видны другие части
сундука, развёртка выглядит неправильной, физический размер пикселей текстуры
различается на деталях разных размеров. По его уточнению это могло относиться
к промежуточным состояниям: наличие всех симптомов в финале и причина пока
**не воспроизведены**. Предыдущие зелёные RGBA/импорт/анимационные проверки
не проверяли корректность всех граней/UV и одинаковую плотность текселей.

Дополнение 5 декабря, четвёртый скриншот: спереди рисунок досок правильно идёт
горизонтально, на краях/боковинах — вертикально. В план отдельно включена
ориентация UV по граням, независимо от масштаба: сохранить горизонтальный перед
и согласовать с ним боковые доски, не поворачивая целиком PNG/общий материал.
Предполагаемая связь с развёрткой ещё требует воспроизведения; ничего в модели
по этому замечанию сейчас не исправляется.

По явному запросу **не начинать исправления**: алгоритмы mesh/UV, материалы,
экспорт и локальный сундук не меняем. Замечания записаны в
[практический отчёт](chest-mcp-usability.md); приоритетный
[план](future.md#моделирование-и-текстуры-по-опыту-сундука): воспроизвести итоговый
и минимальный случаи → отделить геометрию/видимость от UV → согласовать плотность
текселей и ориентацию → RED/GREEN и сравнение native/export, затем удобство
preview, назначения материалов, шарнира и завершения асинхронных действий.

Уточнение пользователя внесено как обязательный будущий инвариант: **z-fighting
на моделях агента недопустим**. Рассчитывать конфликтующие поверхности с учётом
трансформаций, масштаба, глубины и движения до принятия/экспорта; опасную модель
отклонять с диагностикой. Требование и условия проверки записаны в план,
не реализованы; z-fighting как причина текущих скриншотов не подтверждён.

В `.gitignore` добавлен `/examples/modeling/`; ранее добавленные модели снимаются
с индекса **без удаления локальных файлов**, включая пользовательские изменения
import-настроек. История Git не переписывается. После clone моделей нет; ссылки
на локальные ассеты в отчёте не выдаются за файлы, поставляемые на GitHub.
Все пять проверок сундука сохраняются, каталог можно передать через
`GODOT_AGENT_CHEST_EXAMPLE_DIR`; исходниковые проверки теперь `needs_live`
как проверки внешнего набора. Явный запуск без набора должен завершиться ошибкой,
не новым skip. Следующий продуктовый шаг — разрешение пользователя на
воспроизведение и исправления, не самовольный запуск реализации.

Проверка служебного изменения — **5 декабря 2026**: scoped quick
`modeling.editor` + два chest-test файла **PASS: 5 selected / 192 unit / 7 corpus**,
без skips; layers/limits/contract/security guards PASS (4 limits warnings),
`native_complete=false`. Набор передан через `GODOT_AGENT_CHEST_EXAMPLE_DIR`
из неизменённого снимка ассетов коммита `8e53cb88`, а не исправлением локальных
пользовательских import-файлов. Отдельный запуск без набора ожидаемо отказал:
4 setup errors и 1 failure, ноль skips; первый проверяющий wrapper неверно ожидал
строку суммарных счётчиков, затем результат проверен по уже сохранённым пяти
именованным исходам без повторного pytest. Проверка не закрывает UV/просвечивание
или будущий z-fighting-инвариант. Evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/chest-plan-20261205/`
(`quick.json`, `missing-assets.log`, `missing-assets-result.json`,
`index-journal.json`). При снятии 17 файлов с индекса SHA256 всех 22 локальных
файлов каталога совпали до/после; существующие настройки импорта сохранены.
Позже контрольная сверка обнаружила отдельную локальную правку
`chest_animated.tscn` (UID/метаданные и добавленная Camera3D); её не перезаписывали
и не откатывали. Проверка выше относится к указанному снимку, не к этой новой
редакции сцены; наблюдение сохранено в том же index-journal.
Реализация агента и установленный runtime не менялись; full/Linux/release не заявлены.

## Физическая плитка текстуры для 3D — 5 декабря 2026

По последнему решению пользователя целая PNG соответствует тайлу 1×1 м:
например, 32×32 означает 32 текселя на метр, а 16×16 — 16 текселей на метр.
Это заменяет прежнюю трактовку о равном физическом размере пикселя у PNG разных
разрешений. Новые назначения текстур используют schema v3 и повторяемый режим
`meter_tile`; UV-привязки моделей v1/v2 сохраняются в прежнем режиме, а их
существующие материалы при явной миграции остаются `legacy`.

В домене Modeling добавлено физическое построение UV коробок и цилиндров с учётом
полной трансформации родителей; превью и экспорт используют одну логику. Для
коробок UV-оси отделены от порядка вершин, поэтому winding и видимость граней
при back-face culling не меняются из-за ориентации текстуры. Диалог назначения
поясняет метрический размер и включает repeat; инспектор различает новые и
legacy-привязки. Дополнены правила modeling skill, сериализатор и
[ADR-0120](adr/0120-meter-tile-uv.md).

Регрессии покрывают миграцию, legacy-сохранность, Undo/Redo, отражение/shear,
движение деталей, ориентации граней коробки, боковины и торцы цилиндра,
атомарный отказ и совпадение UV preview/export. На Godot 4.6.3 прошёл live
экспорт; изолированный OpenGL-снимок синтетической коробки показывает все грани
и горизонтальные доски спереди и сбоку. Godot headless editor разобрал 142 скрипта.
Modeling editor/skill, live, integration и security тесты завершились успешно;
scoped `quick --module modeling.editor` прошёл: 206 unit / 7 corpus / 16 selected,
guards PASS, четыре предупреждения лимитов, `native_complete=false`.

Windows-кандидат собран и прошёл packaged smoke на временном проекте:
SHA256 `1907c20e657f2a0f536fc2b467b9ec189355fb40a1644af7244003a4d4a62bd0`.
После проверки процессов кандидат установлен в
`python/dist/godot_agent_server.exe`; packaged live-тест на установленном файле
тоже прошёл. SHA256 установленного EXE совпадает с кандидатом:
`1907c20e657f2a0f536fc2b467b9ec189355fb40a1644af7244003a4d4a62bd0`.
Прежний EXE сохранён во внешней резервной копии
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-uv-installed-backup-c3034b21b61340289086cf5bd763293f.exe`.
Пользовательские и посторонние процессы не останавливались. Native Modeling-вкладка
и удобство полного рабочего процесса в этом окружении недоступны; делегированная
проба модели также не смогла получить native draft, поэтому это не считается
пользовательской приёмкой.

Это изменение UV, а не исправление жалобы на исчезающие/просвечивающие части
сундука: исходный дефект и его причина не воспроизведены. Z-fighting-инвариант
и объединение статических деталей с сохранением редактируемого исходника
остаются будущей работой. Полная, Linux- и release-приёмка не выполнялись.

## Повторная проверка сундука и постановка z-fighting — 5 декабря 2026

Текущий chest-example прошёл `tests/py/live/test_chest_example.py` на временной
копии. Затем штатный ModelingCore перевёл только копию документа schema v2 → v3:
деревянный материал получил `meter_tile`, железо осталось `legacy`; все 79 частей
сериализованы штатным `ModelingScene`. Godot 4.6.3 GL Compatibility отрисовал
8 углов крышки × 5 ракурсов × 3 диагностических режима (исходные текстуры,
непрозрачный материал, UV-grid) — 120 кадров. Пропавших поверхностей не замечено,
направленные доски на передней/боковых сторонах согласованы лучше. Временный импорт
сообщил об отсутствии UID и использовал текстовый путь; сцена успешно загрузилась.

Исходные ассеты `chest.gamodel.json`, `chest.tscn` и пользовательская
`chest_animated.tscn` не изменялись. Наблюдения относятся только к текущему
экспортированному примеру: прежний симптом и его причина неизвестны, native
Modeling preview с экспортом не сравнивался. Временные кадры/сценарии —
`C:/Users/Lich/AppData/Local/Temp/opencode/chest-repro-e81607d5d6b34070ad48452075e74753/`.

Пользователь предложил обнаруживать конфликтующие поверхности программно и
передавать модели адреса/имена для выбора решения. Сдвиг на 1 нм не считается
решением: в float/depth он может не пережить округление; простое назначение другой
текстуры также не устраняет конфликт геометрии. Следующий этап — согласовать
поддерживаемые пределы точности/масштаба, затем добавить адресную диагностику и
отдельное preview/Undo исправление. Инвариант z-fighting пока не реализован и не
доказан; автоматическое смещение произвольным epsilon не добавлялось.

### Первый диагностический срез: копланарные пары — 6 декабря 2026

Добавлен чистый междетальный анализ мировых треугольников. Он сравнивает только
одинаково направленные копланарные поверхности с пересечением положительной
площади, учитывает composed transforms родителей/shear/отражение и возвращает
один адресный свидетель на пару: детали, треугольники, площадь, мировые точку и
нормаль. Это advisory warning: геометрия, материал, render priority и текстуры не
меняются; сообщение явно говорит, что автоматическое исправление не применялось.
`draft_batch` сразу передаёт предупреждение модели, а `draft_offer` повторяет
диагностику после обычного пути применения. В AI scoped-передаче обе стороны пары
видны только если обе входят в одобренный контекст. Общий публичный порт
`modeling.core.diagnostic_feedback` дополнительно ограничивает имена разрешённым
полем `name`, а мировые геометрические детали — полями geometry/position/basis/
parent/pivot и выбранными цепочками родителей обеих деталей. Скрытые подробности
отмечаются `details_omitted`; при ID-only согласии имена и координаты не передаются.

Рабочая копия текущего сундука диагностирована без записи: 77 частей,
70 coplanar warnings и без исчерпания бюджета анализа. Небольшие пересечения
обрешётки/декора подтверждают, что warning должен оставаться решением человека или
модели, а не автоматической ошибкой либо молчаливым ремонтом; это не доказывает,
что любой из них создаёт видимый z-fighting. Сундук и его сцены не изменялись.

Бюджеты ограничены 250 000 сравнений пар треугольников и 256 предупреждениями.
При превышении отчёт указывает `surface_analysis_incomplete`/error с причиной
`comparison_limit` либо `issue_limit` и `valid=false`; общий статус не раскрывает
ID пар. Экспорт и принятие этой серией ещё не блокируются. Численный допуск классифицирует почти совпадающие
плоскости, но не является camera/depth precision гарантией. Motion range, близкие
непараллельные поверхности, целевые renderer, безопасное preview/Undo исправление
и gate до acceptance/export остаются незакрытыми — см. [ADR-0121](adr/0121-coplanar-surface-diagnostics.md).

Независимый read-only review воспроизвёл три ошибки до исправления: утечку имён
через restricted-field feedback, превышение лимита хранения отчёта и экстраполяцию
clipping-свидетеля за границы поверхностей. Добавлены RED→GREEN регрессии;
исправлены общая consent-проекция, отдельный предел находок и согласованная нулевая
граница clipping. Также проверяются малые треугольники при больших мировых
координатах, наружная нормаль при clockwise winding, shear/reflection и касания
без площади. Повторный независимый pure-Python аудит не воспроизвёл прежние
дефекты; это выборочная проверка, а не математическое доказательство всех входов.

Реальный кандидат EXE прошёл MCP → native HTTP → Godot 4.6.3 GL Compatibility:
`tests/py/live/test_modeling_surface_diagnostics.py` проверил немедленный feedback,
trusted native `draft_state`, отсутствие автосдвига, применение, один Undo и Redo,
сохранность постороннего файла и отсутствие публикации. Визуально просмотрен
`model-only.png` в отдельной временной fixture; это две совпадающие коробки,
а не сундук, provider-loop либо render-тест безопасного зазора. Evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-surface-native-4a548f7097674a24baacd8f64268c4f7/`.
Отдельная persistent MCP-регрессия проверяет ограниченный отчёт для 24 деталей
с длинными Unicode-именами, replay до/после применения и один Undo. Modeling
skill объясняет advisory warning, `repair_applied=false`, `details_omitted` и
запрет объявлять полный анализ при `surface_analysis_incomplete`.

Финальный стабильный quick для `modeling.editor`, `modeling.ai`,
`modeling.workspace` и `modeling.skill` — **PASS: 268 owner unit / 16 corpus /
61 selected**, guards PASS, четыре прежних limits warnings,
`native_complete=false`. Windows-кандидат собран из отдельного снимка 972
проверенных production-входов; кандидат, затем **установленный**
`python/dist/godot_agent_server.exe` прошли оба настоящих native/MCP и packaged
live-теста на отдельных временных проектах. SHA256 установленного файла:
`11adf05a4b83f4b2100148c6e4126c347151dcc7bef5ff162052e21bd0f92d96`.
Финальные installed evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-surface-installed-native-97c95777d29e40eb80385f3a235707e9/`.
Прежний EXE сохранён во внешней резервной копии; пользовательские процессы не
останавливались. Локальная среда Python 3.14, Linux-сборка и full/release-профили
не проверены этой серией; это не полный native gate или релизная приёмка.

### Native/export материалы и общий PNG — 6 декабря 2026

Продолжение оставшихся 3D-задач после диагностического этапа. Независимая
практическая проба U001 проверяет draft-инструменты, шарнир и восстановление
после ошибки в отдельном Temp-проекте; её запуск сам по себе не является
результатом или приёмкой. Параллельно для материал-паритета получены настоящие
RED → GREEN в Godot 4.6.3, без изменения рабочего сундука.

1. Новый тест нескольких материалов с одним PNG обнаружил, что повторный
   `PlaceholderTexture2D.take_over_path` лишал прежние объекты внешнего пути.
   Экспорт содержал пустые встроенные заглушки вместо части PNG-ссылок; чистый
   Godot подтверждал `get_image() == null`. Исправление в изолированном
   `modeling_scene_io.gd` переиспользует один **reference-only** объект на точный
   PNG-путь. Сам сериализатор по-прежнему не открывает ресурсы игрового проекта.
   Три материала сохраняют собственные цвет, metallic/roughness, filter и alpha,
   но ссылаются на одну загружаемую текстуру; исходный документ не меняется.
2. Реальный GL-тест сравнивает native `viewport.gd` с той же штатно
   экспортированной сценой: непрозрачный/прозрачный цвет, непрозрачный PNG и PNG
   с alpha, оба PNG также с прозрачным цветом — **шесть случаев**. До исправления
   обнаружены три неверных transparency mode и разность канала до 167.
   Native viewport теперь, как экспорт, включает blending по alpha цвета
   материала, а не по наличию PNG. Это сохраняет существующую политику экспорта:
   alpha PNG используется для blending только при alpha цвета < 1.
   Ограниченный decode PNG и запрет ResourceLoader для проектных ресурсов в
   preview сохранены; culling/depth/render priority не изменены.
3. После исправления свойства материалов совпали, оба кадра 960×540 совпали
   **пиксель-в-пиксель**, `max_channel_difference=0`, `mismatches=[]`.
   `native.png` просмотрен визуально: видны шесть тестовых пластин с синими
   подложками, включая прозрачность без PNG и клетчатую alpha. Это не chest,
   provider-loop, художественная приёмка или доказательство безопасного зазора.

Регрессии: `tests/py/live/test_modeling_export.py::test_multiple_materials_share_external_png_without_placeholder_or_property_loss`,
`tests/py/live/test_modeling_material_parity.py` и
`tests/godot/modeling/material_parity.gd`. GREEN evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-shared-texture-green-1e3c18717ff845da93d22d8002e3c77e/`
и `C:/Users/Lich/AppData/Local/Temp/opencode/modeling-material-parity-green-86404e57319046abaae50aea88625a95/`.
Стабильный scoped quick для `modeling.editor` — **PASS: 225 unit / 7 corpus /
6 selected**, guards PASS, четыре прежних limits warnings,
`native_complete=false`; все выбранные live-тесты запущены с настоящим Godot,
без skip. Отдельный native workspace smoke также прошёл. Внешний Windows-кандидат
собран из снимка 838 проверенных production-входов. Кандидат, затем установленный
`python/dist/godot_agent_server.exe` прошли packaged-source/runtime smoke и оба
нативных roundtrip — редактирование/history/recovery и публикация с rollback,
**по 3 live-теста**. Эти roundtrip используют непрозрачную геометрию и не заменяют
отдельную shared-PNG/alpha регрессию. Снимок публикационного viewport просмотрен:
геометрия корпуса, крышки и ножек видна, художественная оценка не заявляется.

Установленный SHA256:
`cd354afbb671446f260b309d9b0b19abd327c3495972ffa639158ab7ce9c08e0`,
46 774 994 байта. Прежний файл сохранён во внешней резервной копии
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-material-installed-previous-e46cb3d3611e4d819b514b1f633b831b.exe`;
перед заменой проверено отсутствие процесса на точном installed-пути,
пользовательские процессы не останавливались. Installed evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-material-installed-native-773309a595d84cf59ea17f8bc467400e/`.
Основная серия опубликована в `development` коммитом `d594d308`.
Независимый review подтвердил shared-PNG исправление, но обнаружил дополнительный
граничный случай: `alpha=0.999999999` округляется до 1 в Godot `Color`, хотя в
исходных данных она меньше 1. Native выбирал opaque по округлённому цвету,
а экспорт — blending по исходному числу. Новый RED воспроизвёл три расхождения
transparency и разность каналов до 167. Native теперь проверяет исходный
`color[3]`, как сериализатор. В регрессии две матрицы по шесть случаев, включая
alpha непосредственно ниже 1 и 0; обе GREEN с `max_channel_difference=0`.
Evidence: `C:/Users/Lich/AppData/Local/Temp/opencode/modeling-material-alpha-boundary-green-a07f06faebb24dd1b814aa9aa30e507e/`.
Это только native-коррекция: сервер и встроенный в EXE сериализатор не менялись,
SHA256 установленной сборки остаётся указанным выше.

Python 3.14 scoped-проверки не являются full/Linux/release-приёмкой. Полный
anti-z-fighting, motion/repair/gates и объединение статических деталей остаются
открытыми; следующая отдельная серия отвечает на usability-замечания U001.

### 3D usability U001: адрес грани, пространства и короткий hinge-рецепт — 6 декабря

Независимая практическая проба U001 завершилась через настоящий текущий Python
dispatcher и доверенный test-consent harness, **не native/provider acceptance**.
Построен редактируемый сундук 1.2×0.8×0.8 м: 14 деталей / 17 элементов, полый
корпус, ножки, независимая крышка и разделённые подвижные/неподвижные накладки.
Две намеренные coplanar-пары исправлены явной draft-трансляцией только накладок;
выбранные 5 мм не являются рекомендацией безопасного зазора. За 101 цикл шарнира
возвратная ошибка около 5.61e-15 м, корпус не сдвинут, offer снимается одним Undo.
Два сценария с повторами дали 60 вызовов / 0 API-ошибок; это **не provider rounds**.
Evidence: `C:/Users/Lich/AppData/Local/Temp/opencode/modeling-usability-u001-c0dd13f8-b389-404f-adc5-72720671ed88/REPORT.md`.

Обратная связь выявила не выдуманные новые команды, а четыре неудобства:
треугольный адрес без названия грани/пространства, недостаточно явные pivot и
local/world, непонятный ручной PNG/export handoff и лишние чтения итоговых frames.
В ответ сделаны ограниченные изменения:

- `face` / `other_face` и `face_space="element"` берутся из неизменённого порядка
  исходных box/cylinder-треугольников, не угадываются по повёрнутой мировой нормали.
  `coordinate_space="world"` явно относится к `point` и наружной `normal`.
  Для box есть `front/-Z` и остальные осевые грани, для cylinder — `side/N` и торцы.
- Локальные метки требуют одобренных `type` и `geometry`; world-данные по-прежнему
  требуют полей transform и видимых родительских цепочек. Отсутствие согласия
  не превращается в раскрытие скрытых имён/позиций. Лимиты анализа/ответа сохранены.
- Skill получил исполняемые JSON setup/open/close и narrow-read, объяснение
  element-local pivot, компенсирующего parent-space position и world-only center.
  Подвижные детали отделяются от корпуса; смешивать local/world для обратного
  вращения нельзя. Immediate batch feedback не требует повторного diagnostics.
- Таблица AI draft / native manual / unavailable честно передаёт PNG и публикацию
  нативным контролам и не обещает draft merge/export. Объяснено, что alpha PNG
  не включает blending сама: его включает исходная alpha цвета материала <1.

Регрессия сначала дала 16 `KeyError: face`; после изменения прошли осевые грани,
caps/side, reflected/sheared parent frames, restricted-field disclosure и
неизменность модели. Отдельный skill RED → GREEN проверяет новую инструкцию;
её JSON-рецепт исполняется реальным scoped dispatcher без лишнего diagnostic call.
Финальный стабильный scoped quick для editor/AI/workspace/skill, включая U002
регрессию и mesh/scope, прошёл: **288 unit / 16 corpus / 81 selected**,
guards PASS, четыре прежних limits warnings, `native_complete=false`.
Независимая практическая проба U002 завершилась на текущем исходнике: 8 AI-команд,
7 643 байта ответов, 0 ошибок основного draft-прохода; полный replay также прошёл.
Сундук под Y30 получил точные `front/-Z` / element / world адреса; обычная операция
изменила только накладку. Крышка с дочерним декором вернулась после 7 циклов без
накопления, finished offer отменён ровно одним Undo. Отдельная manual recovery-настройка
содержала 4 ошибки; все 39 вызовов и неудачные попытки сохранены и не выдаются за
безошибочный общий прогон или provider rounds. Это dispatcher/test-consent проба,
не native/provider/PNG/publication/render acceptance. Evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-usability-u002-20261206-022456-a1e2ff43/REPORT.md`.

По новому отзыву исправлено противоречие hinge-примера: `lid` теперь сразу группа,
`lid_panel` и `lid_band` — её дети; pivot/open/close применяются к группе. Новый
регрессионный случай сначала упал на `box != group`, затем исполнил опубликованный
JSON через настоящий scoped dispatcher и проверил движение/возврат обеих частей.
Пояснено, что summary bounds — мировой AABB, а не local dimensions. Ручная публикация
названа точно: «Модель → Сохранить / экспорт…», source `.gamodel.json`, выводимая
сцена `.tscn`. Для обязательного видимого preview/confirm нужно **до offer** отключить
включённый по умолчанию «Файлы без подтверждений»: отдельное файловое разрешение
может уже позволять автозапись сохранённой модели. Draft-consent сам по себе его
не выдаёт. Focused независимая перепроверка исполнила буквальные setup/open/close
и narrow-read из заново загруженной публичной skill без изменения JSON: panel и
band перемещаются вместе, оба сохранили parent и вернулись точно, hinge неподвижен.
Прежняя group-vs-box путаница признана устранённой. Публикация/toggle сверены read-only,
не выполнены в UI. Оригинал и replay дали 18 вызовов / 32 138 байт ответов, 0 API/
harness errors и 0 provider requests; это не provider rounds. Evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-usability-u002-followup-20261205T234412Z-d87c14fc/REPORT.md`.
Ещё одно небольшое замечание исправлено: `receipt.affected_ids` перечисляет напрямую
изменённые записи, а не всех перемещённых потомков группы. Regression сначала
выявил отсутствие точной формулировки, затем сопоставил receipt `['lid']` с реальным
движением и возвратом обеих детей; формат receipt и API не изменены.
Архитектурное уточнение —
[ADR-0121](adr/0121-coplanar-surface-diagnostics.md).

Отдельная родительская проверка восстановленного U001-исходника прошла штатный
экспорт и реальный Godot 4.6.3 Compatibility: 14 mesh-деталей, закрытая и открытая
на 75° крышка, три ракурса, шесть просмотренных кадров. Полый корпус и независимая
крышка видимы; исходный recovery-документ и экспортированные bytes сохранены.
Это не исходная native-публикация, не provider/artistic acceptance и не доказательство
безопасного depth-зазора. Evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-u001-visual-13a89221e87c4856878fc7e63dbbb782/`.

Восстановленная pre-Undo модель U002 под Y30 отдельно экспортирована и просмотрена
в том же реальном renderer: 13 mesh-деталей, закрыто/75°, три ракурса. Шесть кадров
показывают полый корпус, независимую крышку и движущиеся с ней полосы; recovery-source
и обе сцены побайтово сохранены. Это родительский render восстановленного draft,
не native publication, provider, художественная или depth-safety приёмка. Evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-u002-source-visual-ff72b672a63047b38c1023308aff6edb/`.

Финальный Windows-кандидат включает также последний focused-feedback и уже
закоммиченный Graphics G003: внешний tracked-only снимок `1a702daf` плюс ровно
четыре объявленных modeling production-изменения, 838 входов с SHA256. Игнорируемые
локальные файлы не перечислялись и не читались. Embedded allowlist подтвердил все
781 ожидаемый Python-исходник и его байты, без посторонних. Все четыре progressive
секции skill вместе занимают 10 670 UTF-8 байт, ниже лимита 16 000.
Точный кандидат прошёл оба теста: настоящий native/MCP semantic feedback/Undo/Redo
и packaged-source/runtime smoke. После повторных проверок source/hash и отсутствия
процесса по целевому пути он установлен в `python/dist/godot_agent_server.exe`.
SHA256: `435332c7c4a7c5e6c197ed2a000607b2f978c6b7cffabd6292d3897b5238c357`.
Предыдущая сборка `3ce19841…` сохранена во внешней копии
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-usability-verified-previous-535de9f26017493b8c23e4426c0c70c1.exe`;
чужие процессы не останавливались. Уже установленный файл отдельно прошёл те же
два native/MCP и packaged теста, SHA256 после прогона перепроверен. Installed evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-usability-verified-installed-native-de7d6566882a490ca18b98f21c70ebdb/`.
Candidate evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-usability-verified-candidate-native-af27805034dd429085dd67938121ffcd/`.
Manifest, embedded allowlist и installed record:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-usability-verified-snapshot-8c3febf44fc34e459e0f5be1e5998c5c/`.
Это локальная scoped-проверка Python 3.14 / Godot 4.6.3, не full/Linux/release-приёмка.

Гарантия против z-fighting, motion/depth analysis, отдельный preview/Undo repair,
acceptance/export gates и static merging остаются открытыми. Рабочие chest-ассеты,
Graphics-код, native production UI и чужие документы этой серией не меняются.

### Оставшийся 3D-план: явный статический экспорт — 6 декабря 2026

Пользователь запросил завершение всех оставшихся этапов. Это не переобъявляет
весь backlog закрытым: independent acceptance-аудит отдельно сохранил M01–M17,
genuine panel/provider, native chest/UV, whole-action completion и depth/motion
как незавершённые. Отчёт:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-remaining-audit-20261206-cb06a698b8944115aa6687880a3dff04/REPORT.md`.
Для anti-z-fighting пользователь выбрал **проверяемый профиль**, не универсальную
гарантию для любых камер/GPU/анимации. Численный/continuous-motion review показал
потерю 10 µm геометрии в binary32 около X=999999 и контакт между сэмплами hinge;
фиксированный нанометр и проверка только нескольких углов недопустимы.
Точные новые ограничения и проверяемый repair/gate пока не реализованы.

По [ADR-0122](adr/0122-static-group-export.md) добавлен владелец `modeling.compiler`:
opt-in compilation прямых видимых непрозрачных primitive-детей выбранных групп,
материальные поверхности в одном mesh, исходные UV/нормали/треугольники и source
без изменения. Nested moving groups, hidden/translucent parts не сливаются.
Default export остаётся прежним DTO 1. Новый data-only DTO 2 сохраняет старые
primitive/aggregate/координатные/файловые лимиты и изоляцию serializer от игры.
«Цельная модель» здесь означает batching, не weld, Boolean или удаление внутренних
поверхностей. Не обещается ни FPS, ни решение z-fighting.

Native «Экспорт статики…» предлагает явный выбор и полный before/after preview;
этот путь не auto-confirms даже при обычном autosave-разрешении. Выбор связан
с immutable publication/replay; смена выбора с тем же request ID — конфликт.
Обычное следующее сохранение снова обычное, оптимизация не скрытый глобальный режим.
Источник и сцена проходят прежние confirmation/WAL/rollback. SEC-MODEL6 и
security-тесты проверяют native-only authority, отказы до записи и malformed DTO.

Независимый audit проверил affine/shear/reflection, UV/materials, пагинацию 205
деталей и 21 malformed DTO. Он нашёл valid group ID `world`, ошибочно совпавший
с world-frame sentinel, и потерю optimization-summary в recovered preview.
Оба исправлены с RED→GREEN: `{'group':id}` не меняет старую строку `world`,
а `publish_list` возвращает уже сохранённую summary без перекомпиляции.
Report: `C:/Users/Lich/AppData/Local/Temp/opencode/modeling-static-audit-6fecb90878fb4e74b6c25c4003fbeb43/`.

Compiler unit/integration/security/real-Godot selection прошёл (30 тестов).
Реальный renderer сравнил world positions/normals/UV/materials, независимую крышку
при 0°/45°/75° и 7 → 4 mesh-узла, сохраняя source/scene bytes. Первый fixture
дал zero pixel/channel difference; допуск до 307 edge-пикселей из 307200 остаётся
явным из-за различного float baking. Добавлена отдельная проверка valid ID `world`.
Это не benchmark FPS и не native/provider/full/Linux/release acceptance.
Compiler selfcheck теперь исполняет четыре hand-enumerated случая через реальные
активированные public ports, без пустого корпуса и ослабления общих guards.

Отдельная временная копия исходного сундука сравнена при 0°/45°/98° в одинаковой
Godot 4.6.3 Compatibility demo: 77 mesh / 77 surfaces → 2 mesh / 8 surfaces,
1 256 треугольников в обоих вариантах. Двенадцать post-warmup samples на угол
показали 156 → 18 draw calls всего viewport, включая окружение/UI/проходы.
Это парное измерение этой сцены, не FPS-бенчмарк и не универсальное ускорение.
Оба итоговых кадра просмотрены: корпус полый, крышка независима, рисунок сохраняется.
Source/пользовательские сцены не менялись; команды/хеши/счётчики/изображения:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-static-chest-comparison-706acf942a3049448c8f8b3046279d82/`.

Stable scoped quick `modeling.compiler`/`modeling.editor`/`modeling.workspace`
прошёл: 282 owner unit, 14 corpus и 25 selected (включая real-Godot и security),
guards PASS, четыре прежних limits warnings, `native_complete=false`.

Независимая actual native/HTTP usability-проба проверила valid `world`, nested lid,
неизменный source, восстановление PREPARED и возврат ordinary-save к отдельным
деталям. Три подтверждённых UX-дефекта исправлены: пустой список разворачивается
по ширине и не разрешает подготовку; eligibility/count/reason возвращает compiler
через `publish_groups`, неподходящие группы отключены, отказ сохраняет выбор/путь;
старый PREPARED view-only, явная переподготовка создаёт новый план и полный preview.
Старое подтверждение по-прежнему отклоняется `stale_plan`, без обхода authority.
Report: `C:/Users/Lich/AppData/Local/Temp/opencode/modeling-static-usability-1a7bdd46197242628ab0b5962749843d/`.

UX-кандидат `a35abb8779bf3c10d2347b17a4813b481bc4c5461c0ffc0f4ef649d18b3485d5`
собран из tracked committed G004 плюс объявленные static overrides/new compiler;
локальные ignored Python не перечислялись и не читались. Все 786 embedded raw
Python совпали с allowlist/хешами. Точные static native, packaged-source/runtime
и inherited Graphics roundtrip прошли (3 теста):
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-static-ux-native-2e549d3b07d94fdd860bbd84d9763a8b/`.
Native fixture проверяет пустой/ineligible выбор, отказ с сохранением пути,
cancel без файлов, session renewal, view-only preview, новый reprepare,
confirm, independent hinge и точный rollback. Итоговый кадр просмотрен.
Независимая перепроверка всех трёх UX-исправлений прошла: 44 actual native/HTTP
обращения, readable empty state, server eligibility и retained refusal,
view-only recovered plan, обязательный новый preview перед первой записью.
Report: `C:/Users/Lich/AppData/Local/Temp/opencode/modeling-static-usability-recheck-1a3db10f6398404ba38510748b82138a/REPORT.md`.
Её дополнительное замечание тоже исправлено: критичные one-shot/view-only notices
теперь отдельные видимые labels рядом с действиями, вне прокручиваемой summary.

Точный Windows UX-кандидат установлен; предыдущий EXE сохранён вне проекта,
чужие процессы не останавливались. Installed native static и inherited Graphics
прошли. Обычный packaged-check текущего общего checkout честно завершился FAIL:
параллельный safety-worker уже создал новый `safety/api.py`, отсутствующий в
замороженной static-сборке. Проверка source equality не ослаблялась и safety не
исключался из её списка. Для публикации этой отдельной серии unchanged quick
выполнен на полной frozen reference (committed G004 + только объявленная static
серия) с настоящим установленным EXE: все guards, 282 owner unit, 14 corpus и
30 selected, включая real-Godot render/security/native/packaged/Graphics,
PASS без skips; `native_complete=false`. Производственные байты, 786-source
allowlist и installed SHA256 `a35abb8779bf3c10d2347b17a4813b481bc4c5461c0ffc0f4ef649d18b3485d5`
совпали. Frozen source и отчёт:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-static-verified-series-3b6436c0033747da8680263f26c202e2/`.
Read-only Git identity использована от development, без новой ветки/worktree;
source-stability guard прошёл без исключений. Это приёмка static-серии, **не**
общего дерева с незавершёнными safety/UV/async или full/Linux/release.
Чужой Graphics WIP, debugger-документы, рабочие chest-ассеты и процессы сохранены.

По просьбе пользователя внешние provider API больше не вызываются. OpenCode-
субагент выполнил genuine model-directed MCP-пробу через отдельный copied installed
`69e06c82…`: 9 настоящих `modeling_ai` вызовов в двух native-approved scopes,
полый hinged box, адресный repair накладки и два APPLIED offer. Native проверил
полный one-Undo, ручную крышку → только выбранные накладки → scope-Undo с сохранением
manual edit; без публикации ассетов. Процессы/consent закрыты. Это actual MCP
workflow evidence, не genuine panel-provider или clean native/release gate:
в логе startup/teardown renderer/resource errors, и более новый UX-кандидат
этой пробой не сертифицирован. Report:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-opencode-live-aa3cc848d916/trial-report.md`.

### Offline startup: отсутствующий bundled updater — 6 декабря 2026

Новый ordinary-EditorPlugin probe настоящей точки входа воспроизвёл engine
`ERROR: Failed to open …godot_agent_server.exe` на чистой установке без EXE/cache.
Сам workbench и disable→reenable работали, но строгий offline gate был FAIL.
`agent_updater.gd` теперь отказывает существующим точным сообщением **до** выделения
helper job, mkdir и copy. OS-вызовы/аргументы не менялись; в security audit добавлена
лишь одна точная SHA/byte-offset запись с сохранением всех исторических разрешений
и deny-path тестов. Ни cache, ни helper, ни server_path не подставляются тестом.

RED: три entrypoint-проверки на настоящем Godot 4.6.3. GREEN: те же три и девять
неизменённых native security cases — **12 PASS**, прежняя renamed-addon/raw-ZIP
проверка — ещё **1 PASS**. Scoped `deployment.updates` quick — **PASS**, включая
guards, 2 owner unit / 6 corpus / 12 selected, без skips и source drift. Evidence:
`C:/Users/Lich/AppData/Local/Temp/opencode/addon-updater-no-helper-77724f1fac3a406080506f8e95b9889f/`.
Родитель повторил полный uncached enable→disable→reenable через публичный
EditorInterface и действующий `plugin.cfg` без установленного сервера — **1 PASS**,
без engine errors: `modeling-offline-updater-green-34c14e9a2f51478dadb0b64d6bc4f2d3`
в том же Temp/OpenCode. Это отдельное исправление offline startup, не завершение
UV/safety, genuine panel-provider, всех M01–M17 или full/Linux/release-приёмки.

### 3D: текущая UV/safety серия и общий локальный кандидат — 6 декабря 2026

Локальная UV-схема v4 сохраняет настройки по адресам граней, совместимость старых
привязок и точность дробных физических размеров плитки. Native transport использует
полноточную отправку и bounded exact-decimal декодер ответа; inspector/client
precision и UV-widget регрессии — **26 PASS**, без skips. Полный v4 roundtrip
migration/save/history/export на собранном кандидате — **1 PASS**.

Условный `modeling.safety` отчёт разделяет валидность источника, математическую
квалификацию и renderer evidence. Независимый adversarial rerun чистого домена —
**196 PASS**; safety owner suite — **102**, corpus — **4**. Исправлены bounded
refusal malformed motion, точный учёт pending intervals и ранний отказ при нулевом
triangle budget. Triangle counter не является жёстким лимитом памяти/времени.
`renderer_evidence` остаётся `not_attested`, а opt-in publication fail-closed.
Native safety controls/layout/repair roundtrip на кандидате — **3 PASS**.

Общий Windows-кандидат собран во внешнем frozen snapshot с committed Graphics G005,
tracked и разрешёнными owned inputs; **849 package inputs**, SHA256
`072a420df690baa8fe29477f462f995f88f132eb364277da08e36fb879f46cf4`:
`C:/Users/Lich/AppData/Local/Temp/opencode/modeling-3d-final-current-ca08edaf8f574f49bec535d01b8b2100/`.
Кандидат не устанавливался в `python/dist`. Package/source equality и runtime
smoke — **1 PASS**, UV mapping backend — **1 PASS**, async completion/budget —
**2 PASS**. Единый нативный набор Godot 4.6.3 прошёл **8 тестов**: UV views с
временной копией chest, workspace, реальный offline plugin lifecycle,
manual/publication roundtrip, crash recovery и Graphics roundtrip. Chest assets
проверены на неизменность.

Scoped quick: `modeling.editor` — 242 owner / 7 corpus / 27 selected;
`modeling.safety` — 102 owner / 4 corpus / 129 selected;
`modeling.workspace` — 76 тестов; без skips. Contract, architecture, diff и limits
guards прошли; нарушений лимитов нет, сохранены пять существующих предупреждений.
Precision evidence: `modeling-current-json-uv-precision-e68d546e7b05436399a447990cc1f48e`;
native boundaries: `modeling-current-native-boundaries-green-d1d83e802cd5496887f999e6a120e6c0`.

Graphics acceptance oracle теперь клонирует recipe с сохранением integer types:
Godot JSON stringify→parse сам превращает integer Variant в float. Runtime и строгое
сравнение не ослаблялись; native Graphics roundtrip прошёл. Изменение теста отдельно
опубликовано commit `104231df255fb7f8e0ff59764ed9a7b9eb978757`.

**Открыто:** новый genuine MCP/model-authored прогон не выполнен; попытка на новом
кандидате закончилась timeout до подтверждённых model calls. Managed OpenCode API
не используется до подтверждения ротации ранее раскрытых credential-полей. Старый
MCP trial был на другом EXE и не закрывает этот блокер. Встроенный panel/provider
loop и M01–M17 остаются отдельной обязательной приёмкой. Математическая квалификация
не является renderer acceptance; `native_complete=false`, full/Linux/release здесь
не заявляются.

## Графика в разработке; сундук через MCP — 4 декабря 2026

Пользователь оценил повторные два рисунка как сомнительные. Художественная
приёмка **не пройдена**, несмотря на успешные технические проверки ниже.
По его решению Graphics сохраняется в разработке и пока применяется к текстурам
и более контролируемым задачам. Обсуждённые силуэты, визуальная обратная связь,
локальные правки и игровые критерии записаны в [планы](future.md#графика-в-разработке-визуальный-цикл-и-локальные-правки),
а не выдаются за уже работающие возможности.

Прикладной запрос выполнен: сундук создан реальными Modeling/Graphics MCP
штатного workbench и установленного runtime. Локальное описание —
`examples/modeling/chest/README.md`.
79 элементов / 77 деталей / 1 256 треугольников; полый корпус, отдельная крышка,
два 32×32 редактируемых тайла дерева/железа. Геометрия — 5 Modeling-AI вызовов,
текстуры — 28 Graphics-AI, 10 PNG-превью; Undo/Redo и штатные публикации пройдены.
PNG назначены существующими нативными диалогами обмена ресурсами. Старый внешний
MCP на чужой fixture не использовался для записи; пользовательские процессы
не останавливались. Доставленные файлы лежат в основном `examples/modeling/chest/`.

**Не подмена возможностей:** анимация и презентация добавлены обычной отдельной
Godot-интеграцией поверх экспорта, не MCP animation tool. `demo.tscn` запускается
через F6: автооткрытие, Space/клик, A. Крышка вращается на 98° у задней петли;
корпус неподвижен. Коллизий/звука/инвентаря нет. Реальный OpenGL-рендер закрытого
и открытого состояний показан в `comparison.png`.

Первое native-назначение wood завершилось, второе чтение было отклонено busy
защитой. Ошибка UI-обвязки воспроизведена; восстановлены существующая модель и
сохранённые ассеты, выполнено только назначение iron с ожиданием idle. Ещё одна
неисполненная команда обвязки задержалась на старте её курсора; журналы сохранены.
Первый новый runtime-test имел ошибку вывода типа в самой fixture; после правки
явного Array **5 новых проверок PASS**, включая настоящий импорт/Game OpenGL,
точные lossless RGBA без mipmaps, шарнир, open/close и ввод. Детали и измерения —
[отчёт об удобстве](chest-mcp-usability.md), будущие изменения — в `future.md`.
Применённый runtime и чужие Modeling-правки не менялись. Итоговый scoped quick
для `graphics.editor` и `modeling.editor` — **PASS: 19 selected / 243 module unit /
11 corpus**, без ошибок и skips; layers/limits/contract/security guards PASS
(4 limits warnings), `native_complete=false`. Отчёт:
`C:/Users/Lich/AppData/Local/Temp/opencode/chest-final-quick-20261204.json`.
Дерево во время проверки не менялось. Следующий продуктовый шаг — художественный
отзыв пользователя и выбор первого улучшения из отчёта; browser/full/Linux/release
остаются отдельными проверками.

## Графика: два новых рисунка 32×32 через MCP — 4 декабря 2026

По повторному запросу созданы **два новых**, а не переименованных прежних рисунка:
пиксельная интерпретация позы референса с мороженым и отдельный профиль вправо
для игры с видом сбоку. Оба 32×32, RGBA с прозрачным фоном, шесть редактируемых
слоёв, 18 непрозрачных цветов; профиль — один idle-кадр, не анимация.
Файлы и сравнение сохранены локально в `examples/graphics/sonic32/`.

Повтор пройден установленным EXE через настоящий MCP child process и реальный
native EditorPlugin Godot 4.6.3: два отдельных согласия, 36 Graphics-AI вызовов,
12 previews, возврат `draft_back` для исправления отверстия в профильном силуэте,
по одному Undo/Redo и две завершённые native-публикации. Успешный журнал без
ошибок скриптов; PNG совпадают с финальным preview и композицией документов.
Прозрачность reference — 574/1024 пикселя, side — 624/1024. Сцены доставленных
примеров отдельно импортированы в Godot/OpenGL: Nearest, 32×32, все alpha и
видимые RGBA сохранены. Заполнение невидимого RGB при `fix_alpha_border` не
приравнивается к изменению изображения; исходные PNG проверяются побайтово.

Первый export в защищённый addon-каталог отказал fail closed; защиту не меняли.
Успешный приёмочный повтор экспортировал в `res://art/sonic32/`, затем проверенные
2D-ресурсы собраны в основном репозитории с перебазированием только путей `.tscn`.
Происхождение, SHA256 и ограничения — в `acceptance.json`; сырой журнал и
приёмочная оснастка — `sonic32-dual-20261204/accepted-run` во внешнем test-root.
Художественное одобрение остаётся за пользователем; browser/full/Linux/release
этим запуском не закрыты. Runtime и чужие Modeling-правки не менялись.

Отдельные новые проверки: **4 PASS**. В первом scoped quick все **13 selected /
51 module unit / 4 corpus** прошли без skips, guards PASS (4 limits warnings),
но общий verdict **FAIL**: документация менялась во время прогона, сработал
`source-stability`. Это не успешный профиль; нужен повтор на неизменном дереве.
Отчёт первой попытки — `sonic32-dual-quick-20261204.json` во внешнем test-root.
Повтор после фиксации дерева — **quick PASS**, те же **13 selected / 51 unit /
4 corpus**, guards PASS, без ошибок/пропусков, `native_complete=false`.
Отчёт: `sonic32-dual-final-quick-20261204.json`. Оценка пользователя получена:
результат сомнительный, художественная приёмка не пройдена; дальнейшие решения
описаны выше. Живой browser-loop остаётся отдельной проверкой.

## Графика: startup-регрессия и качество персонажей — 4 декабря 2026

На реальном Godot 4.6.3 изолированный EditorPlugin воспроизводит обе ошибки
`graphics/workspace.gd:38` / `workbench.gd:18` после неудачной компиляции derived
Graphics-клиента против старого base. Свежий запуск PASS, stale-case до правки
RED с точной парой ошибок; после исправления normal/stale/permanent-invalid
PASS. Не объявляем гипотезу историей редактора пользователя: его первичный
compile-log не получен. Исправление восстанавливает невалидный кеш клиента,
а настоящую compile-ошибку показывает во вкладке без Nil-каскада и потери Modeling.

Общий Graphics-скилл уточняет силуэт/позу/кластеры/свет и обязательную
прозрачность персонажей. Alpha проверяется в завершённом workflow и PNG.
Соник 32×32 через MCP технически завершён (521 opaque / 503 transparent),
но художественная приёмка **не пройдена**: пользователь отметил нелепую форму.
Текстовая оценка журнала — примерно 13–27 тыс. токенов, не измеренная billed usage;
контекст, reasoning и изображения туда не входят. Подробности и evidence —
[план Graphics](graphics-ai-plan.md).

Итоговый scoped quick: **24 selected / 243 module unit / 11 corpus**, guards PASS,
без skips; в том числе реальный Godot/GPU и установленный Windows EXE. Отдельно
чистая staged-сборка (build exit 0) прошла оба packaged-теста после установки
в `python/dist`; затем восстановлен проверенный локальный вариант с прежними
незакоммиченными Modeling-правками. В коммит входит чистый EXE, а не эти чужие
правки; SHA256 обоих вариантов записаны в плане Graphics. Это не full/Linux/release,
`native_complete=false`. Осталось закончить live-browser provider-loop и получить
художественную оценку нового результата. Прежние отдельные Modeling-изменения,
UID-файлы и `.opencode/` не включаются в этот коммит.

## Графика: live-браузерная приёмка AI workflow — 4 декабря 2026

План и реализация: [graphics-ai-plan.md](graphics-ai-plan.md), ADR-0119.
Единый owner/skill работает через общий dispatcher для browser/API/MCP.
Pure/core/HTTP и настоящий MCP stdio прошли scoped проверки; native MCP
approval в Godot сохраняет ручной пиксель и применяет готовый рисунок одним Undo.
Итоговый installed-Windows quick: **94 selected passed**, 128 module unit и
14 corpus, guards PASS, без ошибок/пропусков. Отчёт
`graphics-ai-installed-wal-quick-20261204.json` во внешнем test-root;
`native_complete=false`, это не full/Linux/release-приёмка. Чистая публикационная
сборка отдельно прошла четыре native workflow; SHA256 и отличие локальной
пользовательской сборки записаны в плане.
Это не утверждение о прохождении настоящего сайта модели.

Блокер: owned browser readiness для Qwen завершился `TimeoutException` до
передачи drawing payload. Платные API не использовались. Следующий шаг:
в доступном авторизованном agent-owned браузере выбрать площадку, задать
`GODOT_AGENT_GRAPHICS_BROWSER_SITE` и `GODOT_AGENT_CHROME_PATH`, выполнить
`tests/py/live/test_graphics_browser.py` на временном проекте. Сохранить результат
реального provider-loop; missing config/skip не считается успехом. Профиль/порт
чужого браузера не заимствовать. MCP-пример Соника по полученному референсу
технически выполнен; художественный результат пользователем не принят.

## Private WAL: занятое staging-имя Windows — 4 декабря 2026

Первый расширенный Graphics-AI quick: 88 passed / 1 failed / 1 skipped.
Отказ первого `draft_create` в старом Modeling MCP не сохранил содержание ответа;
добавлена диагностика без ослабления retry-проверки. Отдельные 7 MCP-тестов и
10 повторов случая прошли — это не доказательство причины исходного эпизода.
Второй scoped quick: 61 passed / 1 failed; на этот раз сохранён точный
`PermissionError [Errno 13]` при открытии `graphics/.../mcp/<id>.intent.tmp`.
Системный держатель файла не установлен. Общее хранилище повторно использовало
одно staging-имя; Windows delete-pending блокировку этого имени воспроизводит
`test_workspace_atomic.py` для обоих namespaces: 4 RED до исправления, 4 GREEN
после. Теперь staging создаётся эксклюзивно с уникальным именем в том же каталоге,
сохраняя fsync/WAL и не затрагивая прежние `.tmp`; постоянный отказ остаётся ошибкой.
Затронутые atomic/AI/MCP/recovery проверки: 24 passed. После пересборки installed
quick PASS: 94 selected без ошибок/пропусков, 128 module unit / 14 corpus,
guards PASS. Дополнительно 10 повторов atomic и обоих MCP-наборов: 130 passed,
0 skips. Старые артефакты не считаются актуальными; конкретный системный держатель
прежнего `.tmp` и причина первого эпизода без ответа остаются неустановленными.

Отдельная request-boundary проверка: 34 passed / 1 skipped; Windows не разрешает
создать symlink (`WinError 1314`). Права системы не менялись, тест не ослаблен.
Этот symlink-сценарий требует native Linux/привилегированного тестового окружения;
его пропуск не считается успешной cross-platform/release-приёмкой.

## Моделирование: этап 4, ИИ/MCP без повторных запросов — 4 декабря 2026

В `development` добавлены progressive modeling skill, ограниченный panel-loop,
durable изолированные drafts и настоящий внешний MCP через общий dispatcher.
Завершённый явный `draft_offer` применяется общим workspace-owner одним Undo;
исчерпание раундов не превращает незаконченную попытку в изменение модели.
Повтор после сбоя между working/draft commit возвращает прежнюю квитанцию,
не добавляет Undo и не затирает последующую ручную правку/clean checkpoint.
Устаревший/чужой/закрытый scope, отмена и изменённое тело retry дают отказ.

Повторное замечание пользователя воспроизведено: после удаления acceptance-диалога
оставался context-диалог каждого цикла. Добавлен явный native-переключатель
**«Без запросов в этом чате»**: разрешение только в памяти текущих чата, модели,
порта и закреплённого получателя. По нему UI выдаёт обычные точные context tickets
без повторных диалогов; MCP после срока получает новый ограниченный цикл.
Чтение/retry не продлевает прежние 120 секунд/8 команд. Смена привязки/получателя,
выключение или закрытие прекращают режим и отменяют AI/отзывают MCP; поздний
prepare не включает его заново. Изображения, произвольные команды и файловая
публикация не разрешаются. Save/export и rollback сохраняют отдельную воронку.
OpenCode permissions глобально не расширялись; это исправление native UX.

Регрессии completion сначала выявили повторный dirty-write из-за list/tuple
нормализации checkpoint; сравнение теперь через стабильный store digest.
После исправлений quick по пяти владельцам — **39 selected passed**, все
module/unit/corpus/guards PASS, без skips, `native_complete=false`:
`modeling-stage4-autoapply-20261204/quick-corrected.json` во внешнем test-root.
Новый native-тест дополнительно проверяет смену chat/port/session/recipient,
поколение выбора и отсутствие наследования автосогласия.

Расширенный прогон дал **67 selected passed**, но весь профиль остался FAIL:
AI corpus завершился `WinError 145` при удалении своего временного каталога.
Runner переведён на существующий строгий `CorpusDirectory`: только ограниченный
retry временных Windows delete-pending ошибок, без ignore-errors и без изменения
эталонов. Новая регрессия RED→GREEN вводит 145 на каждой первой очистке и требует
реального удаления всех трёх каталогов; полный cleanup-набор — **7 passed**.
Предыдущий расширенный прогон также имел единичный PermissionError у private
`.intent.tmp` и source-stability FAIL из-за параллельного изменения документации;
8 отдельных повторов всех 7 MCP-тестов прошли. Это не доказывает устранения
исходного transient IO-отказа; его не переименовываем в PASS.

**Итоговый расширенный quick: PASS, 74 selected passed**, без skips/errors,
все module/unit/corpus/guards PASS, source-stability без нарушения,
`native_complete=false`. Отчёт:
`modeling-stage4-autoapply-20261204/quick-unattended-verified.json` во внешнем
test-root. Включены Responses/unicode/cleanup-регрессии и проверки установленного
EXE: packaged-core, native main-screen/workspace/roundtrip, export и crash/recovery.

Windows-кандидат собран в `modeling-stage4-autoapply-build-20261204`; packaged-core
на кандидате PASS. Установлен с backup/fsynced intent/receipt в
`modeling-stage4-autoapply-20261204/installation`. SHA256 candidate и установленного
`python/dist/godot_agent_server.exe`:
`ef80d16457501274c7b5c74caa1b1f3f0715b1f8d0b9f0010f5f5fab5adf403c`.
Последующие UI-изменения не входят в add-data этого EXE; серверные исходники
после сборки не менялись. Нативные проверки используют текущие editor-файлы.

**Настоящий внешний MCP + установленный EXE + Godot 4.6.3: PASS (1 тест)**,
внешний `modeling-mcp-unattended-r2-20261204`. Проверены 8 независимых деталей,
XYZ 1.2/0.8/0.8 м ±1 мм, minY=0, автоматическое применение без context/acceptance
диалогов, один Undo, selected-only обручи и точная сохранность ручного transform
крышки, отдельно подтверждённые source+scene, Godot load/instantiate, затем
реальное истечение срока и новый автоматический ticket без clock/authority double.
`native-evidence.json`: `DONE`, `no_context_dialogs`, `automatic_renewal`,
`automatic_apply`, `one_step_undo`, `manual_lid_preserved`, `scene_loaded` true;
`images_sent` false. PNG рабочей вкладки просмотрен, переключатель доступен.
Ранний unattended-r1 остался FAIL: optional MCP был unavailable до целевого
reconnect, rendezvous не уложился в срок. Точная причина начального startup-отказа
не установлена; успешный r2 не переименовывает его в PASS и не закрывает cold-start долг.

**Встроенный настоящий panel/provider-loop и вся M01–M17 не приняты.** Xingchi
ранее вернул HTTP 403 стороннему клиенту; подмена клиента/заголовков не добавлялась.
MCP evidence не выдаётся за встроенную API-приёмку. Следующий шаг: прогнать
обновлённый `provider_roundtrip.gd` с разрешённым пользователем настоящим
провайдером и пройти оставшиеся M01–M17/отказы по `modeling-editor-task.md`.
Linux/full/оба нативных gate/release и независимый аудит этой серией не заявляются;
`main`, релизная линия, чужие сервисы и артефакты не затрагивались.

## Моделирование: этап 3, проверка публикации — 3 декабря 2026

На базе `8d764f9` добавлены детерминированный export DTO из общего geometry-owner,
изолированный Godot serializer и source+scene publication. Исходник открывается
с новой session identity; совпавшие project/chat/model сохраняют файловые
квитанции, но не старое право confirm. UI предлагает полный before/after с
проверкой SHA256, отдельные confirm/refuse и rollback, Save/Discard/Cancel.
Это **не завершение всей функции**: навык, durable AI drafts, настоящий
panel/provider-loop, основной plugin lifecycle и M01–M17 пока не приняты.

Чистый exporter сохраняет локальные affine/shear, группы, отдельные детали и
hinge pivot; box/cylinder mesh берёт у прежнего владельца. `modeling_scene`
строит только allowlisted native классы в пустом собственном scratch-проекте,
не принимает game paths/scripts/resources. Scene bytes ограничены прежними
4 MiB, serializer — 30 секундами и одним процессом на port. Independent Godot
load/instantiate проверяет численные world/hinge примеры, материалы, нормали,
нечётный cylinder, детерминизм и инертные имена.

`publication.files` — internal-only owner prepare/preview/decision orchestration,
не второй executor. Вынесен по ADR-0113: добавление façade в editing превышало
неизменённый hard cap 8400. `editing.write_apply` предоставляет узкий
`file_plan_funnel`; эффекты и восстановление остаются у общего WAL/apply/rollback.
Имеются mkdir compensation, raw-byte preimages, immutable creation-time TTL,
идемпотентный prepare без повторного Godot и COMMITTED replay без новой записи.
Подготовка читает preimages через прежний bounded fs, не broad-budget writer.
Стражи, pins и исходный bootstrap не ослаблены. SEC-MODEL3 и ADR актуализированы.

Python 3.11 quick: publication.files, modeling.editor, modeling.workspace,
editing.write_apply, editing.rollback плюс core/workspace/publication integration,
security, frozen-policy, cleanup/package-docs — **262 selected passed**;
unit 2/180/25/44/25, corpus 3/7/3/16/4, guards PASS, без skips/errors,
`native_complete=false`. Отчёт: `modeling-stage3-20261203/quick-publication.json`.
Ранний guard FAIL (cycle/SEC-03/editing-size) устранён разделением владельцев,
общим engine resolver и owned Popen, без расширения исключений. Backend RED→GREEN:
compensation, повтор prepare, bounded preimage, сохранение receipt при reopen.

Свежий lease-кандидат собран в `modeling-stage3-final-lease-build-20261203`.
Пакетный/native/export/cleanup набор — **8 passed** на кандидате. Отдельный
настоящий Windows Job Object crash/restart сценарий — **1 passed**: после убийства
собственного процесса между двумя файловыми эффектами новый процесс получил свежий
endpoint, восстановил точные исходные байты обоих файлов и записал `ROLLED_BACK` в
WAL. Предыдущий прогон до OS lease честно завершался `lock_busy` и оставлял
частично изменённый source; это RED→GREEN, а не переименованный PASS.

Именно этот кандидат установлен в development EXE с backup/intent/receipt в
`modeling-stage3-20261203/installation-final-lease`. SHA256 candidate и
установленного файла: `1765a1a26ee04e7e65b7dd157d0c7e5e824fe49865fe760bbe933f56a19c1353`.
Отдельный прогон на установленном EXE — **9 passed** (8 сценариев плюс crash/restart)
в `modeling-stage3-final-lease-installed-20261203`; PNG просмотрен: предупреждения,
полные hash, обе панели и кнопки доступны в пределах 1120×760.
Native scenario проверяет отказ без effects, обе записи, clean scene instantiate,
source reopen с новой session identity, stale confirm и отдельно подтверждённый
rollback replacement, затем исходного create с удалением только своих каталогов.
Это scripted native Window, не доказательство main-tab lifecycle или provider-loop.
OS-kill/restart во время пары production writes теперь принят для этого временного
проекта и установленного EXE; это не закрывает cold-start долг, независимый аудит
или остальные M01–M17.

Следующий этап: progressive skill и ограниченный draft-only маршрут в существующем
panel tool-loop, без расширения файловых прав. Начать с независимого теста discovery/
progressive load и неизвестного/отключённого навыка; `assistant/write/operations/turn.py`
сохраняет закрытый allowlist, одного ToolSpec недостаточно для model execution.
Crash/live и весь M01–M17 остаются отдельной обязательной приёмкой, а не
предполагаемым PASS этой серии.

## Моделирование: этап 2, промежуточная ручная вертикаль — 3 декабря 2026

После этапа 1 добавлены журналируемый `modeling.workspace` и экран через активный
`plugin.cfg → editor/native/agent_entry.gd`: viewport с настоящими mesh, дерево,
инспектор, локальный gizmo-preview с одной операцией при отпускании, история,
камеры, материалы и общие geometry-команды. Экран использует публичный main-screen
API; приватная перестановка вкладок не применяется. **Фактические регистрация,
порядок вкладок и полный lifecycle настоящего включённого плагина пока не приняты.**
Проверенный native-сценарий создаёт собственное окно с production workspace,
а не выдаётся за такую проверку плагина. Промежуточное руководство —
[modeling-editor.md](modeling-editor.md).

Рабочие сессии восстанавливаются из ограниченных внешних checkpoints с CAS,
fsync intent до публикации и OS-released advisory lock. Reopen меняет session ID;
ошибки/порча не подменяются пустой моделью. Доступ к изменениям рабочего документа
требует process-local manual scope: аутентифицированный native-route вызывает
фиксированный зарегистрированный tool через общий dispatcher. Произвольный tool
вызов не получает эти полномочия. Видимый loopback-порт и case-preserving hash
физического проекта предотвращают ошибочное подключение к другому получателю;
hash не является согласием. Namespace recovery использует того же владельца
идентичности. Отказ необязательного platform binding изолирован от core/read.
Upstream `b0911ce` сохранён отдельно; bootstrap соответствует его pinned bytes,
frozen pins/стражи не менялись ради моделирования.

Новые регрессии сначала дали RED: locked-child bypass (этап 1), case-fold identity,
неизолированный optional import, пустой viewport из-за clip range и разрешение
редактирования после чтения ещё не показанной ревизии. Исправления находятся у
владельцев. Native refresh принимает mutation revision только после согласованной
загрузки всех страниц и mesh; ошибочное чтение сохраняет предыдущий снимок.

Профиль Python 3.11.16 `tools/verify.py quick --module modeling.editor --module
modeling.workspace` с обеими module/tests, core activation, workspace/HTTP/binding
integration, обеими modeling security, frozen-policy и frozen-policy-revision
проверками, cleanup и package-docs — **240 selected passed**, 177 editor-unit, 25 workspace-unit,
7 editor + 3 workspace corpus; guards PASS, без skips/errors,
`native_complete=false`. Отчёт: внешний
`modeling-stage1-20261203/workspace-publish-quick.json`.

Свежий Windows candidate: внешний `modeling-stage2-isolated-build-20261203`.
`test_modeling_core_packaged.py`, `test_modeling_native_workspace.py`,
`test_modeling_native_roundtrip.py` и `test_modeling_runtime_cleanup.py` —
**6 passed на кандидате и 6 passed на установленном EXE**, настоящий Godot 4.6.3,
отдельные project/state/ports.
Проверены критичные packaged source bytes, недоступность обходного tool-вызова,
числовой ввод, gizmo, undo/redo, второй клиент, восстановление и видимые пиксели
модели; просмотрен `native-roundtrip.png`. Изображения остаются локальными.
Кандидат установлен в development EXE с внешними backup/intent/receipt;
SHA256 кандидата и установленного файла:
`a7f185afc61327ef04c357829be389636476478c22d31a92c089ed2248348620`.
Установленный файл проверен отдельным прогоном `modeling-stage2-installed-20261203`.
Install records: `modeling-stage1-20261203/installation-stage2-isolated`.

Ранние isolated startup попытки не уложились в прежний deadline и остаются FAIL;
последующий GREEN их не переименовывает и не закрывает общий cold-start долг.
При позднем запуске собственные workers завершены через их authenticated
shutdown; тестовая очистка усилена проверкой owned Popen/PID tree. Чужие процессы,
пользовательский порт 5000 и release-worktree не останавливались/не изменялись.

**Этап 2 целиком и M01–M17 не закрыты.** Open/save/export и Save в dirty-close
пока недоступны; нет publication funnel UI, загружаемого навыка, durable AI drafts,
panel/provider-loop и полной lifecycle-проверки. В пользовательской конфигурации
есть provider credentials/default model (проверено только наличие, без вывода
значений); доступность настоящего провайдера запросом не проверялась, контекст ему
не передавался. Независимый аудит не объявлен пройденным. Следующее воспроизводимое
действие: добавить независимый Godot load/instantiate тест детерминированного
экспорта сундука и реализовать source+scene prepare в существующую файловую
воронку, не прямую запись; затем открыть Save/Discard/Cancel и продолжить этапы 3–7.

## Моделирование: этап 1 — 3 декабря 2026

На базе `767d799` реализован `modeling.editor`: чистая геометрия, строгий v1
документ, стабильные ID, box/cylinder, аффинные группы/pivot, материалы,
duplicate/mirror/align/repeat, атомарные пакеты и отдельные Session/Draft с
монотонными ревизиями, idempotency и undo/redo. Codec и orchestration вынесены из
domain без исключений для стражей. Local Z mirror-компенсация сохраняет нечётные
цилиндры; ADR уточнён. Сервис активируется обычным module loader через объявленный
`modeling_core` port; публичных tools и файловых полномочий пока нет.
Это **не durable workspace**, не UI и не готовая функция.

Независимые численные/негативные тесты, реальная activation и 7 reference corpus
cases проходят. Обнаруженный lock-bypass (`set` transform родителя с locked
потомком) сначала дал 2 RED, затем исправлен у общего владельца; SEC-MODEL1 и
13 security-cases фиксируют границу. Python 3.11 профиль:
`tools/verify.py quick --module modeling.editor --test
python/modules/modeling/editor/tests --test
tests/py/integration/test_modeling_core_activation.py --test
tests/py/security/test_modeling_core_security.py --test
tests/py/tools/test_lint_arch_guard.py` — **172 selected passed**, 170 module-unit,
7 corpus, без ошибок/пропусков; layers/limits/contract/security PASS,
`native_complete=false`. Отчёт — внешний `modeling-stage1-20261203/quick.json`.

Windows candidate собран в отдельном `modeling-stage1-final-build-20261203`,
проверен и установлен в development `python/dist/godot_agent_server.exe` с
внешними backup/intent/receipt **до** замены. SHA256 кандидата и установленного:
`23fa736eebdc615735c54b085ec291ab908eff568d13e1e546c9fdf49af557bf`.
`tests/py/live/test_modeling_core_packaged.py` — **1 passed на кандидате и
1 passed на установленном EXE**: точные packaged source bytes, отдельные
project/state/ephemeral port, init/tools/read, неизменность marker bytes, штатное
завершение собственного процесса. Godot 4.6.3, изображения/проект провайдеру не
передавались. Чужие UID/процессы/release-worktree не изменялись.

Ни один M01–M17 этим не закрыт: отсутствуют ручное рабочее пространство,
durable recovery, публикация и настоящий provider-loop. Независимый аудит не
заявляется пройденным. Следующее воспроизводимое действие: добавить тесты
журналируемых workspace transitions и подключить manual main-screen к тому же
сервису через существующий HTTP dispatcher; затем проверить lifecycle/viewport
на временном Godot-проекте. Полную функцию продолжать по этапам 2–7 задания.

## Моделирование: этап 0 — 3 декабря 2026

Задание `modeling-editor-task.md` прочитано полностью. Исходный `development`
`f8f3e8d575dc7193ebac8d6219c7996c12e00e9e` совпадает с GitHub; два чужих
untracked UID (`agent_release_notes`, `agent_update_offer`) не изменяются и не
включаются в коммиты. Отдельный `release/0.10.1` worktree и чужие запущенные
Godot/серверы не переключались/не останавливались. Новых веток/тегов нет.

[ADR-0113](adr/0113-modeling-editor.md) фиксирует общего владельца, `.gamodel.json`
v1, полный аффинный basis/pivot, изоляцию/ревизии, загрузку навыка, единственную
файловую воронку и бюджеты до реализации. Активная интеграция — именно
`plugin.cfg → editor/native/agent_entry.gd`; модульный мост сам по себе недостаточен.
Проверен настоящий Godot `4.6.3.stable.official.7d41c59c4`: отдельный headless
ClassDB probe подтвердил main-screen hooks/get_editor_main_screen и отсутствие
публичного позиционного аргумента. Используется штатное добавление после
встроенных вкладок, без приватной перестановки. UI/фактический порядок ещё не
проверены. Probe находится во внешнем `modeling-stage0-20261203`, не в игре.

Для профильных тестов доступен Python 3.11.16 с pytest/PyInstaller в существующем
read-only окружении; системный Python — 3.14.6, поэтому он не используется как
приёмочный. Установленный Windows EXE пока не менялся. Настоящий provider-loop,
его доступность и все M01–M17 **не проверены**; fake не будет выдан за PASS.
Документационный `quick --test tests/py/final_t1/test_final_package_docs.py`:
**7 passed**, без ошибок/пропусков; layers/limits/contract/security PASS, одно
прежнее limits warning, `native_complete=false`. Отчёт — внешний
`modeling-stage0-20261203/quick.json`; это не проверка еще не написанного редактора.
Ближайший воспроизводимый шаг: реализовать чистое ядро `modeling.editor`, затем
`python tools/verify.py quick --module modeling.editor --test
python/modules/modeling/editor/tests` под Python 3.11, включая независимые числа,
невалидные документы, атомарность/ревизии/idempotency. Этап 0 — только обследование
и архитектурное решение, не поставленная функция и не подтверждение аудита.

## Разделение разработки и релизной подготовки — 3 декабря 2026

Владелец согласовал [ADR-0112](adr/0112-parallel-release-branches.md): новые механики остаются в `development`, кандидат стабилизируется в `release/0.10.1` от `203929a` плюс правила/CI этой серии. Release-fix переносится вперёд в разработку; весь новый development обратно в кандидат не вливается. Параллельные редакторы/сборки требуют разных worktree, проектов, профилей и портов. Создание линии не разрешает перенос в `main`, тег или выпуск.

Последнее native scoped подтверждение isolation-fix `203929a`: Linux push `47101624839`, job `144236574744`, **3098 passed**, восемь прежних host deselections, две warnings, без failures/errors/skips; настоящий pinned Godot 4.6.3 запущен, `native_complete=false`. Предыдущий полный `47091128653` остаётся FAIL на `646b3e0`: **28 Linux assertion-отказов** (24 history, 2 A2 case-identity, 2 project casing). Шесть общих fixture setup errors исправлены последующей scoped-серией, не повторным full. Конечный failure index: `native-evidence-47091128653-_vupyv_y/failure-index.json` во внешнем корне результатов; сбор evidence завершён, повторять collector/dispatch не нужно.

Разбор конечной очереди выполнен в отдельной release-копии: две storage-строки подтверждены Linux push, остальные 22 history и четыре case-identity/casing воспроизведены и исправлены на границе тестового ввода/metadata (ниже). Frozen inputs, наблюдения и pins сохранены; общий bounded quick — **2349 passed**. Исправления отправлены в `release/0.10.1` (`b17f5a9`) и отдельно вперёд в `development` (`605ba7b`), без переноса новых development-документов в кандидат. Разделение CI full-build и release-проверки закоммиченных бинарников проверено локально. Следующее действие — оба полных native gate на новом точном SHA; прежний провал не переобъявляется успехом. Linux binary sync, exact-artifact release и formal provider/manual acceptance остаются `pending`. Runtime и установленный Windows EXE этими тестовыми/CI-сериями не меняются.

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
Установленный локальный Windows EXE: 46365172 bytes,
SHA256 `4884999ee0723516212500d8a3d5c94a421f332c2d4e5b67cfe4ac1417c17f3b`.
Linux файл пока взят из предыдущего full, не подтверждает новый runtime-fix.

Bounded quick с настоящим Godot 4.6.3: `assistant.write`, `editing.write_apply`,
`editing.rollback` — **49/44/25 unit**, **4/16/4 corpus**,
плюс **109 selected**, без ошибок/пропусков; четыре общих стража PASS, одно прежнее
limits warning, `native_complete=false`. Отчёт
`release-frozen-policy-with-godot-quick-20261203.json` во внешнем корне результатов.
Первый quick без переменной пути Godot сохранён как FAIL, не засчитан.
После проверки обновлена только поясняющая документация. Следующее действие —
новые exact-SHA native gates и синхронизация поставляемых binaries; прежний
успешный full не приписывается новому runtime-fix.
Exact-artifact release и formal real-provider/manual acceptance остаются `pending`.
В исходном `development` активны чужие modeling-правки: не переключать/не менять
их рабочую копию и не выполнять в ней очередной cherry-pick.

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


## История предыдущего кандидата

## Предыдущая проверка кандидата (development 991bbedc) — 5 декабря 2026

Кандидат `forward/release-fixes-into-development-20261204` обновлён до
`development` `991bbedcec74e80e161d8a1af28eee60ea06aff4` через merge её истории,
а не только копирование отдельных патчей. Сохранены прежние release-исправления,
новые правила Modeling Skill 1.0.1 и 33 добавленных script UID. `release/0.10.1`
остаётся на `1191f893`; общую `development` и рабочие копии других сеансов не меняли.
Локальный `/examples/` остаётся исключённым из Git: тесты используют внешние
снимки сундука/спрайтов из замороженной истории, а не изменяемые ассеты пользователя.

На обновлённом коде scoped quick — **PASS: 143 selected passed, 1 platform case
deselected**, без ошибок/skip; guards и module/unit/corpus для `assistant.chat`,
`assistant.write`, `context.gather`, `graphics.editor`, `modeling.skill`,
`modeling.editor` — PASS. Отчёт:
`reports/verification/quick-forward-development-991-final-win32.json`.
Отдельные проверки source/hash/reversible proofs, native semantics, scene facts,
HTTP/receipts, безопасности запуска и verification tooling — **589 passed**.
Дополнительно прошли **3** live-проверки установленного EXE и **12** проверок
примеров/Graphics startup. Эти наборы частично пересекаются; числа не суммируются.

Во время дополнительного прогона воспроизведены шесть старых падений provider-matrix
на опубликованном `f031864f`: тест ожидал `report_warning`, хотя принятый release-fix
возвращает `ACTION_REJECTED_NOTICE` при действии вместо итогового отчёта. Исправлено
только это ожидание; запрет новых действий/чтения, привязка получателя, одноразовый
ticket, ограничение передаваемых фактов и точный rollback продолжают проверяться.
Runtime ради зелёного теста не менялся, исторические source/hash-пины не ослаблены.

Windows EXE пересобран из объединённых исходников, установлен и проверен только
в этой изолированной worktree. SHA256:
`7bc3d54152a886b4084b9f5b06206a91241f6fd9431ad9d3c8d144e5940f2852`
(30 766 676 байт). Это **не full/Linux/release-приёмка**; `native_complete=false`,
настоящий browser/provider-loop остаётся отдельной проверкой.

Следующий шаг — в согласованный момент снова сверить вершины веток и выполнить
перенос кандидата в `development`. При новых коммитах сначала обновить этот
кандидат и повторить затронутые проверки; текущая подготовка не выполняет merge
в общую разработку автоматически.

## Исходная интеграция release fixes → development — 4 декабря 2026

В изолированной worktree `forward/release-fixes-into-development-20261204`
перенесены пять source-fix коммитов `release/0.10.1` через `-x`, сохранены
development-функции Graphics и включены два новых development-коммита до
`ee524f8493eea290221f092ce91e168bf423df77`. Зафиксированная интеграция пока не
перенесена в общую ветку `development`: её рабочая копия используется параллельно,
поэтому этот кандидат не менял её файлы.

На точном кандидате scoped quick **PASS**: guards, модули
`assistant.chat` / `assistant.write` / `context.gather` / `graphics.editor`,
**647 selected passed, 1 platform case deselected**, без ошибок/skip;
`native_complete=false`. Отдельно на установленном Windows-кандидате прошли
**2 live server-launch** проверки, и **7** проверок Graphics startup/примеров.
Windows EXE собран внешне и установлен только в этой worktree; SHA256:
`165c9c2ee0952ac7effe8c5c8b472280affed589924110dff0fcc717dd202e56`.
Release-пруфы адаптированы к актуальной development-вершине, снимки
воспроизводятся из замороженного Git; рабочую копию параллельного сеанса не меняли.

Следующий шаг — согласовать с владельцем/параллельным сеансом перенос проверенного
кандидата в актуальную `development` (или cherry-pick её release-fix коммитов туда).
Это не full/Linux/release-приёмка; настоящий browser/provider-loop также остаётся
отдельным сценарием.

# 3D Q002 — качество модели, редактируемая геометрия и согласованные UV

**6 декабря 2026 — development; открытая работа, художественная приёмка не пройдена.**

Пользователь отклонил текущий вид сундука: геометрия выглядит низкокачественно,
а на крышке видны несогласованные стыки текстуры между деталями. Признанный
прогресс только один — 32 px/м убирают разный масштаб/растяжение между большими
и малыми поверхностями. Исходные PNG 32×32 остаются пиксельными, а единый
texel density не выравнивает рисунок через геометрические швы.

Сохранена отдельная сравнительная Godot-сцена в игнорируемом
`examples/modeling/chest_texture_review`; пример `examples/modeling/chest`
и его активы не изменены. Реальные кадры 0°/65°/98° показывают один источник
77 мешей/1256 треугольников слева с legacy UV и справа с meter_tile. Метрики
сравнения подтверждают одинаковые вершины, нормали, индексы и число
треугольников; UV различаются у 62 мешей. Это диагностика масштаба текстуры,
не новый MCP-результат и не исправление рисунка на стыках.

Для открытия внутри игрового проекта созданы `src/scenes/chest_texture_review/`:
скрипт `review.gd` и пока пустая Node3D-сцена `review.tscn`. Публичный native
structural planner отказал создавать сцену с `.gd`-зависимостью, поэтому скрипт
в сцену пока не подключён и F6 из неё ещё не является рабочим показом. Скрипт
отдельно запущен read-only capture harness в контексте текущего проекта; кадр
проверен, но это не подменяет открытие сохранённой сцены. Main scene/settings
и исходные chest-активы не менялись. Следующий безопасный шаг — решить штатное
подключение скрипта через EditorPlugin/native consent, не обходя planner и не
меняя настройки игры.

Пользователь попросил далее улучшать моделирующие инструменты, назначать
отдельному субагенту только художественную задачу и учитывать его замечания;
итог должен оставаться редактируемым, а не набором примитивов движка.
Требование добавлено в `docs/modeling-editor-task.md` §19; предыдущий scope
MVP не отменён задним числом и не принят как достаточный.

Baseline публичного `ModelingCore.apply` отклоняет попытку добавить
индексированную polygon-face геометрию: `Only box, cylinder and group can be
created.` Документ не изменился. Task-only независимый моделлер отдельно
проверил текущую MCP-привязку и безопасно остановился: подключённый сервер
указывал на старый временный проект, editor/native consent отсутствовал;
вызовы вернули `unavailable`. Поэтому художественного прогона и субъективной
оценки модели пока нет. Его capability feedback требует связной editable mesh,
топологических операций, UV seams/islands, checker и согласованного обзора.

Read-only архитектурный review завершён без изменений кода. Рекомендация:
оставить source/операции/scope/Undo у `modeling.editor`, хранить indexed vertices,
ordered faces, stable component/corner IDs и authored per-corner UV islands,
триангулировать детерминированно с face/corner provenance. Старые box/cylinder
путь и schema 1–4 остаются byte/geometry/UV-compatible; schema 2 compiled-group
`type:"mesh"` не переиспользуется для обычного editable элемента. Нужны paged
scope-filtered topology reads и native face picking по тому же provenance.
Исходные полигоны допустимы с открытыми boundary, но >2 face на ребро,
несогласованный winding, неплоские/самопересекающиеся/нулевые грани отвергаются;
валидность такого исходника не становится safety qualification.

Архитектура зафиксирована до реализации в принятом ADR-0126, включая поэтапные
регрессии, export contract и fail-closed ограничения. Ревьюер замерил базу
`modeling.editor` 2950/3000 строк и `python/modules/editing` 8380/8400: лимиты
не повышать; сначала измерять dirty working tree, сокращать/перемещать только
внутри согласованного владельца либо остановиться и отдельно предложить
cohesive ownership adjustment. Не создавать модуль на каждую операцию.

**Следующее действие:** спланировать RED-first implementation с актуальным
счётчиком размеров и без пересечения незавершённых владельцев UV/safety/Graphics;
первый срез должен определить source contract + детерминированную геометрию до
GDScript UI. После регрессий, стабильного quick и matching installed candidate
повторить task-only попытку на правильно привязанном проекте с выданным native
consent и сохранить feedback моделлера. Не менять исходный сундук, чужой 2D G007
scope, установленный EXE или внешние процессы. История M01–M17, provider-loop,
matching EXE и полноценная native/renderer-приёмка остаются отдельными открытыми
критериями.

## Q002 checkpoint — native topology integration

**6 декабря 2026 — implementation remains in progress; no artwork or native
candidate acceptance.**

The schema-5 source, bounded topology reads/edits, multi-material viewport
surfaces, physics-to-face provenance, component selection, paged topology
inspector, AI/workspace query constraints, asymmetric-mesh mirror refusal, and
editable-mesh safety refusal now have focused coverage in the dirty development
worktree. The topology inspector regression caught a callback-capture defect:
row buttons could submit the last loop item’s stable ID. Vertex and UV actions
now bind their element/component IDs explicitly, and the native probe exercises
every row.

Godot 4.6.3 native viewport, workspace, layout, editable-mesh and focused UI
probes passed. The first scoped quick run had one failure in the unrelated old
completed-draft pruning test; that test passed alone, and the unchanged scoped
quick rerun passed all six selected test files (64 cases), six Modeling module
selfchecks, architecture/layer, limits, contract and security checks. The quick
profile reports `native_complete: false`; it is not full/native/release
acceptance. Existing five size/cohesion warnings remain. No commit, push,
installed server build or artifact change was made because the broader worktree
contains unrelated and overlapping WIP that cannot safely be included with this
small regression fix.

The isolated task-only artistic trial is still blocked: the public Modeling MCP
binding is not yet verified against the intended isolated project, and native
consent is not established. No chest scene or new artwork was produced. Keep the
prior chest assets and game settings unchanged. Next: resolve that isolated
binding/consent through the supported public tools; then continue topology/tool
usability checks and only afterward invite a separate task-only modeler. Build
and test the matching installed candidate in a separately announced owned
window before claiming native-path acceptance. Historical M01–M17, renderer,
provider-loop, full CI, Linux, main and release gates remain open.

## Q003 — AI-first asset authoring and arcade reference

**8 декабря 2026 — bounded native renewal, MCP transfer, saved-model preview and
face-layer diagnostics; character completion remains unverified.**

**Current checkpoint (supersedes the historical runtime/blocker notes below):**
Native animation scope is fixed in `659598a4`; indexed-mesh PNG handoff is fixed
in `b3fc2926`, with real-Godot coverage for two face materials, selection/refresh,
cancel/stale consent, unchanged authored UV, undo/redo and the rendered PNG. Neither
fix opens manual workspace authority to MCP. The public connection is left alone;
new task-only trials use their own location-scoped MCP and isolated native project.

Independent arcade trials confirmed actual image visibility and preserved original
feedback, but produced no applied arcade asset. Run15 prepared 65 mesh parts,
13 new PBR materials and nine rigid clips, according to its unchanged feedback.
Diagnostics found winding and coincident-surface problems; while preparing repairs,
its 120-second grant expired. Fresh draft IDs then exhausted the two-open-draft
quota. The working revision stayed zero. The original feedback and bounded tool
diagnostics are preserved in external run15 `modeler-review-safe.json` and
`modeler-tool-diagnostics.json`; raw older traces may contain lab credentials and
are not sanitized reports. Run15's owned editor/server exited successfully.

The published workflow series `42a3f117` introduced the progressive `mcp` section
and discovery `mcp_load` for
`rules/schema/mcp/limits`: distinguish direct AI tools from panel/manual protocols,
prepare data before reading scope, then use short awaited client-script calls.
Discovery and tool metadata require loading MCP guidance alone and inspecting its
result before other calls: a later script exception can hide a successful load.
Reading a token/connection file or HTTP route is not a way to obtain authority.
The connection resource reports informative `expires_at`/`remaining_seconds` only
for its exact current approved context; reading it never extends or rebinds scope.

The continuation series is published in `fa1071792d2e6eea46d90a9f5d7d93dac3e2ea75`
([commit](https://github.com/zzzlichzzz/Godot_agent/commit/fa1071792d2e6eea46d90a9f5d7d93dac3e2ea75)).
ADR-0128 and SEC-MODEL5 define explicit native `mcp_prepare.continue_previous`:
only this same connection's own open draft with unchanged identity/context/base
may continue. Preview pins its revision and payload/content digests; approval
journals the fixed decision/deadline before CAS-rebinding the draft scope, then
activates access. A partially prepared grant discloses no scope. Checkpoint,
intent, history and base are retained; a distinct ticket keeps the existing
120-second/eight-command limits. Default prepare remains a new attempt. MCP gains
no prepare/decision/manual/publication authority. Skill `1.8.0` teaches the explicit
`scope.continuation.revision` path, not a new create or a substituted old ticket.
Regression coverage includes repeated cycles without new draft slots, one Undo,
foreign/manual/old-ticket denial, source drift, WAL faults and recovery stops after
expiry, revoke, close or later edits. Independent artistic acceptance is still open.

For the earlier continuation series, scoped quick for `modeling.skill` and
`modeling.workspace` passed: 47 selected
tests without skips, 12 skill and 34 workspace unit cases, corpus 4+3, common
guards green, five limits warnings, `native_complete=false`. The selected tests
include real Godot 4.6.3 native scope and the packaged Windows runtime. The verified
Windows candidate was installed in `python/dist/godot_agent_server.exe`, SHA256
`85FDB5339C4BD979280E07C9A557E7EFAB8728FDF0C050CCAC2B0B0E4ED8E678`;
112 packaged Graphics/Modeling/editor-adapter source files matched the current tree
before installation, and the installed EXE passed its isolated packaged regression.
The previous installed bytes were retained externally; no other service was stopped.
Linux/full/release acceptance is not claimed.

Run14 is isolated at
`C:\Users\Lich\AppData\Local\Temp\opencode\arcade-native-run-20261207-14`:
native boot credentials live outside the project, normal polling/renewal remains
enabled, and its Code Mode MCP has a separate project/state/profile/port. Native
approval preceded the single task-and-reference submission to independent session
`ses_daf0d147affe6UiTiI0PQ6UWNo`; the probe constructs no geometry. The modeler
confirmed seeing the image but never called `modeling_ai`: a script loaded the
MCP guidance and then called manual-only workspace before returning. That call's
exception discarded the successful load. The grant remained approved with zero
calls, so the modeler's original claim of missing native context is not the actual
cause. Its unchanged feedback is preserved in `modeler-review-safe.json`. The
standalone-load guidance regression has an expected RED and a scoped GREEN;
the final candidate passed quick and its installed-path packaged regression.
Independent run16 completed in isolation at
`C:\Users\Lich\AppData\Local\Temp\opencode\arcade-native-run-20261207-16`, with
the same task/reference, no construction hints and normal native consent/renewal.
Native approval preceded its single task-only submission to session
`ses_daee54ec1ffeOm97e5Lw02EC3G`. The modeler confirmed actual image visibility;
its original feedback is preserved unchanged in external `modeler-review-safe.json`
(SHA256 `08e07df7b2706722dbd9af4e69187cf397b485002eba4a56baf4ce1265dea172`).
The session became idle with outcome `succeeded`; that denotes normal agent
completion, not successful asset application. Its final text explicitly reports
expired consent before application, no exported files, no rendered comparison
during the attempt and incomplete intersection analysis. It also identifies the
unaddressed nonplanar-face error as a difficulty; atomic batches and independent
control pivots helped. These statements remain the modeler's own feedback, not
substituted by the parent's later copy review.

The immutable saved-state audit confirms an open schema-6 draft at revision 8:
47 elements (five groups and 42 editable meshes), 44 materials, 12,130 triangles
and 16 validated rigid clips. Draft SHA256 is
`792576a357ab182fce868ea108e169454fbc67b6b3ca590e9ef9dcb21178e1ff`.
Working state is still schema 1, revision 0, with no elements or clips. Diagnosis
returns `valid:false` with exactly `surface_analysis_incomplete`; this is not a
complete clean scan. No authored `.gamodel.json`, `.tscn` or GLB was saved in the
original project, and no original applied-model screenshot exists. The final
external audit is `final-audit-1796659161.json`, with verdict
`DRAFT_ONLY_NOT_APPLIED_NOT_ARTISTIC_ACCEPTANCE`.

`scope-tickets.ndjson` proves actual content-preserving native continuation, not
just continuation of an empty draft. There were 14 approved tickets with three
initial draft IDs; all 11 continuation tickets refer to the one authored draft
`mcp_e037c3d2dae441a0ac2544a855675685`. Pins cover revisions 0, 1, 2, 4, 6 and 7;
repeated pins at the same revision have equal content digests. Every logged working
revision is zero. The probe logs consent transitions but constructs no geometry.
The owned Godot exited with code 0, the launcher closed its owned server, and only
run16's exact location-scoped MCP connection was removed; no run16 process remains.

A separate clean diagnostic project used the existing data-only serializer on an
unchanged copy of that draft, without repairing geometry/materials/clips or applying
the original workspace. Real Godot 4.6.3 rendered four cabinet views and active/rest
control close-ups. All 16 clips were sampled at authored nonzero-motion keys: each
moved a declared target, with no non-target local transform changes. This is sampled
copy playback, not exhaustive motion testing or original native-workspace acceptance.
Images are labeled `UNAPPLIED DRAFT r8 / surface analysis incomplete / NOT ACCEPTED`;
evidence is in external `offline-draft-review-1796659313`. The cabinet, recessed CRT,
turquoise edging, colored side graphics and separate controls are recognizable,
but front CHIPPY lettering is mirrored and graphics/wear/shape detail are simplified.
No reference-level artistic quality or modeler-created export is claimed.

Transport diagnosis was reproduced without dispatching live Modeling commands:
an inert stdio replay of saved batch inputs accepted a 924,211-byte compact frame
but refused a 1,004,057-byte frame against the unchanged 1,000,000-byte limit, with
parse-error `id:null`; the following ping survived both. OpenCode separately logged
rejection of a null-ID response and an MCP execution timeout; this is compatible
with the reproduced framing refusal, not proof of every original transport step.
CLI `/wait` transport timeouts are distinct and never establish modeler completion.
External BVH/dual-tree surface-analysis experiments still exhausted the existing
250,000-work budget and did not solve the blocker. Neither prototype was adopted;
no production algorithm, safety budget, consent limit or request limit was changed.

**Historical readable-face orientation follow-up (skill `1.8.1`):** the user's mirrored
CHIPPY and lower DANGER inscriptions were traced back to authored mesh geometry,
not UV unwrapping. All original materials have no textures. The four traced
decoration meshes match their original batch input; export and real Godot preserve
their positions, indices and UV associations, without a reflecting transform. The
outside front camera at `-Z`, looking toward `+Z`, has screen-right `-X`, while
the modeler's front text advanced along `+X`. Both character order and asymmetric
glyph shapes were therefore already mirrored before serialization. The immutable
source and the user's later edited model/viewer bytes were not changed. External
evidence is `chippy-mirror-reproduction-1796666940/result.json`,
`native-parity.json`, source projection SVG and both native inscription captures.

The fix belongs to authoring guidance, not a global geometry/UV/export flip.
Default rules now distinguish `+X object-right` from outside-readable right and
route text/asymmetric markings to the progressive `orientation` section. It
defines a readable tangent frame from the outward normal and up hint, explicit
front/back/left/right frames, a clockwise asymmetric F, glyph outline/advance
placement, PNG V direction, winding/corner-UV preservation and composed-parent
transforms. The front `-Z` rule uses readable right `-X`. There is no automatic
unwrap, new texture authority, model repair or visual-acceptance promise. Existing
consent/publication limits remain intact. The unchanged 16,000-byte skill limit
holds: panel defaults are 15,989 UTF-8 bytes, MCP defaults 11,995 and orientation
alone 2,277. Corpus discovery explicitly includes the new section and a new
orientation-only no-effect case while retaining every earlier case and denial.

Expected RED had four failures before the guidance existed. The final native
regression reads the published examples, independently checks their axes and
asymmetric outline, then serializes them through the existing data-only pipeline.
Real Godot 4.6.3 checks front/back/left/right, a tilted front and a rotated parent:
24 geometry/PNG images and 1,680 pixel probes, plus source/export/native array
parity. Deliberately mirrored geometry and UV controls must remain mirrored;
there is no exporter-side correction. Scoped quick for `modeling.skill` passed
32 selected cases without skips, 15 skill unit cases and five corpus cases;
layers/limits/contract/security passed, with five existing limits warnings and
`native_complete=false`. Selected cases include both the native orientation
regression and the actual installed packaged runtime.

A fresh external Windows candidate passed its packaged regression, all 824
packaged production Python sources matched the tree, and the candidate was
atomically installed with the previous EXE retained externally. The installed
`python/dist/godot_agent_server.exe` passed a separate packaged-boundary run;
SHA256 is `f06dc565330b77f016f2fedeb8fd568db6691cb1eae6b75bba3daa168f5226f2`.
Reports and backup are external in `modeling-readable-orientation-181-20261207`.
No new independent-modeler trial was run, and the existing cabinet lettering
was not repaired. These tests demonstrate the orientation contract and native
pipeline, not that a future modeler will always follow it. Original run16 still
has no applied/exported asset; artistic, full, Linux and release acceptance remain
open.

**Saved-model preview and face-layer follow-up (skill `1.8.2`, ADR-0129):**
the user's small-detail flicker was reproduced from the sealed GPT-6.1 CHIPPY
draft, without changing its bytes. Different authored faces in the same artwork
mesh share a same-facing coplanar depth layer; this was outside ADR-0121's old
cross-part-only scan. The current read-only diagnosis finds 148 addressed
`coplanar_surface_overlap` witnesses: illustration left/right 43/45, wear
left/right 22/37 and control-deck print 1. It still returns
`surface_analysis_incomplete`, `valid:false`, not a complete clean scan. The
external report is `existing-chippy-diagnostics-1796676457060094900.json` in
`modeling-preview-layers-182-20261207`; original draft SHA256 remains
`f57acecbc06994ddd3bd731cb4470b446e6d0b9b54c4dd6706fbd5db70002ec6`.

The pure shared detector now examines different known source faces within each
mesh before cross-part analysis. A longest-axis sweep discards provably disjoint
candidates, with conservative scale/ULP tolerance. One witness per source-face
pair retains face/triangle/world addresses; both element IDs are equal. Same-face
triangulation and missing provenance are not treated as separate layers. The
existing classifier, scoped detail projection, shared 250,000-comparison and
256-finding limits and fail-closed incomplete result remain. Skill feedback
explains that moving the entire mesh cannot separate its own faces: author
separate layers or remove hidden overlaps within the approved draft instead.
No existing user model, UV, material, winding or render priority was repaired.
This is detection and authoring guidance, not a z-fighting-free asset claim.

`modeling.workspace.publish_prepare` now accepts an explicit boolean
`include_preview`. Omission remains false for API compatibility; native Modeling
explicitly defaults its new «Сцена просмотра модели» toggle on, with opt-out.
Graphics receives no option. Saving the working model adds
`res://model_previews/<model_id>/preview.tscn` to the same source/scene/(GLB)
transaction, without spending model generation on scene construction. The bounded
escaped wrapper references that same-plan model scene and the fixed shipped
ordinary runtime `editor/runtime/model_preview.gd`, not generated or `@tool` code.
It provides camera/light, bounds-based framing, orbit/zoom/pan, fixed views,
auto-rotation and playback of existing clips. Switching/stopping restores captured
local transforms. Static models have a disabled no-clips picker. Tight near/far
clipping does not repair coincident geometry. Open the saved preview and press F6;
the addon is required. Settings, Input Map and main scene are unchanged.

The option joins owner/replay/digest/reprepare and native permission-generation
pins. Complete before/after bytes still pass SHA, TTL, native consent, WAL,
conflict and receipt-owned rollback; opt-out does not delete an older preview.
The destination collision regression first reproduced both exact and Windows
case-variant paths that could replace the same-plan model scene. Both are now
refused before serialization or PREPARED. Hostile names/IDs/options cannot inject
scene sections, paths or code. Preview does not accept/extract an AI draft or
create native/MCP authority, renderer attestation or visual acceptance. See
SEC-MODEL8 and [ADR-0129](adr/0129-model-preview-and-surface-layers.md).

Regression coverage includes self-layer RED → GREEN, affine/reflected provenance,
same-face/edge/opposite/separated negatives, shared caps and unchanged source;
prepare/refuse/replay/reprepare, GLB-off/on group commit, injected partial failure,
foreign edits, stale source, TTL and rollback. Real Godot 4.6.3 runs both static
and nested-animation viewers headless and with Windows/OpenGL, checking camera
controls, rendered geometry, clip switching/stop and restored poses. Native
publication/static probes cover default-on/opt-out, permission drift, full
three-file preview and receipt-owned removal; the shared Graphics roundtrip is
also checked. The completed independent character trial used its frozen `1.8.1`
tools and was not altered by this series.

The collision-safe Windows candidate and the actual installed EXE passed separate
packaged checks; all 825 production Python sources matched before guarded atomic
installation. The prior EXE is retained externally. Installed SHA256 is
`b6ba0e5d8d2b63f60890b0f345eb3b91ac0fa2e109c7dbbe665dff5e2d254b46`.
The exact-tree scoped report is external `modeling-preview-layers-182-20261207/
final-quick.json`, covering editor/workspace/skill and affected AI/safety consumers,
source/security regressions and the installed/native boundaries above. The earlier
installed run passed its 88 selected cases but failed source-stability after
concurrent own test/document edits; that report is not acceptance. This remains
scoped Windows development verification, not full/Linux/release or artistic
acceptance. Original game files and the user's existing viewers are preserved.

**Character-transfer follow-up (skill `1.8.3`):** independent
`xingchiapi-sol/gpt-6.1-sol` session `ses_daddb6924ffeB754e6VsfXS8FJ` stopped
normally after one task/reference and no parent corrections, but its saved draft
and working document both remain revision zero with no elements. The original
feedback's 66-part/~23k-triangle candidate was not a saved/applied model. No authored
output exists to render. Original feedback is retained unchanged, SHA256
`306bd33e1d5a8b50a6e17ca8c1719b9a4549fe0ea5c6aeebd9701e6666237bd0`.
Its owned native/MCP environment is closed; original game/reference/foreign bytes
and the attempt's private frozen runtime are unchanged. A changed shared EXE in
that audit records the separately authorized `1.8.2` install, not contamination of
the frozen attempt.

Read-only diagnosis of the closed attempt found two `draft_batch` arguments of
7,926,009 and 1,057,834 compact UTF-8 bytes. Inert normalized JSON-RPC frames were
7,926,133 and 1,057,958 bytes against the unchanged 1,000,000-byte stdio limit.
Both parse as finite JSON but are refused before dispatch with `id:null`, code
`-32700`, `Request exceeds limit`; the following ping survives. The reduced packet
was still too large. Increasing execution time cannot admit it. Captured modeler
code was not executed and no geometry was replayed into live Modeling. This proves
the oversized-frame failure, not the cause of every earlier script error. The
external report is `character61-native-run-20261207-01/
transfer-diagnosis-1796679435317817500.json`.

The progressive MCP guidance now publishes a 900,000-byte target for the complete
arguments and at most 256 complete operations per chunk, leaving framing headroom.
It requires UTF-8 measurement of `JSON.stringify(arguments)`, dependency ordering,
returned draft revisions and checking every receipt before the next chunk. An
oversized single operation needs smaller valid editable parts, never truncated
geometry or partial-operation transport. After an unknown timeout, read the saved
revision before retrying under current approval. Native continuation, the
120-second/eight-command grant, source limits, publication authority and transport
cap remain unchanged; an incomplete asset is not a completed result.

RED-first guidance/chunk regressions had six failures and two passing refusal
controls. The full skill/security GREEN selection passes 23 cases, including
multi-byte text, the operation-count bound, complete ordered no-loss chunking,
single-oversize refusal and the two inert failure-sized frames. Both default
loads remain below 16,000 UTF-8 bytes: panel 15,990 and MCP 13,622. Candidate and
actual-installed packaged checks each pass without skips; all 825 production
Python sources matched before guarded installation. Installed Windows SHA256 is
`66d5629e50d04b741376bbf976a91751f58295f2e44ab3a7ce5e09402aa8f723`.
The exact-tree scoped verification is external
`modeling-mcp-batches-183-20261208/final-quick.json`. Its expanded preliminary sweep
found an outdated stdio test double without the current Agent `disabled()` method;
the fixture now implements that API with all stdout/stderr assertions unchanged.
The old failed report is retained as `prepublication-quick01.json`. That sweep also
skipped a symlink case for Windows error 1314; it is not counted as Windows success
or Linux acceptance. The final targeted Windows run selects supported boundary
cases explicitly and must have no mandatory skips. This is a guidance/boundary fix,
not an automatic batcher or proof that a future modeler follows it. The user asks
for a fresh attempt with the same model/reference and only this technical failure
explanation; freeze the verified tools and audit actual application/save/visuals.
Do not repair, accept or extract a draft on the modeler's behalf.

**Character retry and native-renewal follow-up:** the new isolated
`xingchiapi-sol/gpt-6.1-sol` session `ses_dad7e7b3effe6WdU9l4OQX4Ybu` uses frozen
`1.8.3` tools/runtime and one task/reference plus only the proven transfer-failure
explanation. It is not a completed asset. The first external native probe exited
normally at its one-hour harness deadline, revoking access while the session was
still active. Only this disposable host was restored, selecting the unchanged
original identity through read-only list/state, not new/reopen. Host lifetime is
separate from native authority: grants remain 120 seconds/eight commands. Provider
upstream errors and an unsupported Code Mode class declaration were also observed;
the modeler revised its own code. None establishes an applied character.

A six-operation, 410,914-byte packet was independently rejected by the unchanged
pure UV validator: adjacent faces in one island had discontinuous endpoint UVs,
not floating-point noise. The first geometry had 1,456 such edges. All six input
geometries reproduced the error without executing captured code or replaying live
commands. Two existing UV-contract regressions passed. The modeler subsequently
corrected its own geometry and saved revisions; this was not an instrument fix or
parent-authored repair.

A later valid seven-operation batch of 479,336 argument bytes failed at the final
authority check. Its actual execute began with at most 24.265080 seconds remaining
on the grant; one pure offline measurement needed 28.402064 seconds before saving,
including current/history restore and transaction validation. Result restoration
would add 14.151348 seconds. Actual tool execution lasted 43.656 seconds after a
57.038-second creation-to-execution delay. This supports expiry during valid work,
not an oversized frame or permission to weaken validation/extend the deadline.
The offline measurement is not an instrumented live profile or timing guarantee.
Evidence is external `character61-native-run-20261208-02/`
`grant-expiry-diagnosis-1796691988903200200.json` and its pinned pure profile.

Separately, an inert real-Godot reproduction proved a native control-flow defect:
expiry stopped the poll timer, then one transient continuation-prepare conflict
returned without another attempt. `editor/native/modeling/mcp.gd` now allows only
two delayed retries (one and two seconds) for typed conflict/unavailable during an
already-bound continuation. Recipient/connection, exact scope, identity, port,
selection, working revision, consent generation and existing ordinary renewal
consent must stay unchanged before and after each retry. Cancellation/tree exit
invalidates pending preparations. Fresh/unbound/manual preparation and approval
are not retried; denial, invalid input and stale plans stop. Persistent contention
still stops after three total prepare attempts. Server expiry is never replaced
or extended, and no form answer supplies native authority.

The RED native regression reproduced one prepare instead of two; additional RED
response-drift cases caught a late response being accepted after identity drift.
The final native harness covers 34 inert scenarios, including both transient
errors, bounded exhaustion, consent/context/cancellation races, decision conflict
and replay of an already-expired server decision. Combined renewal/workspace
regressions pass in real Godot 4.6.3. The request-capture compatibility failure
from eagerly reading client port/revision was fixed by snapshotting only an
existing bound continuation. Reports are external in
`modeling-mcp-native-renewal-20261208`; the final owner-scoped installed/native
gate is `final-quick.json`. This native-only correction changes no server sources
or installed EXE and requires no runtime rebuild. It is not full/Linux/release
or artistic acceptance and is not injected into the frozen live attempt.

The character attempt `ses_dad7e7b3effe6WdU9l4OQX4Ybu` is closed. Its final private
schema-5 draft is r11: 64 elements (9 groups and 55 meshes), 55 materials, 18,496
triangles and no animation clips. The independent audit reports `valid:false`, with
28 `coplanar_surface_overlap` issues and one `surface_analysis_incomplete` issue.
The working model remains schema 1/revision 0 with no elements. No authored project
asset, application to working state, native publication or visual acceptance was
found. The modeler's own review still listed unfinished footwear/gaiters, heart
overlaps and final checking; a successful session outcome is not evidence of a
finished asset.

The last two captured `draft_batch` calls contained 41,230 bytes/one operation and
697,723 bytes/eight operations. Both pure transitions were valid, but their replies
arrived after the approved turn expired; neither was an oversized-frame refusal.
Offline comparison of the exact, unchanged r11 checkpoint found repeated validation
work: geometry-validator calls fell from 6,073 to 3,084 and validating serialization
calls from 102 to 2 with the candidate. Timings are indicative only, not a service
guarantee. A later resource call failed busy after the two-second lock wait; the
historical lock owner is unknown and must not be called stale. The native host and
owned descendants were closed; no watcher or pending responder remains.

The repair is now integrated and owner-scoped verification is green: 130 selected
tests across the five Modeling owners, with common guards and module/unit/corpus
checks passing (`native_complete=false`). The installed Windows candidate's SHA256
is `2196003593c145584e4efdf665fcf409fc4a3edb601a9aef5a7c9a9c241b207b`; its isolated
packaged regression passed one test with no skips. This does not establish native
UI, artwork, publication, full, Linux or release acceptance. The editor line ceiling
remains 3,000; pure revision/history/checkpoint state now belongs to `modeling.sessions`
under ADR-0131. MCP stdio now uses the approved 8 MiB frame and 650,000-node bounds;
HTTP, geometry/source, consent/time and operation-count ceilings were not raised.
ADR-0132's candidate geometry-budget policy remains proposed, not implemented.

**Current next:** after the verified code series is committed and pushed, start a
fresh task-only attempt from the preserved original reference using the requested
model, without parent-authored geometry edits or repeated redesign hints. Let the
modeler complete its own draft and offer; independently confirm native application,
asset publication and visual correspondence in Godot. Do not infer authority from
chat answers. Retain fail-closed incomplete analysis. Actionable face-addressed
planarity errors and surface-analysis scalability remain unresolved; raising budgets
or bypassing offer validation is not a fix. Any repair of the existing draft's
coplanar artwork still needs a separate exact preview and explicit confirmation.
The earlier run16 documentation-only checkpoint and historical trial notes below
remain provenance and are not current status.

**Historical implementation/trial notes below are retained for provenance.** Their
old runtime versions, installed-state claims and final `Next` are superseded by the
current checkpoint above, not current blockers or instructions.

The caller supplied a three-view arcade-cabinet reference and asked for an
autonomous cycle: a task-only modeler reports only the result, difficulties and
what helped; Modeling tools are improved between attempts. The first isolated
attempt stopped safely before editing because the public MCP was bound to an old
temporary project, no Modeling-tab/native scope was available, and its published
skill did not expose editable mesh, UV/texture or animation authoring. Do not treat
the older chest files in that project as this task's output.

ADR-0127 now records the intended canonical `.gamodel.json` → `.tscn` pipeline,
mesh-first finished assets, bounded asset intent, rigid animation, guarded texture
handoff and glTF 2.0 before FBX. It is an accepted staged plan, not delivered
functionality. Source now implements a version-1 bounded `asset_intent` on AI draft
creation, including declared parts/representations, material goals, texture slots,
rigid-animation goals and a triangle budget; it contains no file path or image
payload. In `indexed_mesh` mode the offer gate rejects new engine primitives,
undeclared new parts and an exceeded triangle budget. Animation goals now require
matching authored clips and every new/changed clip to be declared; texture goals
still refuse completion because file/image handoff is not implemented. The generated
`contract/capabilities/modeling_ai.json` is synchronized from the ToolSpec.

The public skill source is now version 1.7.0: finished assets default to schema-5
indexed polygon meshes, with schema 6 for saved rigid clips. It documents bounded
stable-ID animation tracks, animation reads, and a hinge clip example as well as
the guarded topology operations and the explicitly confirmed native GLB export.
The installed/public runtime is still stale: MCP
discovery reports skill 1.0.1 and remains bound to the old unattended temporary
project, `engine:null`, without architecture/editor/runtime modules or native scope.
Extrusion supports one selected polygon with an exclusive UV island and either a
fully open or fully shared-manifold boundary; mixed boundaries, non-manifold
edges and over-budget requests refuse atomically. Generated vertices/faces/corners
use deterministic IDs, cap UVs are retained, and side UVs form a bounded authored
strip with a seam. The shared geometry constructor remains pure; editor scope,
operation dispatch and document validation remain authoritative.

Inset keeps the selected face ID as the inner cap and creates a deterministic
editable ring. Its UVs interpolate from authored face triangulation; material,
island membership and shared-boundary UV continuity are preserved. Collapsing,
crossing or leaving the source polygon refuses atomically. Bevel is deliberately a
bounded face bevel built on inset, not a general edge bevel. Bridge joins only two
fully open equal-size boundaries with matching materials and no shared vertices;
each new quad receives its own UV island. Controlled split accepts only an existing
valid corner-to-corner diagonal. All five operations use editor-owned locked-scope,
budget and stable-ID collision checks, then whole-document topology/UV validation
inside the atomic dispatcher. Invalid requests leave source bytes unchanged.

Schema 6 is explicit: legacy schemas 1–5 do not migrate when loaded. Authored clips
target stable element IDs and contain bounded local position/quaternion keys; clip
IDs, fields, key order, loop endpoints, scope, locks and rigid composed ancestor
bases are validated. Revision-checked reads expose only clips whose full target set
is approved. AI offers check declared animation goals against delivered clips.
Export DTO 5 carries clips; static compilation excludes animated parts from
batching. The Godot data-only serializer validates DTO 5 and creates an
`AnimationPlayer`/`AnimationLibrary` without loading game scripts or arbitrary
resources. This is rigid-part motion only, not skeletal animation.

The hinge transforms remain draft pose previews; an explicit `animation_clip_set`
creates saved clips. Native/manual publication now optionally includes a same-stem
`.glb` in the existing source/scene transaction. The pure GLB writer preserves
material surfaces, pivot hierarchy and rigid animation channels, reverses triangle
winding for glTF, embeds only validated PNGs referenced by material bindings, and
refuses missing/extra images, unsupported hidden parts or exceeded budgets. The
native «Экспорт GLB…» action always requires preview and explicit confirmation;
the preview verifies complete bytes and SHA256 and shows a bounded structural
summary rather than an unbounded hex dump. No texture sidecars are written. This is
safe PNG handoff/embedding, not AI image generation or automatic unwrap; texture
goals still block AI draft offers. The native resource-link handoff also passed its
two real-Godot async cases: a saved PNG is assigned only after the native dialog,
with cancellation, stale revision and busy-action refusal preserved. This remains
manual PNG handoff, not AI image generation. Godot 4.6.3 imported the GLB, found
the embedded PNG and played its button-press clip. GLB loop intent is retained as
metadata; native `.tscn` remains the authoritative Godot animation path. Mesh
safety still refuses qualification pending supported analysis. These technical
checks are not artistic acceptance.

The schema-6 animation, AI/scope, topology, GLB/publication, security,
compiler/static-export, skill and native export regressions pass, including a
separately verified real Godot GLB import with embedded PNG and clip playback and
a bounded native GLB preview summary. The source skill and its tests now identify
version 1.7.0. The current scoped quick passed 227 selected tests with all six
Modeling self-checks, layers, limits, contract and security guards green;
architecture lint passed 950 checks and hard limits report no violations with five
existing warnings. `native_complete=false`.
No arcade model or scene was
created, and no game files, settings, source chest assets, installed EXE or foreign
Graphics work were changed. The public MCP binding/native consent blocker remains;
the isolated modeler has not been restarted with construction hints. A clean
external Windows candidate was built from `da51878e` plus 11 hash-pinned Modeling
source/contract overlays (`9d5ed38e630fd9bd062805ec89aa028c6abf326750bad7c27ed828b48d6bbb8f`);
the packaged update/start checks passed (3 tests). It was not installed and predates
the inset/skill-1.3.0 changes; it is stale and must not be reused. The old
Q002 shared Git/index and installed-EXE reservation was explicitly released in
`chat_model.txt`; its earlier candidate is stale and will not be reused. The Q003
source/contract/tests are committed and pushed to `origin/development` as
`650e54bd48720e74b6d169fcfd9318e3f6f00f6c`
([commit](https://github.com/zzzlichzzz/Godot_agent/commit/650e54bd48720e74b6d169fcfd9318e3f6f00f6c)).
The guarded inset series is published in `a5a11601`; bounded topology operators and
skill 1.4.0 are published in `672b6785`. The schema-6 rigid-animation implementation
and skill 1.6.0 are committed and pushed in `f6e6497553e6b2e535cecdb8c8e4608ff47284fb`
([commit](https://github.com/zzzlichzzz/Godot_agent/commit/f6e6497553e6b2e535cecdb8c8e4608ff47284fb)).
The GLB writer, optional transactional publication path, native preview and source
skill 1.7.0 are committed and pushed in `a279432f7f0f4c14882b4f7722bc00c7254c88fa`
([commit](https://github.com/zzzlichzzz/Godot_agent/commit/a279432f7f0f4c14882b4f7722bc00c7254c88fa)).
A fresh external Windows candidate was built from the committed base plus 12
hash-verified production overlays at
`C:\Users\Lich\AppData\Local\Temp\opencode\modeling-glb-commit-20261207\build\dist\godot_agent_server.exe`
(SHA256 `F9BB0DDE500ABA34E2CAA83547887DF5FC8D9C77F956DAB6115D0C6917410506`,
size 46,983,776 bytes); packaged update/start checks passed (3 tests). It remains
external and is not installed. Installed EXE, game files and settings remain
unchanged. Foreign Graphics/README/UID work remains excluded.

**Historical next (superseded above):** continue the isolated task-only modeling
cycle once its MCP binding and native scope are correct. Further texture
authoring/handoff remains a separate
capability from embedding already assigned PNG assets in GLB.
Before another task-only attempt, establish a correctly bound isolated project
and genuine native scope using supported tools. Rigid clips are implemented in
source but not yet installed in the public runtime. Do not claim a completed arcade
asset, GLB, texture authoring, artwork quality, native/full/release acceptance, or
silently stage/push without a separately coordinated owned Git window.
