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
