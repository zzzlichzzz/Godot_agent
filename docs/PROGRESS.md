# Открытые проверки

Здесь незавершённые проверки (воспроизведение, последний результат, блокер и следующее действие) и компактный регрессионный минимум. Порядок разработки и приёмки — в [development.md](development.md), идеи без воспроизведённого дефекта — в [future.md](future.md).

**Ближайший ручной шаг:** на временной копии проекта, не в рабочей игре, пройти [пять сценариев в панели](d137-retest.md). Для расхождения записать номер сценария, время, ожидаемый и фактический результат. Автоматические прогоны не заменяют проверку настоящего сайта модели.

## Текущий план исправлений — 2 декабря 2026

Шесть пунктов запроса на базе `6f1d8f3` выполнены отдельными исправлениями в `development`; открытых строк этой очереди нет. Дальнейшие незавершённые проверки перечислены ниже. Их закрытие и полная приёмка остаются обязательными перед `main` или релизом.

**Новый запрос после полного прогона:** исправить обнаруженные блокеры и подготовить ручную приёмку, без слияния и выпуска. Исходная версия — `030385b`; подробности прежнего неуспешного прогона ниже остаются историческими фактами, не заменяются новыми результатами.

| Очередь | Исправление и критерий | Статус |
|---|---|---|
| 3 | Разобрать 13 discovery-отказов у владельцев, не маскировать незавершённый функционал пустыми manifest | Ожидает |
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

**Следующее действие:** установить причину order-dependent `RuntimeError` подготовки записи: исходный typed-preview security-тест отдельно проходит, но в полном наборе падал. Затем исправить подтверждённые corpus/contract-расхождения и discovery. Прошедшие отдельные серии не разрешают переписывать прежние goldens и не заменяют полный gate.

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
2. **Полный collection и исторические доказательства:** первоначальные collection/scope, четыре native semantic-расхождения и восемь Python byte/pin-отказов исправлены отдельными сериями выше. Новый полный набор исполнился с 74 отказами; semantic A3/judge и другие контрактные расхождения ещё не закрыты. Нельзя обновлять frozen bytes или обходить collection hook ради зелёного статуса.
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
