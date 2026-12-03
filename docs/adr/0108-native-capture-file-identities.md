# ADR-0108: перенос файловой identity захваченного native fixture

Статус: принято. Дата: 2026-12-03.

## Причина

Windows-native C23 `expanded-resource2` захватил обращение `data.TRES` к
единственному файлу `data.tres`. На исходной файловой системе это одна identity.
Обычная копия bytes на case-sensitive Linux не сохраняет такое предусловие.
Превращать production filesystem в case-insensitive или менять frozen ответ нельзя.

## Решение

- Только adapter фиксированного C23 fixture материализует недостающее имя
  `data.TRES` как настоящую относительную ссылку на `data.tres` внутри disposable
  проекта. На Windows проверяется существующая same-file identity без новой записи.
- Единственный разрешённый record и его фиксированные input/fixture/entrypoint
  проверяются явно. Чужая identity, отсутствующий target и конфликт отказывают;
  adapter не перезаписывает существующие пути и не выводит подготовку из результата
  текущего runtime. Исходный fixture, frozen bytes, hashes и ответы не меняются.
- Дальше вызываются настоящий module entrypoint и production ports; ответ целиком
  сравнивается с прежним capture, отсутствие эффектов проверяется после подготовки.
  Ни case, ни весь corpus не исключаются из Linux gate.
- Это воспроизведение исходного файлового предусловия, не утверждение о нативной
  case-insensitive семантике Linux. Отдельная обязательная проверка вызывает client
  без adapter: неверный регистр отсутствующего имени на POSIX должен отказать,
  а на Windows — разрешиться в настоящий файл. Продуктовое поведение не меняется.

## Проверка

Общие integration-тесты проверяют same-file identity, неизменность исходного
fixture, отказ при конфликте и реальную host-семантику без adapter. Полные native
gates на обеих ОС обязательны; Windows GREEN не заменяет настоящий POSIX symlink.

## Уточнение C22: identity и физический эффект регистра

Linux-прогон `46990758077` выделил три случая, а не отказ всего рефакторинга.
`q6-native-uppercase-addons` обращается к `ADDONS/foreign/a.bin`, когда capture
содержит только `addons/foreign/a.bin`. Его adapter восстанавливает именно эту
same-file identity настоящим hard link в disposable дереве: symlink изменил бы
само предусловие политики записи. Record/provenance фиксированы; конфликт,
ссылка вместо regular target и изменившийся вход отвергаются без перезаписи.
Настоящий prepare всё ещё обязан вернуть прежний policy denial без эффектов.

В `q2-parent-prepare` и `q2-directory-prepare` прежний verifier ошибочно приписывал
POSIX дополнительный Windows-эффект D9: смену физического регистра общего
каталога вместе с невыбранными siblings. Такое перемещение требуется только если
оба имени **до apply** обозначают один настоящий каталог. При отсутствующем
отдельном POSIX destination применяются ровно сохранённые native file steps.
Предусловие снимается через filesystem identity до исполнения, не выводится из
полученного результата. Сырые bytes каждого шага, полный набор фактических файлов,
исходные Windows assertions и точный inverse остаются обязательными. Защищённые
невыбранные bytes нельзя заставлять двигаться на POSIX ради Windows-ожидания.

Все 52 record по-прежнему выполняются на обеих ОС; новых platform exclusions нет.

## Уточнение D13: completed external leaf-case anchor

`sync-leaf-case` содержит только физическое имя `src/A.gd` после внешнего
rename. На Windows старое `src/a.gd` всё ещё обозначает тот же файл; на POSIX
оно отсутствует. Frozen native effects и original bytes не содержат нового
internal поля `anchor_already_completed`. Прежний adapter ошибочно выводил
ожидание этого поля только из ID record, независимо от реального предусловия.

Теперь ожидание снимается до sync через настоящую same-file identity старого
и нового имени. При доказанном alias по-прежнему запрещён anchor receipt;
rollback восстанавливает patches, сохраняя уже опубликованный внешний регистр.
Без alias POSIX обязан записать настоящий anchor receipt и восстановить исходные
имена при rollback. Полные captured effects и точные исходные bytes/names
проверяются в обеих ветках; из результата runtime это предусловие не выводится.
Все 52 record остаются обязательными на обеих ОС, frozen ответы не меняются.

## Уточнение security-126: отсутствие привилегии — вход OS, не policy proof

Project capture явно содержит Windows `ERROR_PRIVILEGE_NOT_HELD` (1314) при
создании directory symlink. На Linux и привилегированном Windows этот вызов
успешен: текущее право процесса нельзя выдавать за исходное предусловие capture.

