# ADR-0109: обратимый перенос метаданных native log wire

Статус: принято для offline reference harness, не для продукта.

## Основание

Замороженный C1 librarian capture сделан на Windows: append text IO даёт CRLF,
а `os.path.abspath` записывает Windows-разделитель в поле `root`. На Linux те же
native операции дают LF и POSIX root. `librarian.py` всё ещё побайтно совпадает
с corrected-native pin (97 676 байт, SHA256
`340b5dd2be96ebc4fd2e920889b275f66d9f70e4e1284bc11676db6a96551ad9`).
Это позволяет отдельно проверить исходный writer, а не выводить контракт из
ответов новой реализации. IO-модель POSIX не заменяет настоящий Linux gate.

## Решение

Только observer известных addon/history librarian log и явного fallback log
может перевести native newline и завершающее JSON-поле `root` в dialect capture.
Разрешены ровно корни disposable `project` и `fallback-project`. Все остальные
bytes, включая payload, JSON-порядок/пробелы и rotation prefix, остаются
неизменными. Для `.1` разрешён только тот же перенос root/newline, но не
изменение архивного payload. Неожиданные newline, root, JSON или prefix — ошибка,
не основание принять несовпадение. Преобразование обязано быть обратимым.

Обычные project snapshots не используют adapter, даже для файла с таким именем.
Нет изменений runtime logger, native pins, observations, case count или полного
сравнения результатов. Реальный native writer проверяется отдельно; его IO
dialects проверяются независимыми literal assertions. Изменение payload должно
оставаться видимым после переноса. Native Linux full остаётся обязательным.

## Уточнение T1: четыре поля абсолютного пути в read/prepare планах

Полный Linux run `47031701495` показал различие только OS-разделителей в
`split-py-plan.value.addon_dir` и единственном `files[0].absolute` трёх
`node-rename`/`node-reparent`/`node-delete`. Эти поля — metadata disposable
проекта, не Godot resource paths, содержимое patches или authority для apply.

Только reference assertion этих четырёх точных pinned input может обратимо
перевести **одно заранее объявленное поле** из native dialect в Windows capture.
Проверяются полные pins reference/source manifest, полный input, форма контейнера
и точный относительный suffix; неизвестный record, root, separator, дополнительный
patch либо error вместо плана отвергается. Сначала выполняется настоящий native
entrypoint и обычный observer с неизменностью project bytes; затем переносится
только metadata. Runtime, generic normalization и frozen ответы не меняются.

Roundtrip обязан вернуть весь исходный observation. Изменения hashes, bytes,
diff, resource paths и прочего payload остаются видимыми полному frozen сравнению.
Отдельный unadapted host тест проверяет настоящий абсолютный путь, same-file
identity и неизменность проекта. Нет новых exclusions; source-pin assertions и
все T1 cases остаются обязательными. Scoped GREEN не заменяет complete native gate.

## Уточнение A1: runtime envelopes и log cursor metadata

В Windows capture 18 точных A1 inputs для `request`/`finalize`/`log` содержат
native абсолютные пути disposable проекта и журнала. Исторический Linux full
`47031701495` отличается в этих полях только separators. Для этой группы
разрешён перенос ровно двух явно указанных slots на input: `pending.project_root`
и `pending.log_cursor.path` в request/envelopes либо `initial.path`/`cursor.path`
в log observation. Разрешены только suffix `project` и `user/logs/godot.log`.

Перед переносом проверяются полные pins A1 manifest/catalog, полный input и pin
неизменённого observation. Source-pin assertions и полное сравнение сохраняются.
Настоящий runtime и обычный observer выполняются до переноса; reverse roundtrip
обязан вернуть весь native observation. Generic normalization, IO, capability,
token/report/log payload и frozen bytes не изменяются. Незнакомый input, другой
root/suffix, отсутствующий cursor или error вместо envelope отвергается.

Отдельные unadapted host проверки проверяют genuine абсолютные paths до prefix
normalization, same-file identity там, где файл существует, cursor offset и
содержимое/error payload. Windows capture не подменяет POSIX семантику журнала;
все прежние A1 cases, source pins и полные native gates остаются обязательными.

## Уточнение A2: абсолютный metadata slot нормализованных scene/resource actions

Для 16 точных pinned A2 inputs из `scene_actions`/`resource_actions` разрешён
обратимый перенос только `result.normalized[1]` и `result.normalized_again[1]`.
Это абсолютные пути disposable файлов, не canonical action, resource path,
digest, подготовленный preview, UUID, expected hash или authority для apply.
Registry заранее задаёт полный относительный suffix каждого input; проверяются
полные manifest/catalog/observation pins, полный типизированный input и форма
обоих двухэлементных carriers. Настоящие normalize/prepare и обычный observer
выполняются первыми. Reverse roundtrip обязан восстановить весь observation;
любая порча payload остаётся видимой полному frozen сравнению.

Отдельные unadapted host проверки проверяют оба genuine абсолютных пути до
prefix normalization, существующий same-file target либо явно отложенный
отсутствующий target, повторную normalization, previews и неизменность project.
Generic normalization, IO, source proofs и frozen bytes не меняются. Остальные
A2 inputs, в частности file-refactor case-only identity, этим решением не
охватываются; ни scoped GREEN, ни metadata transport не заменяют native gates.

