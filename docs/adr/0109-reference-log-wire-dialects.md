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