Только adapter точного pinned record воспроизводит отказ в `os.symlink` внутри
whitelisted observation operation. Он проверяет исходные bytes/hash, manifest
identity, полный input и фиксированные source/destination; чужой record, путь,
повторный вызов и существующий destination отвергаются. Меняется только OS-вход
этого вызова: настоящий observer по-прежнему собирает exception и полный снимок
дерева, а прежние assertions сравнивают неизменённый frozen ответ целиком.
Production `os`, policy и остальные операции не подменяются.

Это **не** успешная проверка symlink containment. Отдельный unadapted host тест
создаёт настоящую ссылку при доступной привилегии, проверяет physical identity,
разрешение безопасной цели и отказ для внешней/защищённых целей без эффектов.
Если Windows возвращает 1314, тест подтверждает точный отказ и отсутствие ссылки,
явно записывая capability в JUnit; это не доказательство успешного создания.
Существующие обязательные security-тесты настоящих symlink и их skip-семантика
не меняются: strict full gate по-прежнему не принимает пропуски за успех.

## Уточнение history atomic-save: newline текстового OS-порта

Шесть фиксированных `history-017`…`history-022` наблюдают настоящую atomic-save
последовательность Windows: text stream записывает CRLF до fsync/replace. POSIX
default LF меняет наблюдаемые temporary bytes и их hashes, даже когда алгоритм
сохранения идентичен. Нельзя менять frozen bytes либо нормализовать результат.

Только adapter этих шести pinned record воспроизводит исходный newline на
`history_manager.os.fdopen` disposable journal. Проверяются manifest/source
provenance, полный неизменённый record/input, точный text-open контракт и identity
настоящего owned tempfile. Сам descriptor, UTF-8 encoding, JSON serialization,
fsync, replace, ошибки, cleanup и полный observer остаются настоящими. Global OS,
production defaults, исторические source proof и frozen ответы не меняются.

Отдельный unadapted host тест проверяет реальные LF/CRLF bytes, атомарную замену,
порядок fsync/replace, сохранность destination при отказе и отсутствие owned
temps. Существующая проверка настоящего open reader остаётся обязательной.
Adapter не переносит остальные Windows path/error/case предусловия history;
эта локальная проверка не означает полного native или release acceptance.

## Уточнение project security: case identity и legacy NUL-порт

Native Linux `47057931961` на `c760bf4` дал 85 failures/2705 PASS: прежний
metadata-only adapter не воспроизводил исходную identity у 27 inputs и Windows
поведение legacy `realpath` у одного NUL input. Это не separator-различия.
Их нельзя скрывать case-folding transport, новой нормализацией ошибок или правкой
frozen classification, capability, policy либо before/after снимков.

Для точных pinned security 025–048, 102, 110, 111 adapter материализует только
объявленные case aliases настоящими относительными symlink внутри disposable
проекта. На case-insensitive host проверяется уже существующая same-file identity.
Alias существует лишь во время единственного whitelisted read-only observation
call и удаляется в `finally` до after snapshot. Исходные targets/bytes и полный
снимок до/после обязаны совпадать; конфликты, отсутствующая цель, чужой input,
повторный вызов и не принадлежащий тесту sandbox отвергаются без перезаписи.
Последовательности `SRC/PUBLIC.GD` требуют отдельных доказанных aliases для
каталога и leaf; они не выводятся из полученного runtime ответа.

Только для точного security-101 NUL input module-local OS view воспроизводит
captured lexical `realpath` на единственном заранее известном NUL-аргументе.
Global OS и все остальные вызовы делегируются настоящему host. Classifier всё
ещё отвергает NUL до path resolution; read/write/reference остаются false,
никакой файл с NUL не открывается и не создаётся. Это вход legacy OS-порта,
а не превращение error result в ожидаемую строку.

Проверяются полные manifest/row/record pins и typed input. Настоящие policy/read
функции и полный frozen comparison остаются прежними; ADR-0109 по-прежнему
переносит только separators уже полученной metadata. Отдельные unadapted host
проверки снимают реальные path/physical-identity предусловия до вызова, сохраняют
отказ при отсутствующем имени и настоящую host NUL-семантику, raw reads/hashes,
policy решения и отсутствие эффектов. Assert этих probes выполняется вне
observer `attempt`, чтобы реальная причина не терялась за `seen == []`.
Все исходные security и host containment проверки обязательны на обеих ОС.