## Уточнение A2 file-refactor: metadata без case-only identity

Для 13 точных pinned `file_refactor` inputs разрешён обратимый перенос только
`absolute` в reference hits и `absolute`/`dest_absolute` в обоих подготовленных
списках `result.prepared.files`/`result.again.files`. Registry заранее задаёт
полный упорядоченный набор carriers, action/resource paths и project-relative
suffix каждого slot, включая `.import` companion. Полные manifest/catalog и
observation pins, типизированный input, точные carriers/root/suffix проверяются
до переноса. Настоящие find/prepare и неизменённый observer выполняются первыми.

Полный reverse roundtrip обязателен. Resource paths, requested destination,
actions, raw bytes/hash, BOM/CRLF/invalid UTF-8, diffs, occurrences, companion
markers, affected paths и snapshots остаются видимыми полному frozen сравнению.
Отдельные unadapted host executions измеряют настоящие пути до normalization,
существующую same-file identity, явно отсутствующие destination targets, genuine
raw bytes/hash, повторную подготовку и отсутствие эффектов.

`file_refactor-case-only` и `file_refactor-directory-case` здесь запрещены:
различие регистра destination связано с физической identity, не с separator
metadata. Они не исключаются из полного набора и требуют отдельной диагностики.
Нет filesystem emulation, изменений production, generic normalization, frozen
bytes, source proofs или native scope; scoped GREEN не заменяет полный gate.

## Уточнение A3: абсолютные metadata paths в подготовленных symbol patches

Для 33 точных pinned A3 inputs разрешён перенос только `absolute` в двух
списках `result.prepare_rename.files`/`result.prepare_rename_again.files`.
Registry заранее объявляет полный упорядоченный набор project-relative suffix
каждого input; количество carriers, их resource paths, корень и suffix должны
совпасть. Полные manifest/catalog/observation pins и типизированный input
проверяются до переноса; неизвестный input либо error вместо плана отвергается.

Настоящие find/analyze/prepare и неизменённый observer выполняются первыми.
Обратный перенос обязан вернуть весь native observation, включая JSON types.
Остальные payload, source proofs, frozen bytes и прежняя D131 report migration
не меняются: hashes, raw bytes, diffs, resource paths, `file_rename`, references, warnings
и public previews остаются видимыми полному и canonical frozen сравнению.

Отдельные unadapted host проверки проверяют каждый genuine абсолютный путь до
prefix normalization, same-file identity, raw before bytes/hash, повторную
подготовку и неизменность проекта, включая BOM/CRLF. Нет filesystem model,
новых exclusions или замены generic normalization; полные native gates и
остальные A3 cases остаются обязательными.

## Уточнение project/settings: абсолютный metadata path подготовленного проекта

Для 15 точных pinned settings inputs разрешён обратимый перенос только
`result.project_file` с suffix `project/project.godot`. Полный manifest pin
сохраняет source proofs и pins всех records; перед переносом проверяются точная
manifest row и полный типизированный record. Настоящие normalize/prepare и
неизменённый observer выполняются первыми. Reverse roundtrip обязан вернуть
весь observation; error вместо подготовленного settings результата отвергается.

Canonical action, capabilities, hashes, UUID, editor-required marker и весь
остальной payload не меняются и остаются видимыми полному frozen сравнению.
Отдельные unadapted host проверки проверяют настоящий абсолютный путь до prefix
normalization, same-file identity, genuine project bytes/hash, preview и
неизменность проекта. Ошибки, отказы, другие project records, generic
normalization, runtime IO и native scope этим решением не изменяются.

## Уточнение project/security: абсолютные metadata paths без переноса policy

Для 102 точных pinned security inputs разрешён обратимый перенос только
`result.classification.absolute_path` и/или строкового `result.resolve`, когда
соответствующий slot заранее объявлен для input. Registry задаёт полный suffix;
полный manifest pin, authoritative row и типизированный record проверяются до
переноса. Настоящие classify/resolve/access/read и неизменённый observer
выполняются первыми; полный reverse roundtrip обязателен.

Capability flags, trust, classification kind/booleans/error, исходный path,
read/write/reference decisions, policy-read payload/errors и snapshots не
переносятся. В частности, empty/NUL inputs сохраняют настоящий invalid/denial
результат: transport строкового resolve не делает такой путь допустимым.
Никакие error messages, исключения, относительные resource paths или opaque
path-shaped payload не нормализуются этим adapter.

Отдельные unadapted host executions проверяют genuine абсолютные пути до prefix
normalization, физические file/directory identities либо явно отсутствующий
target, настоящие policy decisions/read payload и отсутствие эффектов. Для NUL
нельзя требовать физического target; обязательны исходный NUL, invalid
classification и все три отказа. Прежняя symlink-privilege capture и отдельные
genuine containment tests не меняются. Нет filesystem emulation, изменений
production IO, frozen bytes, source proofs, generic normalization или scope.
