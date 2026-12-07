# Поэтапное AI-рисование: план и приёмка

Статус: **в разработке**. Технические scoped-проверки ядра/MCP пройдены,
но качество самостоятельного создания персонажей пользователем не принято.
После прямого уточнения пользователя ручной цикл персонажей остановлен:
приоритет — общий инструмент, а не очередная инструкция артисту. Возобновлённые
G003-пробы проверяют рисунок через публичный инструмент, не отдельный offline PNG.
История экспериментов ниже сохранена. Остальные улучшения остаются
в [планах](future.md#графика-в-разработке-визуальный-цикл-и-локальные-правки).
Live-браузерная, full/release-приёмка не закрыты. 6 декабря 2026.
Владелец операций — существующий `graphics.editor`. Решение: ADR-0119.

## G014 — проверка пиксельной картины по референсу 128×64

**G011-A001-U01/U02:** пользователь выбрал G011-V001/B наиболее удачным из
показанных вариантов и назвал его неплохим. Это относительный художественный
выбор, не доказательство пользы неиспользованных move/expand и не полная приёмка.
Цикл стандартного 2D/Sonic/source-edit на этом остановлен; старые оценки, все
изображения, тесты, решения и rollback-архивы ниже сохранены без переписывания.
Анимация — следующее направление, её реализация здесь не начинается.

По отдельному **G014-U02** разрешена только поддержка горизонтального холста
**ширина 128, высота 64** и необходимого предпросмотра для самостоятельной
пиксельной картины по «Референс — Заросшее метро.jpg». Модель получает сам
референс и публичный инструмент, без родительской палитры, геометрии, пиксельного
рецепта, автотрейсинга, уменьшения исходной картинки или сборки меньших холстов.
Непрозрачный фон для картины допустим; настоящий результат остаётся 128×64.

Guide **1.10.0**: ширина 1..128, высота 1..64; portrait-расширение не добавлено.
Для прежних холстов до 64×64 адресуемая плитка остаётся до 32×32; только при
ширине 65..128 разрешена плитка до 64×64. Две такие плитки покрывают все 8192
позиции текущей версии; canvas-view не засчитывает невиданные позиции, изменение
сбрасывает свежесть. Старые discovery canvas=64/tile=32 сохранены как legacy
скаляры; добавлены canvas_width=128/canvas_height=64/wide_tile=64.
Согласие 32 команды/300 секунд, masks, atomicity, replay/WAL/Undo и PNG-edge 256
не расширены. Индексированный ответ может превысить прежние 30000 символов:
нужно читать меньшие плитки либо остановиться незавершённо, не обходить проверку.
Инварианты: [горизонтальный холст](security/graphics-wide-canvas.md).

Исходный baseline 659598a4: одинаковые 52 случая дали RED 25 ожидаемых отказов /
27 PASS, затем GREEN 52 PASS; complete scoped source quick 266 unit / 4 corpus /
185 selected, без errors/skips. Для совместной композиции на b3fc2926 собран
свежий Windows-кандидат: 867 production inputs, complete scoped quick
**266 unit / 4 corpus / 235 selected PASS**, без errors/skips. Отдельно прошли
реальные packaged-MCP 128×64 (26 вызовов, 8192 просмотренные позиции) и Godot:
автоматизированный `Window.push_input` для native consent, защита ручных углов,
патч через x63/64, exact PNG/NN/comparison, Apply/Undo/Redo r3/r4/r5.
Это автоматизированный ввод, не утверждение о ручном нажатии пользователя.

Первая native-фикстура не активировала кнопку синтетической мышью; следующая
ошибочно ожидала `Color.TRANSPARENT` (transparent white) вместо нулевых RGBA.
Обе неудачи сохранены. Исправлены только input/ожидание самой новой фикстуры;
точный whole-canvas oracle и все продуктовые ограничения не ослаблялись.

Windows-кандидат установлен с сохранением прежнего EXE. Именно установленный
файл повторно прошёл отдельные packaged и реальные Godot/native проверки
на новых временных проектах: 1 native case, без failures/errors/skips.
SHA256 установленного и проверенного EXE:
`ac1c90c6d8d00c2e7aaa145734f8fe67ef8a65cf92df83b59c3f9324d93ec37b`.

G014-A001: одна независимая картина **128×64**, технически завершена; r9. Graphics-команд 21/32, потреблено 21; возвращено PNG 10.
Один синтетический тестовый допуск 32 команды/300 секунд, без продления;
это не пользовательское нажатие native consent. Transcript, адресованные плитки
и реальные PNG проверены по точным RGBA; canvas-view не заменял current-revision
coverage. Результат отклонён в пробе, соединение закрыто; рабочий документ
остался пустым на r0. Нет offer/apply/export и родительской правки рисунка.
Визуальное наблюдение родителя: Узнаются затопленная станция, левая платформа со скамьёй, поезд справа, лестница и растительность. Сходство с референсом остаётся схематичным: объём поезда, глубина станции, световые лучи и отражения сильно упрощены. Это наблюдение, не пользовательское художественное одобрение.

Evidence, исходные/предложенные байты, неудачи, native-снимки, transcript,
feedback, закрытый manifest и rollback сохранены во внешнем
`sonic-lab-20261205/tool-improvement-G014/`. Технический статус не означает
full/Linux/release/native-complete или пользовательскую художественную приёмку.
Следующий шаг — оценка пользователем фактической картины; новых проб и анимации
без следующего решения здесь не запускается.

## G010 — G012: самостоятельная новая поза и проверяемые инструменты

По разрешению **G010-POSE-U02** проведены независимые варианты того же Sonic,
сидящего на качелях, без мороженого, на прозрачном **32×32**. Исходная иллюстрация
задавала внешность, удачный G006 — пиксельный стиль. Родитель не передавал палитру,
координаты, геометрию, прежний swing-рецепт и не исправлял пиксели. Это redraw
с пустого холста, **не** семантическая смена позы готового спрайта. G006 и все
предыдущие варианты, ошибки, точные PNG и постоянные feedback-ID сохранены.

| Вариант | Graphics-команды | Точные возвращённые PNG | Исход | move / expand в успешных операциях |
|---|---:|---:|---|---:|
| G010-A001 | 20/32 | 9 | технически завершён; r8 | 0 / 0 |
| G011-A001 | 30/32 | 14 | технически завершён; r12 | 0 / 0 |
| G012-A001 | 23/32 | 12 | технически завершён; r8 | 0 / 0 |

G010 узнаваем, но таз/ноги/сиденье скучены и напоминают присед. У G011 угловатая
голова, тяжёлая морда, жёсткие руки и сжатый сгиб ног; хорошее качество не принято.
G011 не использовал `silhouette_move`, поэтому его рисунок не доказывает пользу
этой операции. G012 также не использовал ни `silhouette_move`, ни
`silhouette_expand`: его результат не подтверждает художественную пользу D01/D03.
Оценка родителя G012: Соник и качели узнаваемы, V002 менее угловат, но круглая голова и тупые иглы теряют исходную внешность, руки жёсткие, таз и контакт с сиденьем сжаты; хорошее качество и улучшение относительно всех вариантов не приняты.
Художественный выбор остаётся за пользователем; независимые варианты не являются
равнобюджетным причинным доказательством пользы отдельной функции.

**Решения и версии:** G011-D01 — snapshot-перенос непрозрачных частных пикселей
в silhouette целым dx/dy, без clipping/resampling/коллизий и изменения исходных
слоёв; G011-D02 — фактические плоские `phase/revision`, без выдуманного `stage`;
G012-D03 — только в flats добавить пустые клетки частного контура и сразу отдать
их объявленному материалу, сохранив прежние пиксели и ownership. D03 отвечает
конкретному G011-A001-F03: поздний пропущенный участок потребовал семи команд
back/repair/review/reassign. Это устранение неудобства, не исправление доказанного
движкового бага и не обещание красивого рисунка. Действующий **исходный** guide
**1.9.0**; V001 был 1.8.0, архивный SVG 1.7.0 не переиспользован.

Полномочия, срок/лимит, permanent/local net masks, атомарность, revision/replay,
свежий preview, WAL и обычный Apply/Undo/Redo не обходятся. Не добавлены стирание
исходника, перенос готовых материалов, rigging, вращение или автоматическая поза.
Инварианты: [move](security/graphics-silhouette-move.md),
[expand](security/graphics-silhouette-expand.md).

**Фактические scoped-проверки:** V001 — 48 focused PASS, полный quick 217 unit /
4 corpus / 81 selected и отдельные packaged/native 2/2. V002 — 132 source PASS,
полный quick **254 unit / 4 corpus / 173 selected**, отдельные source-MCP,
packaged-MCP и native-consent **3/3**, без ошибок и пропусков. Реальные retained
native receipts, снимок и точные masks подтверждают добавление одной клетки,
защиту ручного красного исходника и Apply/Undo/Redo revision 2/3/4. V002 EXE:
`95711ba7b7003a9a556d6724d1c5bb915514835f31b91d8e877569d8f7dcf5ce`,
854 production inputs из committed `da51878e` плюс три точных Graphics override.

Исходные RED, ошибочные новые тестовые ожидания и отказы собственных setup/
application gates не переписаны. В V001 восстановлен точный diff с restart-oracle
`resumed` вместо ошибочного файлового `agent`; прежний артефакт сохранён. В V002
check16 завершил все тесты, но его postprocessing искал quick-fixtures, которые
штатный runner намеренно очищает; сбой сохранён отдельно, expand17 только
проверил неизменные отчёты и отдельные retained native receipts, без replay,
изменения тестов или заявления о сохранённых quick-снимках.

Полные originals/proposed bytes, diff, версии EXE, доказательства, feedback и
`DECISIONS.md` хранятся раздельно в G010/G011/G012 внешнего sonic-lab-20261205.
Откат — только собственные точные байты после проверки конфликтов; выборочная
комбинация решений требует нового diff, тестов и сборки, не reset чужой работы.
Сборки испытаны **внешне на временных проектах, не установлены**. Чужое Modeling
Git/index/install окно не перехвачено; установка/публикация требуют отдельной
координации. Здесь не объявляются художественная, installed-path, full/Linux/
release/native-complete приёмка. Рабочее искусство в пробах не применялось.

## 2D — дальнейшее улучшение качества и стилизация на 32×32

**G008-A001-U01 — оценка пользователя:** текущий 2D-инструмент уже неплох и
способен выдавать симпатичные результаты; самостоятельный Halo G008-A001,
хотя и слабее референса, похож на персонажа из стратегии. Это положительная
оценка полезности инструмента, а не полная художественная или релизная приёмка.
Удачный G006 Sonic и последующая неоднозначность рожка сохраняются без правок.

- **В план улучшений:** проверить отдельное общее правило для низкого разрешения:
  сначала узнаваемый силуэт, пропорции, крупные цветовые массы и читаемая поза,
  затем небольшое число характерных деталей. Не компенсировать слабую форму
  дополнительным шумом. Это гипотеза будущего guidance, не внедрённое правило,
  не новая операция и не доказательство улучшения качества.
- Отличать точность реалистичного референса от намеренной стилизации. По новому
  запросу пользователя G009-A001 отдельно проверяет, как субагент сам стилизует
  Chief из Halo с удачным G006 Sonic как **визуальным** ориентиром. Модель сама
  выбирает палитру, формы и пропорции; старый рецепт и координаты не передаются.
  Новая художественная задача не переписывает условия или результат G008.
- Оценивать узнаваемость персонажа, цельность стиля, читаемость оружия/позы и
  привлекательность на настоящем прозрачном **32×32**; увеличение только
  nearest-neighbor для просмотра. Успешный вызов инструмента не равен хорошему
  рисунку, одна попытка не доказывает предел размера или превосходство метода.
- Сейчас меняется только план. Production guide **1.6.0**, пиксельные операции,
  согласие, бюджеты и предпросмотр остаются прежними; SVG не возвращается.
  Общая 2D-доработка отложена до отдельной задачи и проверки результатов.

## Гипотеза для тестирования: SVG → сетка 32×32 → попиксельная правка

По запросу пользователя сохранить как **один из вариантов**, не как выбранную
архитектуру или утверждение, что SVG уже даёт лучший результат. Текущий G003-тест
рисования через публичный Graphics/MCP продолжается отдельно, без смены его условий.

- Модель описывает рисунок в SVG; результат преобразуется в прозрачную пиксельную
  сетку **32×32**, после чего слабые места можно исправлять отдельными пикселями.
- Сравнить с прямым рисованием текущим инструментом на одинаковых референсах и
  сопоставимом бюджете попыток; отдельно сохранить SVG, исходную сетку и результат
  попиксельной доработки с постоянными ID. Оценивать сходство, выражение, читаемость
  форм, потерю тонких деталей и трудоёмкость правок, а не только успешный импорт.
- Проверить правила растеризации, палитры и альфы: сглаживание или удачный большой
  SVG сами по себе не доказывают качественный pixel art на настоящем размере 32×32.
- Это пока **пункт будущего тестирования**, без SVG-импортера или новой API.
  Возможная реализация должна ограничивать недоверенный SVG, запрещать скрипты и
  внешние ресурсы и сохранять существующие согласие, предпросмотр и Undo.

Идея относится к 2D и записана в этом плане; `future.md` и `PROGRESS.md` данной
правкой не меняются. Новые изображения пользователя и его явная художественная
приёмка по-прежнему нужны независимо от выбранного способа.

## G007 — закрытый эксперимент SVG; удалён из пиксельного рисования

**Текущее решение — G007-A002-U02:** экспериментальный SVG-ввод удалён из
проекта по прямому запросу пользователя. Ниже — история проверенной внешней
реализации, а не действующая возможность `graphics_ai`. Основной инструмент
снова содержит только пиксельные операции; guide **1.6.0**. SVG-иконки
аддона не относятся к эксперименту и сохранены. Отдельный векторный инструмент
в будущем возможен, но не реализуется и не обещается этой правкой.

По прежнему согласию пользователя проверялся альтернативный способ ввода через тот же
`graphics_ai`, а не замена удачного G006-A001 или внешний converter. Предыдущий
раздел-гипотеза сохранён как историческая запись; реализация и фактические проверки
эксперимента описываются здесь. Общая положительная оценка G006-A001-U01 и
уточнения про читаемость/кривизну рожка сохраняются: новая версия не лучше лишь
потому, что она новее. Выбор одного или нескольких способов зависит от качества.

**G006-A001-U03 — последующее уточнение пользователя:** попытка показать рожок
сама по себе разумна: первый вариант чище, но рожок почти не читается; второй
проявляет предмет, но делает его кривым. Это спорный trade-off, не одобрение
кривизны и не требование механически откатить всякую новую деталь. Общая высокая
оценка персонажа сохраняется; будущая правка должна совмещать читаемость и форму.
Ни рисунок, ни sealed evidence этим уточнением не изменяются.

Архивный `op:svg` принимал source один раз в пустой silhouette. Удалённый
`python/formats/svg*.py` растеризовал fill-геометрию по центрам клеток без AA/новых
цветов. ViewBox совпадает с исходным холстом; художественная проба остаётся
прозрачной **32×32**, увеличение — inspection. Нет скриптов, DTD, ссылок, IO,
внешнего renderer, CSS, stroke или transform. Лимиты: 32768 UTF-8 байт, 256 узлов,
глубина 16, 128 фигур, 4096 развёрнутых точек, координаты ±256 и холст ≤64×64.
Поддержаны svg/g/path/rect/circle/ellipse/polygon, M/L/H/V/Q/C/Z и строчные команды,
nonzero/evenodd; Q/C имеют 16 шагов, эллипсы 64. Это не полный SVG или browser parity.

Один bounded inert seed хранит исходный текст/hash, RGBA, владельцев и тоны.
Flats/shading требуют явного `op:svg` без source и точного footprint/owner match;
нет автоматических переходов, preview credit или исправления геометрии сервером.
Все явные роли объявлены в plan.roles; синтаксис fill проверяется до наследования,
а эффективные заливки фигур принадлежат ramp своего материала. Details исправляются
обычными пикселями. Исходные слои, scope/recipient/expiry/budget, WAL/revision/receipt,
preview-before-advance/offer, сравнение G006, local/immutable guards и один Undo
сохранялись в эксперименте. Архивные guide **1.7.0**, проект ADR-0125 и
SVG security note теперь сохранены только вне проекта вместе с исходниками
эксперимента. Незакоммиченные SVG ADR/security files удалены вместе с функцией.
Production native/runtime/contracts и занятый чужой security-документ не менялись.

Проверки и сохранённые неуспехи:

- Первый RED имел harness error: чрезмерный pytest parameter ID превысил Windows
  environment limit, traceback раскрыл унаследованный секрет. Пользователь уведомлён
  о необходимости ротации. Только собственные новые log/XML санированы отдельным
  pre/post-hash proof; исходный failure account сохранён без значения секрета.
  Введены короткие parameter IDs и удаление secret-bearing environment names у
  новых дочерних проверок. Несанированные байты не восстанавливаются и не публикуются.
- Корректный RED: **46 cases / 36 expected failures / 0 errors/skips**. Первый
  expanded source **320 PASS** предшествовал независимому static review.
- Review выявил две реальные fail-closed ошибки: перекрытые неподдерживаемые
  container fill/неокрашенная undeclared role проходили проверку, а tokenizer
  молча нормализовал недопустимые запятые. Это нарушения rejection contract,
  не доказанное исполнение IO. Обе границы исправлены, malformed input не чинится
  молча. Допустимые compact sign/dot numbers сохранены.
- Review RED **57/8** и первый follow-up **332/2** сохранены с квалификацией:
  два public fixtures ошибочно пытались стирать прозрачным paint. Opacity rule
  не ослаблялся: fixtures используют настоящий clear, проверяют наличие comparison,
  inspection/receipts до snapshot и точный `graphics_svg_invalid` при позднем отказе.
  На отдельной immutable копии старого candidate01 исправленные fixtures дали
  **59 cases / ровно 9 ожидаемых regression failures / 0 errors/skips**; проверены
  точные имена failing cases, private/shared-owned inputs неизменны.
- Expanded source перед дополнительными failure notes: **333 PASS, 0 failures/errors/skips**, owned источники
  стабильны. Проверены точные pixels/owners/палитра/стадии/guard/replay/restart,
  нормальная пиксельная доработка и source child-MCP. UTF-8 exact/+1 byte fixture
  имеет валидные multibyte namespace prefixes, не конфундирован XML-ошибкой.
  Последний narrow static review не нашёл подтверждённых блокеров; это inspection,
  а не независимая аутентификация прогонов или художественная оценка.

Внешний candidate02: committed `4811cc73a5c088c697bd8cb6d641b763e4b5c3e7` плюс
ровно пять production overrides (`formats/svg.py`, `svg_path.py`, Graphics
`domain/svg.py`, `domain/workflow.py`, `skill.py`), без foreign dirty/untracked/
ignored source и секретов. SHA256
`120af313161e8012876978f60bdef666b36d8d4cf466035c59da3c973a709576`.
Он **не установлен**. Старый candidate01 до review corrections сохранён отдельно,
не используется для художественной пробы. Отдельные **10 packaged/native cases
PASS** проверили source protection, actual consent, SVG, pixel repair и один Undo/Redo
с точными пикселями; родитель открыл native screenshot. Первое complete verification
прервано внешним shell timeout; следующие два quick дали 186 unit / 4 corpus PASS
и 232 selected PASS / 1 native rendezvous failure после SVG apply. Порядок всех
233 cases и instrumented default-temp profile прошли лишь как диагностика.
Позднейший unmodified quick `svg-quick-snapshot-04` прошёл **186 unit / 4 corpus /
234 selected**, но последовавший `svg-native-04` имел **1 failure из 10**. Эта
пара прогонов осталась **FAIL**; неуспехи и исходные guards сохранены.

Secret-free notes локализовали Godot assertion к прежней probe.gd:43: проверка
native client revision сразу после refresh, хотя Python уже проверил saved apply.
Source inspection показывает возможный race: второй refresh при `_working` сразу
возвращается и не ждёт первого. Это не доказанная runtime-причина и не исправление
production poller. В самих notes reviewer нашёл отдельную ошибку: неограниченный
numeric capture мог скрыть исходное исключение. RED **61/1**, затем bounded 64KiB
tail/короткие ASCII captures/best-effort extraction и **335 source PASS**, без
errors/skips или утечки raw logs/paths. Этот fix не доказывает native stability.

Scope отдельно журналированно расширен с 15 до **16 paths**, только добавлением
чистой `tests/godot/graphics/ai_roundtrip.gd`; чужая `roundtrip.gd` не затрагивается.
Test-only eligibility barrier ждёт шесть подряд quiet frames по workspace,
workspace-client и MCP-client busy flags после Python rendezvous, затем оставляет
прежний explicit refresh. Polling включён; revision/layers/pixels/Undo/Redo oracles
и deadlines неизменны. Это не ожидание «пока результат станет правильным» и не
подтверждение автономной надёжности poller. После этой правки полный неизменённый
quick `svg-quick-snapshot-05` прошёл **186 unit / 4 corpus / 235 selected**,
phase=all, без ошибок/пропусков. Затем wrapper остановился на собственном разборе
счётчика: corpus detail начинается с «кейсов», а не числа. Исходный driver и
`verification-source04-intent.json` сохранены как **FAILED_OR_INCOMPLETE**;
`svg-native-05` остался **NOT_STARTED**, не получил подложенных результатов.

Отдельно журналированный recovery исправил только чтение фактических counts,
проверил отрицательные parser cases и запустил прежние точные десять случаев
на той же неизменной source04/candidate02. `svg-native-06`: **10 PASS, 0 errors/
failures/skips**; четыре actual-native consent/pixels/one-Undo/Redo receipts и
screenshot сохранены. Родитель открыл финальный SVG native screenshot: шесть
слоёв, manual red pixel и blue/repair pixels, revision4 после Redo. Отдельная
квитанция подтверждает applied revision2 / redo revision4 и repaired pixel.
Recovery verdict — **PASS_RECOVERED_SCOPED_QUICK_AND_TEN_PACKAGE_NATIVE**;
прежние неуспехи не переименованы. Все 16 owned paths, private inputs, candidate,
native helpers, retained evidence и установленный EXE неизменны во время checks.
Native inputs — committed candidate-base editor/helpers плюс явно owned
synchronization-only fixture, не dirty shared UI или installed path. Это
scoped development acceptance, не full/native-complete/Linux/release gate.

**G007-A001** сохранён как interrupted harness attempt: 0 approvals, 0 Graphics
commands, 0 artwork PNGs. Tools-list request остался без reply после внешнего
120-секундного timeout; rejection/close/outcome receipts отсутствуют, cleanup не
выдумывается. Следующая **G007-A002** — новый временный проект/identity, не resume,
retry или renewal A001; внешний timeout убран, product limits не увеличены.

**G007-A002** завершена и sealed: 192 manifest entries / 193 files; модель сама
выбрала SVG/палитру/геометрию и pixel repair через public Graphics. Один draft/approval,
25/32 Graphics commands, client interval до подтверждённого reject 279.973 s из 300;
не аутентифицированный server timing. SVG имеет 58 фигур, source вводился один раз,
flats/shading reuse — явно. Сохранены raw SVG, SVG-only и repaired transparent native32,
13 actual public PNGs, NN4 и comparison board. Оба рисунка имеют 468 opaque / 556
transparent pixels. Семь paint operations изменили восемь pixels в 50-cell hand/prop
mask, без изменения silhouette/alpha/owners/outside pixels по проверкам автора.
Reject/close один раз оставили blank revision0/one-layer source, без offer/apply/export.

Feedback **G007-A002-F01–F11** сохранён в отчёте автора. Узнаваемость есть, но голова,
выражение, руки и обувь упрощены; glove/readability gain мал, cone-tip pixels могут
выглядеть отделёнными. Автор не увидел общего художественного улучшения после repair.
Его субъективные higher-is-better art ratings не сравниваются с прежними шкалами.
Один preapproval envelope error и два post-close checker schema errors сохранены
отдельно от API failures; последние — structured claims, не отдельные raw failed-shell
receipts. После close избыточное чтение provenance intent показало
имена/hash старых evidence; по отчёту, сами старые файлы/геометрия не открывались.
Это раскрытая методическая оговорка, не утверждение о нулевом metadata exposure.

**G007-A002-U01 — художественная оценка пользователя:** «согласен , пока что SVG
очень проигрывает по качеству». В показанной пробе SVG уступает удачному прямому
пиксельному рисунку; оснований заменять основной способ нет. G006-A001 и его U01/U02
сохранены, новые SVG-версии остаются отдельными экспериментальными результатами.
Это не доказательство универсальной непригодности SVG или причинного сравнения
при равном бюджете. Новых SVG artistic trials и автоматической замены рисунка нет.

**G007-A002-U02 — уточнение и решение пользователя:** функция SVG сама по себе
может быть нормальной и требует доработки, но не нужна внутри пиксельного
рисования. Пользователь прямо разрешил удалить её из проекта; в будущем
она может стать отдельным способом векторного рисования. Это уточняет U01,
а не отменяет слабый результат показанной пробы и не объявляет SVG универсально
непригодным. Запрос и исходная цитата сохранены отдельной append-only записью.

**G007-A002-AUDIT01:** независимый offline audit завершён с квалификациями, без
blocker для узких saved-evidence claims. Родитель прочитал read-only seal branch
и выполнил только `verify-seal`: 20 sealed outputs плюс manifest и один subdirectory
неизменны; input-before/after/current совпали по 258 entries / 229 files. Внешний
SHA256 output manifest:
`7dd69a20e88504353e05c04e535c49e9724756a7b68f183b409a26cc4ea00dce`.
Независимая SVG-математика дала **0 raw pixel mismatches** для этой пробы; проверены
все 13 оригинальных MCP PNG, cached PNG и presentations, восемь changed pixels,
974 protected cells и blank revision0 после reject/close. Это точность исполнения
именно этого рисунка, не художественный выигрыш или общая SVG-conformance.

Audit qualifications сохранены отдельно от sealed trial: 733 nonredundant edges
плюс один zero-length closing edge дают заявленные 734; 107 edge/center incidences
делают правило границы существенным. Exact live prebatch snapshots r0/2/4/6 нет.
IA01-D01 уточняет client intervals до reject/close до 279.9727811000048 /
281.0472238000002 s; расхождение summary — примерно 5/12.5 microseconds, округление
279.973 s сохраняется, server timing не аутентифицирован. A001 файлы writable
ровно согласно их pins; отсутствующие cleanup receipts не выдумываются. Close
соединения не означает закрытие всей working session. Source/binary/execution
linkage, viewing/authorship/no-hidden-effects claims и opaque approval hash не
аутентифицированы. Шесть auditor-development errors сохранены отдельно, не как
API failures. Успешная artistic batch не тестирует refusal/replay/rollback.

**Parent integrity/provenance proof:** `PARENT_SAVED_EVIDENCE_PROOF_PASS`.
Зафиксированный `verify_a002.py` выполнил основной proof ровно один раз;
последующее read-only `validate_saved()` совпало с intent/proof. Проверены
31 record A001, 192 A002, 21 audit file, все 1363 прежних file/metadata pins,
reference/candidate/source/transport pins и сохранённые feedback IDs. Ни artwork,
ни sealed evidence не менялись; proof не аутентифицирует execution linkage,
server timing, отсутствие незаписанных эффектов или художественное качество.

**Удаление по U02:** все девять новых SVG-specific source/test/doc files
сняты с проекта после внешнего побайтового архива. Workflow/guide возвращены
точно к исходным пиксельным версиям, три version assertions снова **1.6.0**.
Сохранён только независимый test-fixture sync; новые отрицательные regression
cases проверяют отказ `op:svg`, отсутствие SVG в guide, атомарность, receipts,
restart и дальнейшие обычные pixel operations. Старые числа выше относятся
к удалённому эксперименту, не к итоговой версии без SVG. Его parent verifier
не переписан: до удаления `validate_saved()` прошёл; после него проверяются
сохранённый proof и архивные source pins, а не соответствие удалённым файлам.

**Итог G007:** SVG-only/repaired evidence и внешние candidate builds сохранены
как история, но в проекте SVG-реализации больше нет. Candidate02 не установлен;
успешный G006 и чужая 3D-работа защищены. Публикация ограничена четырьмя
оставшимися test/report paths, без production server или installed builds.
**Проверка удаления:** `withdrawal-source-08` — 279 PASS;
полный scoped `withdrawal-quick-08` — 178 unit / 4 corpus / 177 selected PASS;
`withdrawal-native-08` — все восемь обычных packaged/native cases PASS,
без skips/errors. Три native receipts и screenshots сохраняют consent,
ручной пиксель и один Undo/Redo. Все 839 production build inputs совпали
с внешним G006 candidate01: использован именно он, без новой сборки или
установки. RED5 перед удалением сохранил ровно три ожидаемых отказа тестов.
Новая отдельная withdrawal-proof сверяет архив всех 16 owned paths,
sealed A001/A002/audit и все 1363 прежних byte/metadata pins; старый
parent proof не переписан и не перезапущен для намеренно удалённых файлов.
Setup/import ошибки помощника и два отказавших preflight/patch gates
сохранены отдельно: они не объявлены product-test failures.
Технические результаты не дают
artistic/full/Linux/release/native-complete приёмку. Следующий
полезный художественный тест — другой персонаж по новому явному референсу; затем,
отдельным опытом, — новая поза того же персонажа по описанию. Это рекомендация,
а не уже выполненные тесты или обещание сходства.

## G006 — сравнение последнего batch и ограниченная локальная правка

Продолжение у общего владельца `graphics.editor`, по согласию пользователя:
видеть aligned «до / после / изменённые RGBA / изменённые владельцы» и ограничивать
один correction batch выбранными клетками. Это не новая инструкция отдельной
модели и не автоматическая художественная оценка. Холст остаётся прозрачным
**32×32**; увеличение и четыре панели — только inspection, не новый artwork size.

После успешного `draft_batch` хранится ровно один detached baseline: предыдущие
rendered RGBA, owners, размеры, phase и пара revisions. Следующий успешный batch
его заменяет; failure/read/replay сохраняют, advance/back/reject очищают. В stage
checkpoints нет цепочки baseline. Обычный summary сообщает `comparison_pair`,
а opt-in `draft_preview.query.compare_to_revision` принимает только точную
предыдущую revision текущей пары, не произвольную историю. Нет пары —
`unavailable`, чужая baseline revision — `stale_plan`, без тихого fallback.

Единый `comparison_2x2` PNG: сверху before/after, снизу magenta RGBA-change и
cyan owner-change. Все панели source-aligned; canonical runs/counts относятся ко
всему холсту, shown counts — к показанной области. Metadata явно отличают source
rectangle от presentation rectangles. Checkerboard source-anchored, увеличение
точное nearest-neighbor, общая сторона ≤256: native32 позволяет inspection4×.
`view:canvas` не засчитывает просмотр неадресованных tiles. Обычный preview без
новой опции сохраняется; same-color transfer виден в owner mask, не в RGBA mask.

Необязательный `draft_batch.query={"editable_runs":[[y,x0,x1],...]}` принимает
1–256 inclusive in-bounds runs. Проверяется **net** итог всего batch: вне
объединения должны сохраниться rendered RGBA, каждый из пяти приватных drawing
layers и material owners, даже при невидимой правке. Это дополнительное
ограничение одного batch, не новая persistent authority и не замена immutable
`plan.edit`, source protection, recipient scope, consent budget/expiry,
preview/offer или одного Undo. Без query прежнее поведение сохранено.
`local_edit_escaped` возвращает bounded count/exclusive bounds/sample≤16,
truncation/atomic flags и сохранённую revision; отказ не записывает draft,
receipts, inspection, comparison или working artwork. Recovery — исправленный
запрос с новым ID, без renewal/автоматического расширения выделения. Guide
**1.6.0** описывает lifecycle, поля и различие visible/owner changes;
[отдельный инвариант](security/graphics-revision-comparison.md) не меняет занятый
3D security-документ. Общая tool schema/transport/native/runtime не расширяются.

RED сохранён: **33 случая, 21 ожидаемый failure**, 0 errors/skips. Первый
расширенный прогон: 268 случаев/3 failures. Независимый static review подтвердил
реальный P1: details clipping подменял local mask всей silhouette и нарушал
omission compatibility. Переменные разделены, исходная hidden-layer регрессия
не ослаблена; добавлены durable failure/legacy omission, pixel-exact checkerboard,
lifecycle и partial-tile checks. Два старых exact discovery assertions обновлены
после журналированного расширения scope с 14 до 15 paths. Повторный static review
не нашёл подтверждённых блокеров; это inspection, не независимый запуск тестов.
Итоговый расширенный source suite: **274 PASS, 0 failures/errors/skips**, исходники
стабильны. Source-only набор не подменяет отдельную packaged/native приёмку.

Внешний candidate01: committed `104231df255fb7f8e0ff59764ed9a7b9eb978757` плюс
ровно шесть production overrides (`ai.py`, `ai_fields.py`, `ai_preview.py`,
`domain/comparison.py`, `domain/workflow.py`, `skill.py`), без foreign dirty/
untracked/ignored production и локальных секретов. SHA256
`a50843aab8e0136f4c5ca8022d7d7d70af557b63cd96e5eac6760f9c73c96631`.
Кандидат **не установлен**. Первый complete scoped quick в приватной immutable
detached-копии: **175 unit / 4 corpus / 172 selected PASS**, `phase=all`, все
guards/source-stability сохранены, четыре limits warnings, `native_complete=false`.
Отдельно **8 exact packaged/native PASS**, EXE, tests, editor/helper inputs и
проверенная копия неизменны. Проверены public MCP comparison/local refusal/recovery,
transported panel pixels, consent/protected source/один Undo/Redo в настоящем Godot.
Однако внешний wrapper сохранил **FAIL shared-owned matching**: родитель дописал
только эту новую report-секцию в shared plan во время прогона. Это не сбой продукта
или source-stability внутри проверенной копии, но exact shared-byte guard не
обойдён: первый run/copy сохраняются. Свежий повтор `verification-source02` с
frozen 15 paths завершён **PASS**: complete quick **175 unit / 4 corpus /
172 selected**, восемь packaged/native cases, 0 failures/errors/skips; private
inputs и shared-owned bytes неизменны. Исходные guards не ослаблялись; четыре
limits warnings сохранены, `native_complete=false`. Родитель открыл все три
native screenshots повторного прогона; это не художественные изображения.
Новых веток, shared index/install или остановки чужих workers нет. Technical
scope — committed candidate base плюс owned overlays, не приёмка dirty 3D
checkout; native editor/helpers берутся из точной приватной копии, не current
dirty UI и не installed path.

Новая diagnostic reference-проба **G006-A001** завершена и запечатана отдельно:
один draft и synthetic approval, обычные 300с/32 команды. Использованы точные
исторические ORIGINAL/STYLE, не новая картинка пользователя и не прежний рецепт
рисунка. Независимый артист получил только публичный инструмент/guide и
изображения, подготовил собственную геометрию до approval, проверял
silhouette/proportions/pose до деталей и выполнил одну локальную коррекцию.
По закрытому отчёту: **22 успешные graphics-команды**, 0 API refusals/transport
failures; четыре batches содержат 59 drawing operations. Из 22 команд 12 —
previews, остальные: create 1, batch 4, advance 4, reject 1. Approval→rejection
занял **221.1754732 с** по консервативному client envelope, не независимо
засвидетельствованному server clock; осталось 10 команд. Ни expiry, ни command
budget завершение не блокировали. Draft отклонён, bridge закрыт; рабочий источник
остался прозрачным, revision 0/один слой. Apply/export/offer/renewal не было.

Baseline r6 → correction r7 → ready r8. Шесть выбранных клеток совпали с шестью
RGBA changes; остальные **1018** rendered pixels сохранились, silhouette/alpha
не изменились: 481 opaque/543 transparent. Board сообщает 0 owner changes.
Native32 PNG и NN4 — точные копии публичных response bytes; board 64×64/256×256
не выдаётся за размер artwork. Tester сохранил 78 успешных offline checks,
описание предтранспортной ошибки quoting **C01** и точный post-close traceback
отсутствующего Pillow **C02**. Отдельного raw failed-invocation log для C01 нет;
её shell execution/timing независимо не засвидетельствованы. Последующий
stdlib-checker не стирает неудачный запуск. Это client/checker ошибки, не отказы
рисующего API. Проба не измеряла product error recovery.

Постоянная обратная связь, **G006-A001-F01–F06**:

| ID | Наблюдение |
|---|---|
| **F01** | Публичное discovery работало, но потребовало нескольких guide-секций и разбора resource/schema до approval. |
| **F02** | Шестиклеточный guard точно ограничил правку; выбор художественно полезных клеток остался задачей артиста. |
| **F03** | Aligned board упростил оценку локального компромисса. Latest-pair нужно получить до advance; маска изменений не измеряет likeness. |
| **F04** | Сохранились блочные голова/иглы, тяжёлые контуры, неясные руки/рожок, упрощённые глаза/мимика и прямоугольные обувь/манжеты. |
| **F05** | Основная нагрузка — ручная геометрия, перекрытия и material coverage; точные низкоуровневые операции не исправили композицию. |
| **F06** | C01/C02 сохранены отдельно; повторного approval или drawing retry для них не понадобилось. |

Все subjective ratings этой пробы — **effort**, 1 легче/5 труднее: discovery
2/5, local controls 2/5, client-only recovery 3/5, общий mental effort 4/5.
Это не прежняя шкала «больше = лучше» и не сравнительное измерение. Родитель
открыл ORIGINAL, final native32, оба NN4 sprite и comparison board. Его визуальная
оценка согласуется с ограниченным выводом артиста: рожок чуть заметнее, стык
перчатки хуже; убедительного улучшения всего персонажа именно **от этой
шестиклеточной коррекции** нет. Это оценка before/after, не отрицание ценности
самого исходного результата. Исходная независимая проба сама по себе не
объявляла artistic/user acceptance, equal-budget causal superiority или
статистический выигрыш.

**G006-A001-U01 — последующая положительная оценка пользователя.** На показанную
пару before/after пользователь ответил: «если это результат который умеет делать
нейросеть через наш агент , то выглядит уже очень достойно !». Подтверждено, что
показан результат отдельной модели через публичные drawing tools агента: модель
составила геометрию/команды по референсам, не загрузила готовый спрайт. Это
положительная общая оценка именно показанного G006-A001; не следует заменять её
более строгим мнением тестера или распространять на прежние непринятые работы,
любой новый референс либо точное сходство с оригиналом. Исторические false
artistic-acceptance flags описывают состояние закрытой synthetic-пробы до этого
отзыва и не переписываются задним числом. Следующие правки должны сохранять
одобренный характер результата и проверяться по before/after, а не начинать
бесконтрольную перерисовку.

**G006-A001-U02 — уточнение пользователя о рожке.** После U01 пользователь
уточнил: «на первом варианте , рожок выглядит лучше , а на втором он уже кривой».
Предпочтение относится к первому/левому рожку; второй/правый не принят как его
улучшение. Для дальнейших правок форма первого рожка — опорная: её нужно
сохранять, а не заменять более заметным, но кривым вариантом. Общая положительная
оценка персонажа U01 сохраняется и не означает одобрения каждой последующей
коррекции. Оценка тестера «рожок чуть заметнее» выше остаётся историческим
субъективным наблюдением, не пользовательской приёмкой этой правки. Точное
изменение шести клеток доказывает локальность исполнения, не художественное
улучшение. Закрытые изображения, отчёт, audit и proofs не переписываются;
этот отзыв не означает, что рисунок уже возвращён к первому варианту или перерисован.

Независимый offline saved-evidence audit завершён: **857 checks PASS, 0 failed**
(844 основных + 13 supplement), без повторного trial/API/approval и без запуска
tester/product кода. Он сопоставил все 32 requests, 22 graphics successes,
12 точных MCP image payloads, восстановил RGBA/owners из публичных операций,
проверил шесть изменений/1018 неизменных пикселей, board/NN4/crops и blank r0
после rejection/close. Сохранены все **292** файла A001 с manifest и directory
inventory, отдельно ошибки аудитора IA01/IA02. Исправления **G006-A001-AUDIT01**:
baseline содержит **20** RGBA colors, final **22**; неизменны alpha/silhouette,
а не число цветов. C01 подтверждена заметкой, не отдельным raw shell log.
Точного private r6 snapshot нет: saved r5/r7/r8 corroborate locality, но не
доказывают enforcement на непроверенных failure paths; для этого отдельные
regression/package/native tests. Offline evidence не аутентифицирует binary/
source/transcript linkage, исходное время просмотра, shell execution или
server clock. Opaque approval source hash не приравнивается к PNG/raw-RGBA.
Audit seal `OUTPUT-MANIFEST.json` фиксирует 13 остальных outputs, SHA256
`53e105d698d78ca201dd820bd33dd093075cb6d7591fad5849b966995f147c2b`;
родитель прочитал verifier и успешно запустил только read-only `verify-seal`.

Материалы: `Temp/opencode/sonic-lab-20261205/tool-improvement-G006/` — setup intent,
RED/неуспешный GREEN/исправленный source, static review, candidate и текущие
проверки, закрытая проба A001 с manifest на **291** файл (сам manifest исключён),
точные PNG и сохранённые client/checker errors. Родительский read-only provenance
preflight подтвердил все 291 records, candidate/transport/reference pins и
сохранность **1045** прежних evidence files: SHA256, size, mtime, mode и Windows
attributes. Access times не восстанавливались. Reviewed audit seal и parent
saved-evidence gate — **PASS**: сопоставлены также все 313 audit-input inventory
entries (295 files/18 directories), 14 audit files и неизменный proof.
`A001-parent-intent.json` записан до `A001-parent-proof.json`; read-only
`validate_saved()` сверяет frozen verifier и повторную проверку. Это технический
provenance/preservation proof, отдельно от художественного отзыва U01.
Постоянные прежние IDs/feedback и пользовательские положительные оценки деталей не
переписываются. PROGRESS/future/modeling/compiler/runtime/native/contracts,
чужие документы/fixtures и installed EXE не меняются. Положительный U01 относится
к показанному artwork, но общее качество на новых изображениях,
native-complete/full/Linux/release не закрыты; SVG выше остаётся не
реализованным сравнительным опытом. Новые референсы требуют собственной
пользовательской художественной оценки, не отменяя уже полученную U01.

## G005 — выбранный перенос материала и атомарное восстановление

Продолжение G004 у общего владельца `graphics.editor`, доступное любой
подключённой модели. Постоянный ID новой bounded-пробы — **G005-U001**;
это самостоятельная небольшая иконка, не новый принятый персонаж и не замена
прежним №077/079/112, G003-A001/A002/R001 или их обратной связи.
Полная donor-first замена масок остаётся рабочей альтернативой; раньше
невозможность такой коррекции не утверждалась.

Во flats добавлена операция внутри прежнего `draft_batch.operations`:

```json
{"op":"region_transfer","from_role":"a","to_role":"b","runs":[[1,1,1]]}
```

Runs — inclusive `[y,x0,x1]`. Две различные роли должны быть объявлены и уже
назначены; каждый выбранный пиксель обязан принадлежать донору. Меняется только
владение выбранных клеток, без повторной подачи полных masks, `back`, изменения
silhouette, исходных слоёв или нарушения замороженных RGBA-пикселей. Полный перенос
может оставить **назначенную пустую** маску; она сохраняется и снова принимает
перенос, в отличие от неназначенной роли. Прежний `region(runs:[])` всё ещё
отказан. Не добавлены source eraser, автоповтор, продление consent, новый
получатель, file/network IO или обход preview/offer/одного Undo.

Пакет с transfer сообщает `last_effect.region_changed_pixels`: уникальные
**net** изменения владельца за весь batch, включая прежние full replacements
в том же пакете. Передача туда-обратно даёт 0; между одинаковыми RGBA может
измениться владелец без визуальной разницы. Это не художественная оценка.
`region_overlap` и `region_transfer_source_mismatch` возвращают bounded count,
exclusive bounds и до 16 row-major `[x,y]` samples с truncation/atomic flags.
Dispatcher указывает неизменённую **сохранённую** revision и `draft_unchanged`,
а не состояние после ранней операции отклонённого batch. Recovery — fresh
opt-in readback, исправление выделения, новый request ID на сохранённой revision;
не repaint всего draft, renewal или автоматическое расширение маски. Guide
**1.5.0** описывает эти правила и точный пример. Отдельный
[инвариант переноса](security/graphics-region-transfer.md) и security-тесты
фиксируют прежние границы полномочий, не редактируя занятый 3D документ.

RED сохранён: 33 случая, **11 ожидаемых failures**, 0 errors/skips. Первый
расширенный GREEN — 230 PASS; после замечаний независимого read-only static
review добавлены mixed legacy/transfer net2/net0, persisted-empty refill,
повтор одного донора и поздний overlap, saved-state/replay и настоящий child MCP.
Подтверждённого correctness/security блокера review не нашёл. Итоговый source:
**235 PASS, 0 failures/errors/skips**, исходники стабильны. Это source-only набор,
не успех за счёт пропуска обязательной native-проверки.

Внешний candidate01: committed `f7694d9509cf8ea2c3d1881ab10e8b9f7e9c8743`
плюс ровно три production overrides (`ai.py`, `domain/workflow.py`, `skill.py`),
без dirty/untracked/ignored foreign production и локальных секретов. SHA256
`4360a06466cae796c627e53edd129d89c85e5bdb00248de6569751c833b5a7e4`.
Кандидат **не установлен** поверх параллельной combined 3D сборки. Отдельный
exact packaged/native набор: **6 PASS, 0 failures/skips**, EXE и тесты неизменны.
Проверены публичный MCP transfer/late refusal/recovery, прежние readback и
защищённая правка; две реальные Godot fixtures подтверждают native consent,
manual-source preservation и один Undo/Redo. Новый native случай делает
selected transfer, поздний wrong-owner отказ и protected-pixel отказ до offer.
Родитель просмотрел оба нативных снимка экрана. Этот отдельный native run использует
редакторские файлы текущего checkout в изолированном проекте и pinned внешний
EXE — не sanitized editor snapshot и не аттестация установленного пути.

Первый полный scoped quick сохранён **FAIL source-stability**: все guards,
149 unit / 4 corpus / 131 selected прошли без skips, но общий checkout менялся
во время проверки. Точный виновник не приписывается 3D; guard не ослаблен.
Повтор вынесен в приватную detached Git-копию committed candidate base плюс
девять собственных overlays, без новой ветки, регистрации worktree, shared
index, installed EXE или остановки чужих workers. Первая настройка этой копии
остановилась **до quick**: Windows CR в alternates стал частью Git object path.
6940 файлов неуспешной копии/журналы сохранены; исправлен только драйвер для
новой копии с LF. Повторный полный scoped quick (`phase=all`): **149 unit /
4 corpus / 131 selected PASS**, без ошибок/пропусков, все общие guards и
source-stability сохранены; limits — четыре warnings, `native_complete=false`.
Входы приватной копии и общие собственные код/тесты неизменны. Этот результат
относится к candidate-base-plus-owned snapshot, не к приёмке dirty 3D checkout;
финальный текст этого отчёта дописан после проверки, production/tests не менялись.

Независимый packaged black-box **G005-U001 завершён** в одном approval/draft,
native прозрачные **32×32**, inspection-only enlargement 4×. Три назначенные
роли: две teal с одинаковыми RGBA и одна amber; silhouette 262 opaque/762
transparent. Один selected run передал двух владельцев без изменения actual
PNG. Намеренный wrong-owner отказ после ранней валидной операции сохранил
revision4, все masks и все 1024 RGBA. Recovery под новым ID дал revision5:
три изменения владельца и ровно два видимых teal→amber пикселя. Все 257
невыбранных владельцев и остальные 1022 RGBA при recovery сохранены. Draft
штатно rejected/closed, working source остался blank revision0/один слой.

22 Graphics submissions: 21 успех и один намеренный отказ, **0 неожиданных API
ошибок**. Четыре skill-вызова до consent; approval-send→close envelope
97,936785 с при прежних 300 с/32 командах, без renewal. Тестировщик открыл все
восемь actual PNG; manifest закрывает 177 файлов плюс сам manifest. Три собственные
ошибки тестировщика сохранены отдельно: пропуск CLI-аргумента до approval,
parser после уже успешного close и неверное предположение о source hash
в дополнительном checker. Повторения эффекта или рисунка для их ремонта нет;
opaque approval hash не объявлен равным ни raw RGBA, ни PNG hash.

Отдельный независимый **offline saved-evidence audit завершён**: из публичных
requests/replies заново восстановлены owners/RGBA, проверены байты всех восьми
PNG и три точных 4× nearest-neighbor увеличения, durable receipts и persisted
source. Блокера этих bounded transfer/refusal/recovery claims не найдено.
Сверены 177 файлов плюс manifest до/после; outputs аудитора отдельно закрыты
`independent-audit01/OUTPUT-MANIFEST.json` (10 файлов плюс сам manifest).
Поправка **G005-U001-AUDIT01**: `U001/TRANSCRIPT.md` ошибочно называет событие 13
«initial-context image»; в фактическом transcript это synthetic approval marker,
изображения там нет. Закрытый индекс не переписан, ошибка сохранена и отмечена
здесь и в audit report. Измеренные masks/PNG и восстановление она не меняет.
Ошибки schema-assumption/декодирования самого аудитора также сохранены отдельно,
не превращены в API defects. Parent proof повторно сверяет candidate/source и
transport pins, текущий seal и прежние артефакты; согласованность локальных pins
не объявляется криптографической аутентификацией binary→transcript. Аудит
не устанавливает encoding opaque source hash, исходные shell totals или порядок
человеческого просмотра и не заменяет отдельный live/native run выше.

Оценки одного тестировщика: discovery **3/5**, local edit **5/5**, recovery
**5/5**, effort **3/5** (меньше лучше). Это bounded опыт, не статистическое
доказательство превосходства над G004. Постоянные **G005-U001-F01–F06** находятся
в `U001/REPORT.md`: положительные selected transfer/diagnostics, оставшаяся
prose-heavy nested-schema discovery, необходимость различать last successful
effect и отказ, неочевидная сериализация source hash, ошибки тестового клиента.
Последние три темы — кандидаты следующего улучшения, не найденная порча данных
или разрешение менять контракт без нового regression/fix/retest.

Материалы: `Temp/opencode/sonic-lab-20261205/tool-improvement-G005/` — RED/GREEN,
candidate provenance, quick/native journals, `U001`, `independent-audit01` и
`U001-parent-proof.json`. Повторная read-only сверка прежних G004/U001 (250 файлов) и G003
A001/A002/R001 (599 файлов) подтвердила прежние SHA256/size/mtime/mode/attributes;
atime только диагностический, не восстанавливался.
Никакие PROGRESS/future/modeling/compiler/runtime/native/чужие документы,
установленные сборки или ветки этой серией не меняются. Не закрыты art quality,
native-complete/full/Linux/release; SVG выше остаётся будущим сравнительным
опытом. Для художественного результата нужны новые изображения пользователя
и его явная приёмка, а не успешные маски или высокий usability score.

## G004 — точные маски для локальной коррекции, без угадывания по цвету

Продолжение фактической коррекции через общий инструмент, не новая инструкция
конкретному артисту. Закрытый black-box R001 подтвердил: существующий `region`
уже заменяет **всю маску одного role** в текущем flats stage. Донор сначала
сужается, получатель затем расширяется в одном batch; back и повторная подача
шести остальных ролей не нужны. Ровно `(5,4)` изменён, остальные 1023 RGBA
сохранены. Обратный порядок и `runs:[]` отказаны. Родитель независимо проверил
158 файлов/157 manifest entries и 81 920 preview pixels; форматирование JSON-копий
не требовало байтового равенства, ошибочное требование собственного checker
исправлено с сохранением остановленной версии. Поздний отказ после успешной
первой операции R001 не проверял — это отдельная новая source-регрессия G004.

Проблема для дальнейшей правки: summary содержал площади ролей, но не их точные
координаты. Особенно нельзя восстановить владельцев из PNG, если соседние роли
используют одинаковый цвет. У обычного `draft_read` реализовано необязательное
поле `query` следующего вида:

```json
{"include_region_runs":true}
```

Остальные поля запроса — настоящий identity/draft из approval/resource и свежий
request_id; discovery показывает их полный список. Ответ добавляет `region_runs`
с canonical inclusive `[y,x0,x1]` по уже назначенным
ролям и `region_runs_revision`, равную revision ответа. Геометрия берётся из
приватных масок, не из цветов. Для валидного canvas до 64×64 суммарно не более
4096 runs. Без query или при false **оба поля отсутствуют**. Запрос доступен
только прежнему одобренному получателю того же draft; scope проверяется до
возврата cached receipt. Старый request ID возвращает старую revision, новый
нужен для текущей маски; смена query под прежним ID — conflict, не новый доступ.

Это расширение readback у `graphics.editor`, а не новый write primitive,
автоматический перенос/удаление role или стирание source. Чистый domain строит
detached runs; MCP/browser/API используют того же владельца. Guide **1.4.0**
доступна любой подключённой модели: connected `paint.points`, полная замена
маски, donor-first ordering, отказ пустых runs и последствия back описаны явно.
Состав данных и получатель ограничены opt-in текущего draft; нового provider,
телеметрии, файлового доступа или постоянных художественных предпочтений нет.

RED: 22 случая, 21 ожидаемый отказ/один успех. Source GREEN после исправления
пропущенной прежней формулировки review-guide: 192 PASS. Независимый static review
не нашёл подтверждённого блокера; его предложения закрыты populated-mask cached
recipient-replacement проверкой и четырьмя request-query conflict cases.
Итоговый расширенный source suite: **197 PASS**, без ошибок/пропусков. Это не
заменяет packaged/native или художественную проверку.

Внешний candidate01 — committed `b9a6359d` плюс ровно четыре собственных Graphics
overrides (`ai.py`, `ai_fields.py`, `domain/workflow.py`, `skill.py`), без foreign
dirty/untracked/ignored production. SHA256
`16a87f6407e08e17ae8fc2b4d70e5b0a3396ff839f2c986551cd09e77fc6e0c2`.
Полный scoped quick (`phase=all`): **118 unit / 4 corpus / 91 selected PASS**,
guards/source-stability PASS, без ошибок/пропусков; limits — четыре warnings,
`native_complete=false`. Отдельно **4 packaged PASS**: role-readback, command
feedback, защищённая правка и MCP/Godot consent/Undo/Redo. Родитель открыл native
screenshot и сверил JSON manual-preserved/native-consent/one-undo. Это временная
synthetic fixture, не пользовательская художественная приёмка.

Независимый packaged usability **U001 завершён**: один новый draft/approval,
19/32 Graphics-команд (один намеренный overlap refusal), client envelope
approval→reject 113,540761 с/300 с, без renew. Actual readback позволил изменить
владельца `(9,11)` между одинаковыми cyan без изменения RGBA, затем `(11,20)`
amber→magenta с ровно одной видимой заменой. При каждой правке шесть непереданных
ролей и все 744 protected клетки сохранены; остальные 1023 RGBA неизменны.
Fresh read подтвердил атомарность receiver-first отказа, donor-first прошёл.
Родитель независимо воспроизвёл transcript/masks и шесть actual previews:
**36 864 pixel comparisons**, 249 manifest entries плюс manifest = 250 файлов.
Реальные NN before/after открыты. Private revision5 сохранён до reject; source
working после штатного reject/close blank revision0, а не потерянный private draft.

Субъективные оценки одного тестера, пятибалльная шкала: start **3/5**, local
**4/5**, recovery **3/5**, effort **3/5** (для effort меньше лучше). Полные пары
replacement masks и donor-first ordering всё ещё требуют ручного учёта; overlap
error имеет пустой hint/без revision. Это зафиксированные следующие UX-кандидаты,
не готовый transfer primitive и не подтверждение улучшения целого рисунка.
Четыре собственные ошибки тестера сохранены отдельно от продуктового refusal,
включая неверное предположение равенства context hash и PNG file hash: такой
эквивалентности не заявляется, art/native acceptance из неё не выводится.
A001/A002/R001 (599 файлов) сохранены; atime диагностический.
Материалы: `Temp/opencode/sonic-lab-20261205/tool-improvement-G004/`.
G004 не устанавливает EXE поверх более нового combined build, не меняет
PROGRESS/future/modeling/runtime/native и не закрывает art/full/Linux/release.
Следующая проверка качества должна быть новым рисунком через инструмент, а не
объявлением этих mask-тестов успешным рисунком; новые user images и его явная
художественная приёмка по-прежнему обязательны.

## G003 — качество native32 через публичный инструмент и обратная связь команд

По запросу пользователя проверяется именно создание целого персонажа **32×32**,
а не только удобство one-pixel correction. A001 выполнен независимым артистом
через публичный packaged MCP на замороженной внешней копии combined EXE
`11adf05a4b83f4b2100148c6e4126c347151dcc7bef5ff162052e21bd0f92d96`.
Это отдельный временный проект с одним synthetic approval, не пользовательское
native UI-согласие. Старые №077/079/112 — сравнительные данные, не принятые целые
персонажи; ORIGINAL задаёт геометрию/выражение, STYLE только визуальный ориентир.

**A001: техническое выполнение есть, художественная цель не достигнута.**
135,381 секунды от approval-send до offer в прежних 300 секундах; 23 AI-вызова,
22 успеха и один отказ preview, дополнительно четыре skill-вызова. Один offer
успешно применён; это не художественная приёмка. Артист действительно открыл
11 возвращённых stage PNG и итоговый native PNG. Родитель отдельно открыл итог,
NN8, actual ORIGINAL и №079: жёсткая стенка головы/шапкообразная макушка, плоские
глаза/морда, частично сливающийся с переносицей нос, блочный хват, почти вертикальный
конус и сапогообразная обувь остаются. Эти формы главным образом заданы самим
артистом; отсутствующая возможность кривых или художественное превосходство
инструмента этим опытом не доказаны.

Родитель независимо, без artist generators/MCP replay, восстановил silhouette,
восемь непересекающихся material regions, shading/details, шесть слоёв документа
и 11 preview, включая indices/mask/NN/checkerboard: **339 840 pixel comparisons**.
Проверены 189 файлов, 188 manifest entries и шесть замороженных inputs; stable
fields сохранены, только access time диагностический. Итог: 470 opaque/554
transparent, 23 цвета, binary alpha/нулевой exterior RGBA, bounds `[5,1,27,31]`.
PNG SHA256 `1ad070be39bb1af0507d135fb0d6787ab18074061819af3dd7d99569fd14dee2`.
Ошибка родительского checker при разрешении относительных saved_images остановила
первую попытку до proof; исправлен только resolver под experiment01, история сохранена.
После успешного close локальный driver ошибся с `KeyError:'result'`; это не сбой
продуктового close и не основание повторить рисунок/approval. Transient history,
native UI/Undo/export и художественная приёмка не подтверждаются этим replay.

A001 заранее заморозил всю геометрию и продолжил после замеченных плохих ранних
форм. Отдельный **A002 adaptive trial завершён**, но превосходство целого рисунка
над A001 не установлено. На том же внешнем EXE: один draft/approval, прежние
32 команды/300 секунд, две реальные view → correct → inspect коррекции. Silhouette
изменён на 8 пикселей; после просмотра flats использован back с повторной подачей
восьми masks, видимая разница прежних/исправленных flats — 12 пикселей. Это не три
независимых immutable рисунка. 30 AI-попыток: 29 успехов и один корректный отказ
overlong request ID; четыре skill-вызова. Approval-send → offer-return — 257,116 с;
лимит не продлевался. Открыты все 14 stage PNG и итоговый native PNG.

Родитель отдельно открыл итог/NN8/ORIGINAL/A001: менее полосатый лоб, локально более
открытые белки и широкий конус — смешанные частные изменения, не общий успех.
Жёсткая макушка/стенка головы, квадратные глаза, плоская морда, слабый нос/выражение,
вертикальный блочный хват и плоская обувь остаются. Художественная цель **не достигнута**.
Независимый replay без artist generators/MCP восстановил шесть drawing batches,
back/advance, слои и все 14 preview: **471 936 pixel comparisons**, 252 файла,
251 manifest entries. Итог: 445 opaque/579 transparent, 22 цвета, binary alpha,
нулевой exterior RGBA, bounds `[5,1,27,31]`. PNG SHA256
`b4f1ca4b0d0d9c20e4ea0e6692d901aae1efbe6a48b18a72b1d4253ab04c8b9d`.

Parent checker сначала ошибочно трактовал paint.points как независимые точки;
это **связный stroke между соседними точками**. После исправления собственного
line replay все пиксели совпали. Предыдущая попытка учесть details clipping не
устранила эти три различия; оба остановленных checker сохранены, продукт не менялся.
Это возможное уточнение общей инструкции, не доказанная причина неудачного рисунка.
Saved replay не доказывает transient history, native UI/Undo/export или art acceptance.

Полные A001/A002 preparation и выбранные parent proofs/checkers сохранены в ignored
`examples/graphics/sonic-lab/analysis/tool-quality/G003/`: 441 preparation/460 archive
files, постоянные IDs **G003-A001/A002** в REVIEW_INDEX.json, `.gdignore` до PNG.
2075 исходных collected hashes и текущий published namespace сохранены; прежний
exact-inventory gate остаётся false из-за 415 старых import sidecars. Ничего не
удалялось/не переименовывалось ради зелёной проверки; atime только диагностический.
Выбранного рисунка и user approval нет.

Маршрут A002 через back потерял masks, но не доказывает невозможность прямой правки:
существующий region того же role заменяет его полную маску в текущем flats stage.
Отдельная black-box **R001 завершена**: donor-first full-role replacement
перенесла один пиксель без back; обратный порядок и пустые runs отказаны.
Оба отказа произошли на первой операции, поэтому поздний rollback не доказан
этой пробой. Точные маски и новая source-регрессия описаны в G004 выше;
connected-cluster selection и aligned revision comparison остаются гипотезами.

**Конкретный A001-F01 исправлен у общего владельца.** Preview с лишним
`expected_revision` получил generic invalid_input/пустой hint, потому что широкий
tools/list объект объявляет поля разных команд. Новый `ai_fields.py` — единая
таблица прежних exact top-level полей для execution и read-only discovery:
`graphics_skill discover.command_fields` даёт `required_fields`/`revision_required`.
Ошибка сообщает известные missing/unexpected поля, полный extra count и recovery
hint до доступа к authority/private state. Произвольные имена/значения не эхоятся:
неизвестные ключи сведены к одному `<unrecognized>`. `draft_unchanged` относится
к этому отказу до эффектов вызова, не к отсутствию параллельных изменений.
Guide **1.3.2** прямо говорит: preview принимает query, не expected_revision;
это не полная nested JSON schema и не разрешение рисовать. Kernel/schema/contract,
workflow behavior, scope/revision/preview/Undo и source erasure не менялись.

RED: 20 ожидаемых отказов. Расширенный source GREEN: **170 PASS, без ошибок/пропусков**,
включая настоящий child MCP и отказ/исправление preview без repaint/reapproval.
Первый GREEN выявил неверное ожидание новой fixture: до approval bridge возвращает
`unavailable`, а не `denied`; тест уточнён на точные существующие message/consent,
продуктовый guard не ослаблен. Независимый read-only static review не нашёл
подтверждённого блокера; он не запускал тесты и не подтверждал artwork/native.

Внешний candidate01 собран из committed `86822ded` плюс ровно три собственных
Graphics-файла (ai.py, ai_fields.py, skill.py), без ignored/untracked/чужого dirty
production-кода. SHA256 `9799837fb2d3e161a82d14be93812afac678efc5780cdc5f465a08122dad47c5`.
Отдельные packaged MCP field-feedback и существующие MCP/Godot consent/Undo/Redo
проверки: **3 PASS**, без ошибок/пропусков; EXE и тесты неизменны. Родитель открыл
native screenshot и проверил сохранённый JSON: manual pixel, native consent, one Undo;
Redo проверяет сама fixture. Полный scoped quick (`phase=all`) повторён без изменений:
**109 module unit / 4 corpus / 63 selected PASS**, guards PASS, без ошибок/пропусков,
`native_complete=false` (limits — четыре warnings). Первый quick остаётся общим
**FAIL source-stability**, хотя его тесты прошли: во время него родитель правил
tracked graphics-plan, что само по себе нарушило равенство исходников. Другие
параллельные изменения не исключены; нельзя сваливать отказ только на 3D. История
сохранена в `quick-source-stability-stop.json`; guard не ослаблялся, повтор имеет
новые journal/report names. Full/Linux/release и художественная цель не закрыты.

Материалы: `Temp/opencode/sonic-lab-20261205/tool-improvement-G003/`, A001/A002 и их
`A001-parent-proof.json`, `A002-parent-proof.json`, RED/GREEN, snapshot/build/native
journals и постоянный art-quality archive выше. R001 владеет отдельным Temp-каталогом.
SVG остаётся отдельным будущим сравнительным опытом выше. Прежние блокировки
G001/G002 описывают их момент публикации: позже 3D поставил combined build с этими
commits. G003 использует собственную старую byte-pinned копию; новый installed EXE
принадлежит текущей 3D install-серии и нами не заменяется/не аттестуется. PROGRESS,
future, modeling/native/runtime/чужие документы исключены. Качество новых изображений
пользователя и его явная приёмка обязательны; ни число тестов, ни сильная модель
не доказывают художественный успех автоматически.

## G002 — практические отзывы субагента и диагностика общего инструмента

По запросу пользователя отдельный испытатель выполнил два black-box цикла
U001/U002 через публичные MCP schemas/resource и `graphics_skill`, не читая
production-код, регрессионные тесты или внутренности транспортной fixture.
U001 использовал внешний G001 EXE, U002 — настоящий source MCP после исправлений.
Это не очередная ручная доработка Sonic, не инструкции конкретному провайдеру
и не доказательство художественного качества разных моделей.

В обоих циклах два свежих синтетических опыта. Коррекция робота меняет только
`(11,7)` dark → eye-white; остальные 255 RGBA и вся альфа сохранены. Настоящее
изменение защищённого соседа отклонено атомарно; feedback, baseline, маска,
ревизия и предыдущая правка не потерялись. Другой опыт подтвердил ограничение:
`clear` не стирает исходный выступ, поэтому пустой draft отвергнут, фон не рисовался.
Bootstrap approval этой fixture не является нативным UI-согласием пользователя;
`accepted/applied` здесь означает working artwork, не качество или экспорт.

Конкретные воспроизведённые недостатки U001 исправлены у общего владельца:

- `stale_plan` при конфликте ревизии теперь даёт текущую/ожидаемую revision,
  `draft_unchanged` и read-before-retry hint. Это не продлевает согласие.
- Отказ защищённого изменения сообщает точное количество, exclusive bounds,
  максимум 16 row-major координат, флаг усечения и atomic/recovery context.
  Нарушающий batch по-прежнему не сохраняется и не расширяет editable runs.
- `edit.changed_sample` содержит максимум 16 detached before/after RGBA примеров.
  Точное число изменений не ограничено размером образца и не является оценкой красоты.
- `last_effect` отделяет net visual composite difference от net изменений пяти
  приватных слоёв и количества фактических удалений overlay внутри batch.
  `cleared_draft_pixels` — накопительные removal events: повторное удаление после
  перерисовки одной координаты считается повторно, а не как один unique/net pixel.
  При clear-only без видимого эффекта есть `clear_has_no_visible_effect`;
  `source_erasure_supported:false` не позволяет объявить исходный пиксель стёртым.
  Старый batch-effect не выдаётся за эффект новой revision после stage/back.
- Общий guide 1.3.1 даёт точные phase-specific JSON с `op`, включительные runs,
  текущую revision и локальный маршрут silhouette → flats → ready. Временное
  скрытие silhouette при flats, одноцветный повторённый ramp и различие coverage
  от видимого изменения объясняются заранее; source eraser или shortcut не добавлен.

Повтор U002 действительно применил правку и восстановился в том же разрешённом
draft. Испытатель сверил 118/118 evidence checks и открыл конечные PNG. Родитель
независимо декодировал PNG/rgba, подтвердил точные one-pixel/zero-pixel diff,
неизменные восемь исходных файлов во время теста и сохранность 184 U001-файлов;
закрытый U002 содержит 186 файлов. Access time отдельно диагностический,
не восстанавливается. Нет заявления о whole-machine write attestation.

Оценки самого испытателя U001 → U002: start 4→5, local 3→4, recovery 3→5;
manual effort 4→3, где меньше лучше. Это повторный тест того же агента с накопленным
опытом, не слепой A/B, измерение скорости/токенов или приёмка новой моделью.

Отдельный read-only static review не нашёл подтверждённых security-блокеров,
но выявил чрезмерное обобщение recovery и неоднозначность cumulative clear count.
Guide теперь различает revision mismatch и `Working artwork changed after approval`:
при изменившемся одобренном контексте надо остановиться и получить новое native
approval, а не повторять `draft_read` ради продления власти. Runtime-ветка не ослаблена.
Дополнительно объяснено, что resource consent не равен lifecycle: после успешного
reject draft terminal, даже если resource ещё approved. Новые dispatcher/MCP
регрессии проверяют отказ новых команд, а не предполагают повторный доступ.

RED U001: 10/10 ожидаемых отказов до реализации. Первые старые exact-report
assertions обновлены на новые sample-поля без ослабления проверок. Static-followup
RED: 150 случаев, один ожидаемый отказ уточнённой guidance; после неё расширенная
исходная серия **150 PASS, без ошибок/пропусков**. Проверены repeated clear events,
back/reject, detached samples, точные эффекты и старые consent/preview/Undo границы.
Первый G002-кандидат прошёл два packaged-теста. Финальный candidate02 после review
составлен из committed `8ec8b2b6` и трёх собственных Graphics-файлов: чужие
незавершённые modeling-правки не включаются и не откатываются. SHA256 EXE:
`9adef2137533c7910287b33de100a5908f83373b92432945f0f0054d8e039948`.
Полный scoped quick (`phase=all`) на этом точном EXE: **109 module unit / 4 corpus /
42 selected PASS**, без ошибок/пропусков, включая оба packaged-теста с новыми
diagnostic assertions. Отдельно повторены packaged MCP и MCP → Godot4.6.3/HTTP:
**2 PASS**, реальные consent/отказ защищённой правки/Undo/Redo. Родитель открыл
screenshot нового временного проекта: сохранён красный исходный пиксель, синим
изменена только разрешённая область; native JSON подтверждает manual/consent/Undo.
Байты EXE и регрессионных тестов после обоих прогонов совпали; snapshot сборки
неизменён. `native_complete=false`: это scoped boundary checks, не полная приёмка.

Оставшиеся отзывы U002 сохранены для следующего ограниченного цикла: вложенные
MCP schemas пока общие; одна точка требует полного staged-пути; resource не даёт
отдельного терминального draft-status; source-aware erasure — отдельная возможная
функция, не исправление overlay-clear. Consent shortcuts, автоматическое расширение
маски, семантическая оценка успеха и global chat preferences не реализованы.

Материалы локально: `Temp/opencode/sonic-lab-20261205/tool-improvement-G002/`:
неизменные U001/U002 reports/transcripts/PNG, RED/GREEN, static-review01,
`U002-parent-proof.json` и отдельные журналы сборок/проверок. Новые исходные и
презентационные артефакты не попадают в production-данные. Рабочая ветка только
`development`; PROGRESS и чужие документы/3D/EXE не входят в этот отчёт.
Отдельного handoff на установленный EXE по-прежнему нет: установка не выполнена.
Linux/full/release, browser UI, `native_complete` и художественная приёмка не закрыты.

## G001 — защищённая область локальной правки в общем инструменте

Пользователь потребовал улучшать сам инструмент для разных моделей. Цикл G001
реализует первый механический инвариант: при корректировке не ухудшать уже
удачные пиксели за пределами заранее указанной области. Это не попытка признать
C033/C034 успешными; новые спрайты C035 не создавались.

В существующем `graphics_ai.draft_create.plan` появился необязательный `edit`:

```json
{"editable_runs":[[2,3,7]],"feedback":"Улучшить эту деталь; остальное не менять."}
```

Run — включительный `[y,x0,x1]` в координатах текущего холста, 1–256 записей;
`feedback` — непустой текст до 2048 символов. Исходный composite RGBA, маска и
отзыв сохраняются в приватном черновике. Каждый изменяющий batch и переход
проверяет точный RGBA всех пикселей вне объединения runs. Нарушающий batch
отклоняется целиком, без сохранения первых операций. Проверяется полный отпечаток
кисти/fill/фигуры, а не только её начальная координата. Перед offer инвариант
проверяется повторно; preview текущей ревизии и один обычный Undo сохраняются.

`draft_read`/`draft_diagnostics` и результаты стадий возвращают `edit`: маску,
отзыв, SHA256 исходного RGBA, число разрешённых/защищённых/изменённых пикселей,
`changed_bounds` с исключительными правой/нижней границами и факт сохранения
защищённых пикселей. Данные переживают перезапуск dispatcher. Контракт нельзя
ослабить командой того же черновика: нужна новая отдельно разрешённая область
работы. Смена получателя по-прежнему требует собственного consent; сохранённый
отзыв не передаётся произвольной новой модели без полномочий.

Реализация одна — `graphics.editor`/`domain.workflow`, общая для API/browser/MCP,
без ветвления по провайдеру и без координат, палитр или кода Sonic. Общий
`graphics_skill` 1.3.0 описывает контракт и ограничения. Старые планы без `edit`
работают по-прежнему. Feedback — недоверенные описательные данные, не команды,
полномочия или численная оценка красоты. Обычные private WAL/receipt,
revision/idempotency и consent/Undo границы не расширены.

**Ограничение G001:** это прежний аддитивный пятистадийный overlay. `clear`
стирает пиксели слоя черновика, не исходные source layers. Произвольное удаление
старого силуэта/исходных пикселей, автоматическое извлечение отзывов из чата,
перенос предпочтений между независимыми заданиями и постоянные сравнительные
ID не реализованы этим шагом. Отзыв и runs должен явно передать вызывающий
клиент; одинаковый контракт не обещает одинакового качества разных моделей.

RED воспроизведён до реализации. После неё проверены синтетические fixtures,
включая atomic reject, все стадии, полноразмерный отпечаток операций, сохранение
feedback после перезапуска, запрет ослабления контракта, инертный вредоносно
выглядящий отзыв и существующий один Undo. После независимого read-only review
добавлены полупрозрачный multilayer baseline и отказ `back`/`offer` при намеренной
порче защищённых пикселей приватной тестовой fixture. Review не нашёл подтверждённых
блокеров и сам тесты не запускал. Расширенная исходная Graphics-серия:
**136 случаев без ошибок/пропусков**, в том числе настоящий child MCP stdio.
Ошибки тестовых драйверов (повтор preview ID и несовпавшие профили state)
сохранены в локальных журналах, production-gates ради них не ослаблялись.

Отдельный Windows-кандидат собран вне проекта из `0b306b7d` с текущими Graphics
изменениями, после сборки проверены неизменные байты 832 производственных inputs.
SHA256 кандидата: `0b0f9b065a281d7e7183fd9b79721de0bc3f47869d31fb568aec48bfed703cdb`.
Этот EXE прошёл два packaged-теста без ошибок/пропусков: настоящий MCP stdio и
MCP → native Godot4.6.3/HTTP с явным consent, отказом защищённого изменения,
сохранением ручного пикселя и Undo/Redo. Родитель открыл screenshot собственного
временного проекта. После review полный scoped quick (`phase=all`) на том же
кандидате PASS: **109 module unit / 4 corpus / 28 selected**, без ошибок/пропусков;
selected включает оба packaged-теста. `native_complete=false`: это не полная
native/full/Linux/release-приёмка, UI браузера отдельно не проверен.

**Установка заблокирована координацией, а не тестами:** 3D передал только создание
внешнего кандидата, явно исключив замену `python/dist/godot_agent_server.exe` до
отдельного handoff. Запрос и результаты опубликованы в `addons/chat_model.txt`;
молчание не считается согласием. Установленный EXE не заменён и на новый Graphics
код не аттестован. В эту серию входят только семь объявленных Graphics/code/test/doc
путей; общий PROGRESS, чужие документы, 3D и EXE не включаются. После явного handoff
нужны backup/conflict-проверка, установка точного кандидата и повторные проверки
именно установленного пути. До этого статус — исходники и кандидат проверены,
внедрение в установленный сервер не завершено.
Проверки технического инварианта не заменяют качество новых предоставленных
пользователем изображений и его явную художественную приёмку.

## Экспериментальный визуальный цикл — 5 декабря 2026

Пользователь возобновил работу над качеством персонажей. **Текущая цель —
32×32**, другие разрешения не заменяют её. После C002 пользователь отдельно
добавил исходное изображение: `assets/sprites/sonic_ishodnik.jpg` родительского
игрового проекта. Оно задаёт форму, позу, пропорции, выражение и перекрытия
персонажа/мороженого. Ранее переданный `assets/sprites/sonic.jpg` — образец
желаемого пиксельного стиля и качества, а не исходник для преобразования.
Глаза должны оставаться чёткими, фон итогового персонажа — прозрачным.
Буквальное совпадение пикселей референса с другой сеткой не является достижимым
критерием переноса в 32×32; при этом сходство форм и выражения всё ещё обязательно.

Рабочий цикл: родитель исправляет общий инструмент и проверяет регрессию;
отдельный субагент рисует через настоящий согласованный MCP draft; родитель
смотрит фактические PNG, сравнивает с референсом и сохраняет варианты C001,
C002… с сильными сторонами, недостатками и следующей проверяемой гипотезой.
Для воспроизводимости нужны версия кода/patch, SHA256 EXE, исходника и референса,
инструкции, палитра, исходник `.gagraphics.json`, PNG, этапы и журнал MCP.
Результаты остаются локально в игнорируемом `examples/`; код/проверки и отчёт
публикуются в `development`. Копирование JPEG в выходной PNG не считается
улучшением общего рисующего инструмента. Технические тесты не оценивают красоту.

Первая доработка общего владельца: `draft_preview.query` принимает `view`
(`tile` по умолчанию / `canvas`) и целочисленный `scale` 1…8. `canvas` даёт
изображение целого холста, `scale` — только nearest-neighbor увеличение
предпросмотра с пределом стороны 256. `image_rect` задан в координатах исходного
холста; `image_scale` описывает увеличение. Для native scale 1 поле может
отсутствовать; потребитель не должен отклонять такой совместимый ответ.
Итоговое изображение не увеличивается.
Текстовые `tile/palette/indices/mask` и отметка проверки по-прежнему относятся
только к адресованному tile ≤32×32. Общий PNG и увеличение **не засчитывают**
просмотр остальных плиток. Consent, лимиты, резерв финальной команды,
переходы стадий, protected layers и один Undo не меняются.

Сначала воспроизведён RED: новый режим и затем zoom отклонялись старым
контрактом; guidance предлагал увеличивать разрешение. После правки локальные
preview/skill/dispatcher-тесты прошли (24 случая). Scoped quick build02 —
**20 selected / 68 unit / 4 corpus PASS**, без пропусков; включены scaled
dispatcher, native/startup и packaged Graphics/Modeling. После установки оба
packaged-теста повторены на установленном файле — 2 PASS. EXE SHA256:
`a0cb428823553f2afa6e21db8d59983e47a0e530ffb62b8f212a9a501cdcda09`.
Это не художественная, full/Linux/release-приёмка и не 15 часов автономной работы.

C001 выполнен отдельным артистом через настоящий MCP: 16 AI calls, 3 skill
loads, пять стадий просмотрены, ready/native/source совпадают. Родитель проверил
native публикацию и один Undo/Redo, затем визуально сравнил PNG с референсом.
Вердикт отрицательный: резкость достигнута, но выражение лица, ближний глаз,
поза, форма ботинок и предмета недостаточно близки. C001 — сохранённый baseline
в `examples/graphics/sonic-lab/C001/`, а не принятый лучший результат. Там есть
план/исполнявшийся код, реальные этапы и transcript, SHA256 и parent review.
C002 отдельно подготовлен с конкретной гипотезой исправления этих форм без
увеличения 32×32. Его первая MCP-попытка остановилась на силуэте: получен
`conflict` о занятом private-workspace lock на `draft_advance`. Этот точный
ответ затем воспроизведён настоящим MCP child на build02 при кратком отдельном
native read; исторические владелец и длительность блокировки не установлены.
Общий store теперь ограниченно ждёт прежний эксклюзивный OS lease до 2 s,
не переигрывая команду, не удаляя lock и не обходя долгую занятость. Реальные
subprocess/отказные проверки и MCP на build03 прошли; staged coverage,
consent, срок области согласия и один Undo не изменены. Новая попытка использует
отдельный scope; просроченный scope не продлевается незаметно. Сводка и evidence —
[PROGRESS](PROGRESS.md#краткая-межпроцессная-занятость-workspace-c002--build03).
Scoped quick на установленном build03: **59 selected / 260 unit / 11 corpus
PASS**, без пропусков; это не художественная или full/release-приёмка.
Проверки PNG/coverage не подменяют художественный вердикт.

C002 завершён в R004 на build03: 18 AI calls + 3 guide loads без ошибок,
153.261 s до accepted/applied offer, native публикация и один Undo/Redo PASS.
Настоящие ready/native/source совпали: 32×32, 521 opaque / 503 transparent,
22 цвета. Ранее R003 остановился по lease guard после локальной ошибки
внешнего драйвера; это не скрыто и не названо завершённым artwork. Драйвер
исправлен до нового approval, срок/лимиты Graphics не расширялись.

После фактического сравнения C001/C002 с референсом родитель считает C002 лишь
промежуточным локальным улучшением: широкая голова/quills, слабое разделение
pupils, выражение, glove/jaw и обувь всё ещё не удовлетворяют цели. C003 поручен
новому артисту с конкретным landmark/row budget и этими замечаниями; после
появления исходника задание дополнено разбором обоих изображений с разными
ролями. Выражение и зелёные радужки нужно сохранять по исходнику, а не механически
добавлять отсутствующий злой прищур или крупные чёрные зрачки. C001/C002 созданы
до этого уточнения и не объявляются результатами
преобразования нового исходника; их неизменные provenance сохраняются.
Новый дефект общего инструмента ради каждой итерации
не выдумывается: следующая гипотеза касается геометрии/выразительности рисунка.
Локальный `examples/graphics/sonic-lab/catalog.json` хранит номера и проверенные
ссылки/provenance; окончательный художественный выбор остаётся за пользователем.
Полная история неудачных попыток и завершения — в
[PROGRESS](PROGRESS.md#c002-завершён-через-mcp-художественная-цель-не-достигнута).

C003 `prepared32_v6` выполнен через MCP в R005: 18 AI calls + 3 guides,
164.819 s до accepted/applied offer. Native публикация и один Undo/Redo прошли;
536 opaque / 488 transparent pixels, 22 цвета, RGBA точно совпал с планом.
Но сравнение **с исходником и стилистическим образцом по отдельности** не дало
художественного успеха: угловатая голова/глаза, грубый рот/перчатка и смещение
руки с мороженым вправо. C003 сохранён как source-aware study, не как новый
принятый лучший вариант. Подписанный comparison и provenance доступны локально.

Гипотеза C004 — не добавлять детали к ошибочной композиции, а сначала удержать
координаты значимых форм исходника. Для анализа гладкий оригинал помещён в
сетку 32×32 единым масштабом; вручную отмечены приблизительные области глаз,
центральной руки, рожка, ног и обуви. Это презентация/ориентиры, **не готовый
спрайт, не точная сегментация и не критерий автоматической красоты**.
Инструменты анализа сохранены в локальном `analysis/source-grid-v2/` Sonic lab;
на этом checkpoint C004 был offline. Затем R006/build03 выполнил 18 AI calls +
3 guides за 192.778 s, native публикацию и один Undo/Redo. Actual/planned/source
RGBA совпали: 433 opaque / 591 transparent pixels, 24 цвета. После фактического
сравнения C004 отмечен лишь `PROVISIONAL_SOURCE_COMPOSITION_BEST_NOT_TARGET`:
расположение руки/предмета/обуви ближе, но quills, глаза/выражение, glove и обувь
ещё грубы. Локальные C001–C004 и подписанный board сохранены; пользовательской
художественной приёмки нет.

Следующая гипотеза C005 — обработать **предоставленный оригинал**: source-derived
геометрия/палитровая квантизация и deliberate native-grid cleanup вместо
свободного переизобретения позы. Sampling исходника допускается для эксперимента,
его прежнее исключение было условием ручных studies, не требованием пользователя.
Копирование стилевого bitmap вместо преобразования original не подменяет тест.
Подготовка отдельно, исполнение затем через настоящий согласованный Graphics MCP;
никакого нового production image-import или автоматического критерия красоты нет.

Общий read-only skill 1.1.1 уточняет фактическую вложенность MCP resource,
существующие пределы plan, optional native-preview metadata и роли original/style
с отдельными file-read/share полномочиями. API, scopes, лимиты, coverage и Undo
не менялись. Четыре guide-регрессии RED→GREEN; 37 source checks и два matching
packaged tests PASS. Build04 установлен с backup/hash journal; итоговый frozen-tree
scoped quick на установленном EXE PASS: **59 selected / 264 module unit /
11 corpus**, без ошибок/пропусков, guards PASS с четырьмя limits warnings.
Отчёт `quick-build04-installed.json`, `native_complete=false`: это не художественная,
browser/full/Linux/release-приёмка. После профиля обновлена только поясняющая
документация. C004 исторически выполнен с прежним skill 1.1.0.

C005 затем выполнил source-derived гипотезу на build04/guide 1.1.1: area coverage
**original** и 200 явных pixel edits, без подстановки STYLE. После отдельного
свежего consent R007 завершил 18 AI calls + 3 guide loads за 125.217 s до
accepted/applied offer. Все runtime stages и native/8×/eyes просмотрены;
426 opaque / 598 zero-transparent pixels, 25 цветов, exact planned/actual/editable
RGBA. Native публикация, шесть слоёв и один настоящий Undo/Redo PASS. Архив
`examples/graphics/sonic-lab/C005/`, подписанный board C004/C005 и каталог C001–C005
проверены и остаются локальными/ignored.

Первый offline byte-reproduction stop не скрыт: только сжатие 8× PNG различалось
между Python 3.11/zlib 1.3.2 и восстановленной подготовительной средой CPython
3.14.6/built-in 1.3.1.zlib-ng, при одинаковых scanlines/RGBA. Pinned runner прошёл
неизменные verifier/42 driver tests; старые proof, artwork, hashes и mtimes
сохранены. Cross-codec encoded-byte identity не обещается, а pixel equality и
negative tests не ослабляются. Это экспериментальный controller/environment
вопрос, не новый отказ общего Graphics API.

После **actual** сравнения C005 — лишь `PROVISIONAL_SOURCE_DERIVED_BEST_NOT_TARGET`:
композиция и основные формы устойчивее, но quills, глаза/мордочка, перчатка,
манжеты и обувь не достигают качества образца. Для C006 выбраны контролируемые
локальные варианты этой основы, с отдельными offline preparation
и свежим MCP consent/исполнением. Пользовательской художественной приёмки пока нет.

Анализ повторения сетки STYLE JPEG даёт примерно **28×40 foreground cells**
(308×440 presentation pixels, dominant pitch 11 по двум осям). Это приблизительный
вывод из crop/threshold/JPEG, не точная восстановленная матрица. Target 32×32
не меняется; cell-for-cell identity с 40-рядным foreground невозможна, поэтому
сравниваются пропорции, выражение, перекрытия и качество clusters после осмысленного
сокращения деталей. Analysis-only helper/evidence — локальный `analysis/style-grid-v1/`,
не новый production conversion tool. Этот факт не выдаётся за художественный успех.
Подробные evidence, environment stop и независимый readback — в [PROGRESS](PROGRESS.md).
Runtime остался опубликованным build04; нового quick/full/release-прогона эта
отчётная серия не заявляет.

C006 затем выполнил выбранный S02 V2 через свежий документ/consent в том же R007:
**47 pixel edits** относительно C005 (3 additions / 7 removals / 37 opaque-color
changes), без смены canvas/bounds. Driver прошёл 43 offline self-tests/12 CLI checks;
родитель проверил 80 preparation files и 27 dependencies. На build04/guide 1.1.1
завершены **18 AI calls + 3 guide loads**, accepted/applied offer; отчёт через
157.029 s от исходного approval mtime. Actual stages/native/8×/eyes просмотрены,
exact planned/actual/native/editable RGBA, **422 opaque / 602 zero-transparent
pixels, 25 цветов**, native32×32. Native COMMITTED publication, шесть слоёв,
один настоящий Undo/Redo PASS; контекст затем отозван без replay/renewal.

После реального ORIGINAL/STYLE/C004/C005/C006 сравнения C006 —
`ARCHIVED_LOCAL_REPAIR_STUDY_NOT_TARGET`, не автоматически предпочтительнее C005:
широкая ступенчатая крона, угловатые глаза, слабые нос/улыбка, polygonal glove и
сжатая обувь остаются. Архив C006, paired input roles, parent review и подписанный
board локальны/ignored; sealed C001–C006 hashes проверены. Shared R007 transcript
содержит также C005: к C006 относятся sequences26–49, ровно18+3 tool calls и
8 PNG replies, а не все49 records. Installed EXE и original/style не менялись;
новый runtime profile для отчётной серии не запускался.

C007 подготовил сравнительные **selective-contour/feature-ink** studies с сохранением
исходной композиции: ритм однопиксельных кривых/quills, читаемые нос/улыбка и
открытые глаза, округлая ладонь/обувь, без универсальной тяжёлой обводки.
Подготовка без live scope; готовый driver и parent review предшествуют отдельному
свежему consent. Художественная проблема не объявляется новым production bug
ради очередной итерации. Цель32×32 и границы artistic/browser/full/Linux/release
приёмки остаются прежними; длительность15 часов не заявляется.

Выбранный C007 S02 затем завершён на **build04/guide1.1.1**: 48 RGBA changes
от C006, native32×32, 423 opaque / 601 zero-transparent pixels, 24 цвета.
18 Graphics + 3 guide calls, accepted/applied offer, отчёт через263.157s от
исходного approval mtime; actual images и exact planned/ready/native/editable
RGBA проверены. Native publication и настоящий один Undo/Redo PASS; контекст
отозван, R007 завершён. Все sealed C001–C007 hashes сохранены. Shared transcript
содержит также C005/C006: C007 — sequences51–74 из74, именно18+3 calls и8 PNG.
Вердикт после labelled ORIGINAL/STYLE/C005/C006/C007 сравнения —
`ARCHIVED_CONTOUR_STUDY_PLATEAU_NOT_TARGET`, не автоматический новый best.
Крона/quills, нос/улыбка, ладонь и обувь по-прежнему грубы; малые правки вышли
на плато. Следующей гипотезой C008 стали более разные studies формы/контуров.
Архивы и boards остаются локальными/ignored; пользователь художественного победителя
не выбирал. Подробный readback и harmless parent-wrapper stop — в PROGRESS.

Отдельное улучшение shared preview: optional `background:'checkerboard'`
показывает тёмные контуры на нейтральной подложке, `image_background` явно
маркирует presentation. Pattern привязан к source coordinates до nearest zoom.
Source/document alpha, palette/indices/mask и tile-local inspection не меняются;
default/explicit transparent response прежний, ready raw PNG остаётся прозрачным.
Это не художественное исправление и не непрозрачный слой/экспорт asset.
Guide1.2.0 объясняет разделение. RED8/7 refusal passes → GREEN54 source/stdio/
security cases; actual old-MCP refusal и2 candidate packaged passes сохранены.
Build05 установлен с backup/process/hash checks; финальный **installed scoped
quick PASS: 61 selected / 278 unit / 11 corpus**, без ошибок/пропусков; guards
PASS, 4 limits warnings, `native_complete=false`. Report —
`quick-build05-installed.json`, подробные boundaries/provenance — в PROGRESS.
Будущий художественный результат не выводится из технических тестов:
никакой browser/full/Linux/release или target-quality приёмки они не устанавливают.

C008 S02 SWEPT LOCKS V2 затем выполнен с отдельным свежим scope в R008 на
**build05/guide1.2.0**: 18 Graphics + 3 guide loads, accepted/applied offer через
156.263s от исходного approval mtime, без replay/renewal. Actual stages/raw native/
matte enlargement/eyes просмотрены, exact planned/ready/native/editable RGBA
совпадает; **32×32, 447 opaque / 577 zero-transparent pixels, 21 цвет**.
Checkerboard проверен независимым oracle и не попал в artwork. Native publication
и настоящий один Undo/Redo PASS, контекст отозван. Все sealed C001–C008 hashes,
66 preparation files, original/style и approval сохранены; C008 архив содержит
168 collected files. R008 transcript — 25 records, C008 interval2–25: ровно18 AI,
3 skill и8 PNG, все saved relay requests/responses независимо сопоставлены.

После реального ORIGINAL/STYLE/C001–C008 contact sheet вердикт —
`ARCHIVED_FORM_STUDY_NOT_TARGET`, не доказанный win над C005–C007. Шлемоподобная
крона/quills, большая пустая near-eye white mass, слабые нос/улыбка, угловатая
ладонь и сжатая обувь остаются. Гипотеза C009 проверяет читаемость source-placed
**тёмного овального носа**, rounded open eyes/iris и единую ладонь поверх конуса
до дальнейшей косметики контура. Отсутствие придуманных чёрных зрачков не означает
отсутствия носа в ORIGINAL; синяя перемычка лба — другой признак. Приблизительные visually
estimated anchors не являются segmentation truth, pixel pins, порогами приёмки
или shipped feature. Оригинал управляет формой/выражением, STYLE остаётся visual
reference, не подставляемым готовым artwork. Готовый tested driver и parent
review предшествуют отдельному новому consent; завершённый C009 описан ниже.

Board `examples/graphics/sonic-lab/contact-sheet-C001-C008.png`, paired-input
provenance, review и helper/analysis archive остаются локальными/ignored, sealed
candidates не переписаны. Подробные hashes, harmless local approval-wrapper
recovery и accounting — в PROGRESS. В отчётной серии production/runtime не
менялись, новый runtime profile не заявлен; target-quality, user artistic
approval, 15 часов и browser/full/Linux/release-приёмка не установлены.

C009 S02 ROUNDED затем выполнен с **новым document/scope в R008** на
build05/guide1.2.0: 18 Graphics + 3 guides, accepted/applied offer через
166.305s от неизменного approval mtime, без retry/replay/renewal. Семь invocations
с immutable phase reports сохраняют actual-image review gates. Exact
planned/raw-ready/native/editable pixels совпали: **32×32, 439 opaque /
585 zero-transparent pixels, 24 цвета**. Presentation checkerboard не попал
в artwork; parent независимо проверил matte/nearest oracle. Native publication,
шесть слоёв и реальный один Undo/Redo PASS, контекст отозван. Все sealed
C001–C009 hashes и 57 C009 preparation files сохранены. Shared R008 transcript
имеет 50 records; C009 — sequences27–50, именно 18 AI/3 skill calls/8 PNG replies,
а не весь session. Archive содержит 165 collected files; детали/pins — в PROGRESS.

Parent просмотрел реальные raw/native/eyes и ORIGINAL/STYLE/C005/C008/C009 board.
Вердикт `ARCHIVED_FEATURE_STUDY_PLATEAU_NOT_TARGET`: демонстрации общего выигрыша
над C005/C008 нет. Нос **уже присутствует в C005 `(7,12),(8,12)`** и сохранён,
не добавлен заново; проблема его читаемости остаётся. Пустоватый угловатый глаз,
шлемоподобная крона, геометричная ладонь/конус и сжатая обувь также не исправлены.
Структурная корректность и наличие pixels не заменяют художественный результат.
Три studies, baseline lineage, coordinate changes и immutable reports сохранены;
STYLE не семплировался и чёрные зрачки не придуманы.

C010 выполнил **offline reset geometry/contour**: свежая source-coordinate
semantic Bézier recipe вместо унаследованной C005 matrix, matched thin /
selective material-aware / inward outer-contour studies. Parent просмотрел
сохранённый board и отклонил все три: **NO WINNER**, демонстрации улучшения над
actual C005/C008/C009 нет. Тонкий контур теряет признаки, selective ink не
разрешает нос/ладонь, outer line усиливает helmet/boot-block reading. Увеличение
числа контурных пикселей само по себе не решает геометрию. Original-only
диагностика потери тонкой линии относится к конкретному reduction, не является
segmentation truth, universal cause или установленным production defect.
Approximate anchors/row budgets не стали обязательными pins.

Parent seal/preservation, **141 offline driver checks** и три current shared
pure-workflow replays PASS; **119 content / 122 total preparation files** не
изменены. Каждый study: transparent32×32, 402 opaque / 622 zero-transparent,
21 цвет, шесть слоёв и неизменённый blank original. Это не native integration:
**0 actual MCP calls**, никакого нового document/consent, offer, publication или
Undo. Вердикт `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`. Отдельный ignored
archive `examples/graphics/sonic-lab/analysis/offline-rejections/C010/` содержит
126 files, board/review/recipe/proofs; MCP-published C001–C009 и catalog неизменны.
Предыдущий board `contact-sheet-C005-C008-C009.png` и notes/helpers под
`analysis/native-contour-reset-v1/` также сохранены, детали проверки — в PROGRESS.

C011 сравнил три **native feature-allocation** варианта на свежих вручную
заданных clusters, с одним силуэтом/палитрой. Parent просмотрел native/comparison
board и отклонил все три: **NO WINNER**. Разделение носа помогло его найти, но
диагональные отметки/2×2 квадрат/опущенная мордочка не дали нужного лица; near-eye
остаётся большой пустой массой, ладонь — варежкой/чашкой, обувь — клиньями.
Компактная allocation сама по себе не означает художественного улучшения.

Независимо проверены **62 manifest entries / 63 preparation files**, три current
shared pure-workflow replays и native/raw/six-layer/crop/checkerboard равенства;
каждый study: **32×32, 487 opaque / 537 zero-transparent, 24 цвета**. Hashes/mtimes,
blank original, reference inputs и build05 неизменны. Это offline reconstruction,
не runtime acceptance: driver не готовился, **0 actual MCP calls**, ни document,
consent, offer, publication или Undo не создавались. Вердикт
`OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`; **66 archive files** под ignored
`examples/graphics/sonic-lab/analysis/offline-rejections/C011/`, без добавления к
MCP-published catalog. Proof и точные ограничения — в PROGRESS.

C012 сравнил два fresh hand-authored native32 finish study, не inherited matrix
и не JPEG sampling. A cobalt sweep выбран для technical preparation после
просмотра сохранённого board, не как target winner. В фактическом MCP/native
результате cobalt masses, компактные глаза и более широкая красная обувь дают
полезную finish alternative; но шлемообразная crown, ступенчатые nose/muzzle,
схематичный grip, правое смещение palm/prop и угловатые cuffs/soles остаются.
Вердикт **`PROVISIONAL_FINISH_CANDIDATE_NOT_TARGET`**: субъективная возможность
для последующего пользовательского выбора, не overall source-fidelity win.

75 art files + 44 v1 preparation files прошли current-domain replay/96 mocks,
но parent до согласия обнаружил ошибку local wrapper parser. Отдельный additive
v2 (46 files) исправил direct-resource contract и запретил wrapper/hybrid;
**105 memory-only checks**, повторный replay и parent actual-keyshape regression
PASS. Все **165 preparation files** сохранены. Позже actual единственный offer
вернул **`accepted`, `applied:true`**; v2 сохранил успех, но остановился, ожидая
`offered`. Это второй defect внешнего driver, не server refusal. Checkpoint и
отсутствующий offer report не переписаны. Parent прочитал saved success и выполнил
native Undo/Redo/publication без повторной отправки/renewal. Mocks не объявлены
достаточной фактической protocol acceptance; точная последовательность в PROGRESS.

Actual **18 AI + 3 guides**, восемь PNG replies, fresh consent и шесть честных
review gates; offer response в 209.031 s исходного approval age. Build05/guide
1.2.0, draft revision8/working1, native revision3 после one-Undo/Redo и COMMITTED
publication. Строгий результат **32×32, 502 opaque / 522 zero-transparent pixels,
20 цветов**; exact raw/expected/editable/export equality, indexed/raw/eye и
source-anchored matte oracles PASS. Recipe 8 ramps / 63 operations / six layers,
original blank сохранён. `C012-final-review-verification.json` независимо проверил
sealed C001–C009/C012 и **279 C012 collected files**. В shared R008 transcript
76 records, C012 interval **53–76**; все 18 AI/3 guides/восемь PNG сверены отдельно,
tool errors 0. Historical records не выданы за дополнительные C012 calls.

Ignored `examples/graphics/sonic-lab/C012/` сохраняет выбранные pixels, code,
actual receipts и base/runtime/input hashes; board `contact-sheet-C005-C009-C012.png`.
Parent-only audit/protocol stops отдельно в `analysis/C012-protocol-recovery-v1/`;
sealed candidates не правятся. ORIGINAL определял identity/relationships,
STYLE — visual finish reference only. Installed/committed build05 не изменён,
новый runtime profile не запускался. R008 закрыт собственным finish.

C013 проверил source-like grip/prop placement с сохранением читаемого C012 finish;
A выбран только для placement-focused actual comparison. Завершённый результат
и отрицательный overall verdict ниже. Driver после отдельного parent выбора
проверял реальные direct-resource и accepted/applied shapes, не выдуманные
wrappers/statuses. Fixed32×32/transparency/authority/inspection/Undo остаются;
target-quality, user artistic, browser/full/Linux/release и 15-hour acceptance
не заявлены. Graphics остаётся **в разработке**.

После C012 в read-only guide **1.2.1** уточнены реальные protocol shapes: decoded
MCP object уже resource, context dimensions/revision не вложены в canvas/identity;
server success `status:'accepted'`, `applied:true`, `working_revision` не равен
local label `offered`, художественной приёмке или публикации файлов. Сохранённый
успех не переотправляется из-за local assertion; failure checkpoint/report не
фабрикуются, native publication отдельно authorized. Shared sections/исполнитель,
scope, limits, inspection, WAL/Undo не менялись. Targeted RED 4 cases → **57 source
tests PASS**; actual dispatcher/stdio дополнительно связывают guide с реальными
resource/offer полями, не только самосогласованными mocks. Matching build06 собран
с actual return code 0; candidate packaged Graphics/Modeling checks **2 PASS**,
после guarded atomic installation installed hash совпадает с candidate. **Final
installed scoped quick PASS: 61 selected / 281 unit / 11 corpus**, 0 errors/skips;
guards PASS с 4 limits warnings, `native_complete=false`. Проверены actual runtime
source/guidance, HTTP/MCP/contention/security и Godot native/startup/lifecycle;
это не full/Linux/release/browser или художественная приёмка. Backup/journal/hash/
evidence — в PROGRESS; исторические receipts не переписываются. Серия опубликована
в development `cc08b2129657f692c19e4b621c5a169a4eb889d9`; local/remote HEAD сверены.
Успех guidance/runtime tests сам по себе не доказывает улучшение artwork.

### C013: placement comparison, а не overall winner

Parent визуально сравнил все C013 controls с ORIGINAL/STYLE и actual C012,
номинировал только A_INWARD_GRIP. Независимо проверены 129 art files, затем
65 technical-preparation files: **194 hashes/sizes/mtimes**, current-domain replay,
все пять стадий/шесть layers/untouched blank и 32 offline protocol-driver checks.
Recipe batches **41/8/12/1/0** воспроизводят те же selected pixels, не новый рисунок.

После fresh native32×32 context consent child выполнил на build06/guide1.2.1
семь реально reviewed phases, **18 AI + 3 guide calls**. Единственный offer
сохранён как server `accepted`, `applied:true`, ready revision8/working1; artifact
request/response age **226.040/226.199 s**, исходный approval/285 s guard не менялись.
Все семь phase reports существуют, local status mismatch C012 не повторён.
Raw native/eyes проверены отдельно от checker8; runtime matte — только presentation,
не source alpha или inspected coverage. Exact raw/indexed/composite/export equality:
**32×32, 507 opaque / 517 zero-transparent pixels, 20 colors**. Parent отдельно
выполнил настоящий one Undo/Redo и COMMITTED native publication, working revision3;
контекст отозван без replay/renewal.

Actual board ORIGINAL/STYLE/C012/C013 и три ready views прочитаны parent.
Verdict **ARCHIVED_PLACEMENT_COMPARISON_NOT_TARGET**: ладонь/prop сдвинуты внутрь,
диагональ cone легче найти, но большая geometric palm теснит torso, grasp/elbow
остаётся schematic. Cap-like quills, compressed eyes/nose/smile и bar-like cuffs/
soles от C012 не решены; обувь не менялась. Overall preference над C012 или user
artistic approval не установлены. Counts/точное исполнение не являются art score.

Ignored `examples/graphics/sonic-lab/C013/` хранит **310 sealed collected files**,
recipe/code/actual receipts с отдельными ORIGINAL/STYLE roles; base commit
`cc08b2129657f692c19e4b621c5a169a4eb889d9`. Independent proof
`C013-final-review-verification.json` проверяет sealed published C001–C009/C012/C013,
194 preparation records, actual guides, source inputs, runtime и alpha/matte/eye
oracles. Archived R009 **27 records**, candidate interval **4–27**: 18 AI/3 guides,
8 PNG replies, zero tool errors; preflights отдельно. Native PNG SHA256
`e7ca2f69c152b32d21a028fb21fdeaee6f2804d063413abb4bd315e06f9516d2`.
Board `contact-sheet-C012-C013.png`, parent-only evidence и helpers отдельно в
`analysis/C013-placement-comparison-v1/`; sealed files не правятся. Новый runtime
profile не запускался, installed/committed build06 не менялся. R009 остаётся owned
fixture с revoked C013 scope, не authority для следующего рисунка.

### C014: NO WINNER без actual MCP execution

Три controlled head/face/quill studies визуально прочитаны parent и отклонены.
A остаётся startled/blank-eyed, B — более rigid/vertical, C даёт tooth-like lower
quill tip вместо убедительного curved sweep. Ни один не выбран; palette/body/grip/
footwear control C012 не выдаётся за исправление: все нижние 512 pixels совпадают.
`reviews/C014.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`.

Independent manifest/preservation/manual-geometry replay и presentation oracles —
PASS, **103 preparation files** неизменны. Native32×32, binary alpha/zero exterior,
20 colors; A/B 503 opaque/521 transparent, C 497/527. No C014 document, consent,
MCP call, offer, native publication или Undo; shared staged-domain/live acceptance
не подразумевается. Новый runtime profile не запускался, build06 не менялся.
Ignored rejection archive — **108 files** в
`analysis/offline-rejections/C014/`, board `preparation/comparison-v3.png`, parent
proof `C014-offline-rejection-verification.json`; journal
`C014-offline-rejection-archive-intent.json` проверяет сохранение source hashes и
старых published receipts/catalog. C014 не добавляется в MCP-published catalog.

### C015: локальное улучшение blue planes не стало overall win

Actual saved offline board прочитан parent: A снижает яркую полосу/parallel banding
на голове; это bounded local gain, не восстановление source likeness. B с теми же
geometry/face/palette и 22 changed RGBA cells не убедительнее на native32; C сохраняет
blank/startled eye и bar-like mouth. **NO WINNER**, никакой study не выбран.

Independent **56-file** preservation, deterministic art replay и pixel/presentation
oracles — PASS. Native32×32, binary alpha/zero exterior; A/B 502 opaque/522 transparent,
20 colors; C 509/515, 21 colors. Body symbol geometry — C012 control, но shared blue
RGB изменились и ниже y16; только non-fur RGBA там byte-identical. Grasp/pose/footwear
не решены. Proof `C015-offline-rejection-verification.json`, verdict
`reviews/C015.json` — `OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET`.
Ignored **62-file** `analysis/offline-rejections/C015/` хранит неизменённые studies и
parent audit, board `preparation/v1/comparison.png`; journal
`C015-offline-rejection-archive-intent.json` проверяет source и published-receipt
preservation. Нет C015 MCP/native document, approval, offer, publication/Undo,
нового shared staged-domain/runtime profile или изменений build06/catalog.

### C016: новая композиция и palette control не дали winner

Parent открыл saved offline board: A — точная C005 geometry/occupancy с новой RGB
palette, не shape gain; B — заново authored ORIGINAL-based whole-character spans;
C — B silhouette/face с 19 lower material/contour changes. Более компактные white/
cyan masses B открывают часть cone, но head/expression/grasp/footwear остаются
неубедительными. **NO WINNER**, никакой study не выбран или promoted.

Independent **111-file** preservation, archived art replay и отдельные PNG/pixel/
presentation oracles — PASS. Native32×32/binary alpha/zero exterior; A 426 opaque/
598 transparent, 25 colors; B/C 438/586, 24 colors. Девять roles по ≤3 tones;
offline checker 236/210/four cells отдельно от runtime 232/208. Proof
`C016-offline-rejection-verification.json`, parent `reviews/C016.json`; ignored
**116-file** `analysis/offline-rejections/C016/`, board `preparation/v3/comparison.png`,
journal `C016-offline-rejection-archive-intent.json`. Источники, published receipts/
catalog и build06 не изменены. Нет C016 consent/document/MCP/offer/publication/Undo,
нового shared staged-domain/native или runtime-profile acceptance.

### C017: source reduction воспроизводим, художественного winner нет

Прямое ORIGINAL-derived reduction проверено offline: pinned C005 decoded cache,
border-connected exterior removal, disclosed material heuristics, uniform whole
crop fit и native coverage. Не новый decoder/import tool и не STYLE sampling.
S_CLEAN_MAJORITY теряет expression, T_CLEAN_OWNER перегружает face/shoes ink,
U_SOFT_CONTOUR сохраняет occupancy и смягчает ink, но не решает anatomy/grasp.
Parent открыл saved final/automatic boards: **NO WINNER**, no selection/promotion.

Одна human-located source leg-gap annotation `[382,538]` с flood removal 713 pixels
раскрыта отдельно от automatic processing; ручных native edits нет. Все native32×32,
454 opaque/570 zero-transparent pixels, S/T 11 colors, U 14. Между S/T — 95 RGBA
changes, T/U — 117, одинаковая silhouette. Exact source reproduction и ownership
не устанавливают likeness, gentle smile, rounded grip или качество footwear.

Independent **125-file** hashes/sizes/mtime preservation, `reduce.py check`, fresh
source reconstruction и отдельные PNG/pixel/presentation oracles — PASS. Proof
`C017-offline-rejection-verification.json`, parent `reviews/C017.json`; ignored
**130-file** `analysis/offline-rejections/C017/`, board
`preparation/final/comparison.png`, raw controls
`preparation/automatic/automatic-contact.png`; journal
`C017-offline-rejection-archive-intent.json`. Inputs, published receipts/catalog и
installed build06 неизменны. Нет C017 consent/document/MCP/offer/publication/Undo,
нового shared staged-domain или runtime-profile acceptance. Owned R009 закрыт
native `finish` после revoked C013 scope; старое согласие не продлевается.

### C018: planes и feature repairs не дали целостного улучшения

Parent сравнил saved board и actual native B: A_SOURCE_PLANES сохраняет точные T
occupancy/materials, но authored cobalt clusters не избавляют от stepped cap/band.
B_FEATURE_REPAIR сохраняет A crown и вносит 103 semantic coordinate changes,
из них 102 visible RGBA, два additions/одно removal. Nose-role retag с тем же RGBA
не посчитан новым видимым пикселем. Более ясные eye/footwear materials не решают
nose/smile, rounded grip/diagonal cone и форму обуви. **NO WINNER**, no selection.

Independent **68-file** hashes/sizes/mtime preservation, read-only art audit,
manual recipe replay и отдельные PNG/raw/presentation oracles — PASS. A — 454
opaque/570 zero-transparent pixels/26 colors; B — 455/569/24, native32×32, до
10 roles/трёх tones, binary alpha. Offline colored two-cell checker отличается
от runtime grayscale/four-cell presentation. Proof
`C018-offline-rejection-verification.json`, parent `reviews/C018.json`; ignored
**73-file** `analysis/offline-rejections/C018/`, board
`preparation/study01/comparison.png`; journal
`C018-offline-rejection-archive-intent.json`. Source/runtime и published receipts/
catalog не изменены. Нет C018 driver/consent/document/MCP/offer/publication/Undo,
нового shared staged-domain/native или runtime-profile acceptance.

### C019/C020: локальные gains не складываются в winner

Parent открыл saved C019/C020 boards и actual B/PF native32, ORIGINAL/STYLE,
HANDOFF/REVIEW. C019 A_HOOKED_LOCK/B_OPTICAL_SWEEP меняют только upper16 C018 B:
широкая bright cap band исчезла, B eye круглее и nose отделён от blue bridge.
Но angular hook/rear taper, tiny diagonal nose/weak smile и inherited coarse
grasp/footwear остаются. B может быть experimental lineage base, не выбором.
C020 независимо от C019 проверяет palm/cone P, footwear F и их exact union PF.
Тёплая cone diagonal немного яснее, fist всё ещё boxy; F/PF shoes тяжелее и
угловатее. **Оба NO WINNER**, selection/live nomination null, no promotion.

Independent `audit_c019_c020.py` без artist-generator imports воспроизвёл C019
sequential operations и C020 manual spans/union. Production PNG decoder/raw/rows,
every exact8 pixel, feature crops, background/true32 и coordinate/palette checks
— PASS, как и read-only child verifiers. C019 **63 files**: A 464 opaque/560
zero-transparent pixels/24 colors/145 visible changes; B 458/566/24/150,
lower16 symbols/RGBA и palette точны. C020 **106 files**, numbered study95:
BASE 455/569/24, P 455/569/25, F 467/557/23, PF 467/557/24; 0/14/41/55 visible
changes, exact upper16/ice/scopes. Все native32×32/binary alpha/zero exterior.
C019 ORIGINAL crops используют disclosed prior C005 decoded cache; STYLE не
копировался в artwork. C020 true32 panels — реальные 192×32 с transparent gaps.

Proofs `C019-offline-rejection-verification.json` и
`C020-offline-rejection-verification.json`, parent `reviews/C019.json`/
`reviews/C020.json`. Ignored **68-file** `analysis/offline-rejections/C019/`, board
`preparation/comparison.png`; **111-file** `analysis/offline-rejections/C020/`, board
`preparation/study01/comparison.png`; оба archive-intent journals —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`. Source SHA256/size/mtime, external
pins, все archived hashes, 11 published candidates/2075 collected files/catalog
и installed/committed build06 сохранены. Нет новых driver/consent/document/MCP/
offer/publication/Undo, shared staged-domain/native или runtime-profile acceptance;
art integrity не подменяет artistic approval или доказательство production defect.

### C021: lower-body redesign отклонён

Parent открыл ORIGINAL/STYLE, saved board, оба actual native32 и HANDOFF/REVIEW.
C021 A_GESTURE яснее показывает cone, но fist остаётся flat и footwear дробится.
B_GESTURE добавляет glove mass, не убедительный wrap; shoes angular/patchy.
Оба сохраняют exact C019 B upper16 с неудачными head/eyes/nose/smile. Освобождение
occupancy/material ownership и больше правок не дали whole-character winner.
Parent `reviews/C021.json`: **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**,
selected study/live nomination null, target/user approval false.

Independent `audit_c021.py` без artist-generator imports — **PASS**: literal span
replay, полные semantic/visible deltas, production-decoded PNG/raw/rows/palette,
binary alpha/zero exterior, every NN/matte/crop pixel, true32 strips и board art
blocks; большие inspection PNG проверены отдельным bounded parent decoder,
production limit не менялся. Read-only `run.py audit`/`verify.py audit` — PASS.
**123 preparation files/55 protected external files** сохранили SHA256/size/mtime.
A — 460 opaque/564 transparent/24 colors, 100 semantic/visible changes, 65 role
changes, occupancy +10/−8; B — 467/557/24, 113 changes, 75 role changes, +15/−6.
A/B отличаются на 43 visible cells; upper16/ice/palette точны. Native32×32;
root true32 strips — реальные 192×32. ORIGINAL display — verified disclosed C005
cache crop, не новый JPEG decode; STYLE visual-only, не artwork source.

Proof `C021-offline-rejection-verification.json`; ignored **129-file** archive
`analysis/offline-rejections/C021/`, board `preparation/comparison.png`; parent
proof/review/audit/utility/log отдельно. Journal
`C021-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
11 published candidates/2075 collected files, 11 provenance receipts/catalog и
installed/committed build06/guide source сохранены. Нет C021 live nomination,
driver/context/consent/MCP/offer/publication/Undo или нового runtime profile;
poor art не объявлен production defect, проверки не означают artistic acceptance.

### C022: blank-grid large clusters отклонены

Parent открыл actual ORIGINAL/STYLE JPEGs, saved board, оба native32 и HANDOFF/
REVIEW. Более цельные red toes и simpler color masses не решили angular eyes,
неясный nose, ступенчатый pink mouth и слишком vertical crossed arm. Palm всё ещё
block-like, grasp неестественен; heavy flat soles/stepped straps не выглядят rounded.
B даёт больше eye white, не убедительный gentle expression. Parent
`reviews/C022.json`: **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selected study/
live nomination null, target/user approval false. Fresh construction не winner.

Independent `audit_c022.py` без artist-generator imports — **PASS**: saved blank-grid
segments, layer order и полные per-cell operations сверены с безопасно прочитанными
AST literals; независимый production PNG decoder проверил PNG/raw/rows/alpha.
Все exact NN/matte/crop pixels, true32 blocks, board character/crops и reference
presentation совпали; large inspection PNG используют отдельный bounded parent
decoder без изменения production limit. Read-only `study.py audit` — PASS;
creation modes не повторялись, artist bytes/mtime/modes/inventory сохранены.
**70 preparation files/10 protected external inputs**, все hashes/size/mtime точны.
A — **511 opaque/513 zero-transparent/18 colors**, B — **522/502/18**; обе от blank,
не C019 lineage. Между ними 180 visible differences, не quality score. Native
transparent32×32; ORIGINAL — verified disclosed C005 cache crop, не новый JPEG
decode; STYLE отдельно visual-only, rejected C019 B только labelled comparison.

Proof `C022-offline-rejection-verification.json`; ignored **77-file** archive
`analysis/offline-rejections/C022/`, board `preparation/comparison.png`; parent
review/proof/audit/helpers/log отдельно. Journal
`C022-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
11 published candidates/2075 collected files, 11 provenance receipts/catalog и
installed/committed build06/guide source неизменны. Нет C022 promotion, нового
driver/context/consent/MCP/offer/publication/Undo или runtime profile; poor art
не объявлен production defect, integrity не artistic acceptance.

### C023: geometric ownership отклонён

Parent открыл actual ORIGINAL/STYLE JPEGs, saved board, оба native32 и HANDOFF/
REVIEW. A теряет hook/тонкие границы и соединяет white fills; B возвращает часть
контуров и crossings, но сохраняет angular face, неясный nose/smile, blocky grasp
и awkward geometric shoe seams. Улучшение отдельных границ не даёт убедительного
whole-character winner над rejected C022 B. Parent `reviews/C023.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selection/live nomination null,
target/user approval false. И curved primitive names не artistic evidence.

**40 source-space primitives/95 cubic/17 quadratic segments/13 landmarks**;
прямые 49 subpoints ×1024 final cells, не larger artwork raster или bitmap
classification. A выбирает symbol majority при occupancy >=17/49, tie по z;
sampled coverage не exact analytic area. B — один **63-cell** native optical pass
после A review, immutable model/rules/A, occupancy +1/−1. A — **463 opaque/561
zero-transparent/14 used colors**, B — **463/561/15**; transparent native32×32.

Independent `audit_c023.py` — **PASS**, без artist-module imports: AST data model,
отдельный iterative curve evaluator, все 50176 visibility samples/1024 ownership
decisions и literal B operations/evidence/deltas точны. Production PNG decoder
независимо сверил PNG/raw/rows/alpha и every NN/matte/crop pixel; board art/reference
blocks проверены parent, entire board — reviewed child `study.py audit` PASS.
Большие inspection PNG читаются отдельным bounded decoder без изменения art limit.
**81 preparation files/7 protected external inputs**, все hashes/size/mtime и
sealed modes/attributes/inventory сохранены. C022 preparation тоже неизменён.
ORIGINAL display — exact disclosed C005 cache crop, не новый JPEG decode; STYLE
отдельный pinned cached display без art/palette/model transfer.

Proof `C023-offline-rejection-verification.json`; ignored **88-file** archive
`analysis/offline-rejections/C023/`, board `preparation/comparison.png`; parent
review/proof/audit/helpers/log отдельно. Journal
`C023-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
11 published candidates/2075 collected files, 11 provenance receipts/catalog и
installed/committed build06/guide source сохранены. Нет C023 promotion или нового
driver/context/consent/MCP/offer/publication/Undo/runtime profile; poor art не
production-defect claim, проверки не artistic acceptance.

### C024: material/feature graph прошёл, художественный результат — нет

Parent открыл actual JPEGs ORIGINAL/STYLE, board, оба native32 и HANDOFF/REVIEW.
Six-cell B возвращает маленький warm crossing, но angular eyes, слабые nose/smile,
hard grasp и geometric cuff/strap/toe seams сохраняются. Нет убедительного
whole-character winner. Parent `reviews/C024.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selection/live nomination null,
target/user approval false.

Byte-identical **unapproved C023 model/evaluator/palette**; material → primitive
family → tone на direct final-cell samples, не bitmap boost/art resize. Graph
14 nodes/11 relations и rules/anchors зафиксированы до A. A честно сохраняет
`warm_arm_into_palm` failure: arm identity есть, warm tone нет. B — один **six-cell**
pass (две arm и четыре palm-edge cells), model/rules/A/silhouette неизменны;
**все 16 B graph checks проходят**, включая coarse white-core row-width test.
Это не gentle expression, отдельный nose/smile, округлый хват или artistic acceptance.

Independent `audit_c024.py` — **PASS**: parent source geometry повторяет 50176
samples, отдельный пересчёт 1024 material/feature/tone groups и chosen tones
**given saved source-supported reservations**, graph pass booleans, literal B
operations/evidence/full deltas. Parent **не re-optimizes reservation algorithm
independently**; exact reservations повторяет reviewed child. Production PNG
decoder сверил PNG/raw/rows/alpha и every NN/matte/crop pixel; board art/reference
blocks проверены parent, entire board и full allocation replay — child audit PASS.
Большие inspection PNG читает отдельный bounded decoder без изменения art limit.
**96 preparation files/10 protected external files**, все hashes/size/mtime и
sealed modes/attributes/inventory сохранены. A/B по **462 opaque/562 zero-transparent,
15 colors**, шесть visible changes, alpha exact; native transparent32×32.
ORIGINAL inspection — disclosed C005 cache crop, не новый JPEG decode; STYLE —
separate pinned C016 display, не palette/art/model transfer. C023 preparation exact.

Proof `C024-offline-rejection-verification.json`; ignored **104-file** archive
`analysis/offline-rejections/C024/`, board `preparation/comparison.png`; parent
review/proof/audit/helpers/log отдельно. Journal
`C024-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
11 published candidates/2075 collected files, 11 provenance receipts/catalog и
installed/committed build06/guide source сохранены. Нет C024 promotion или нового
driver/context/consent/MCP/offer/publication/Undo/runtime profile; poor art не
production-defect claim, graph pass не художественная приёмка.

### C025: manual face-led whole character — NO WINNER

Parent открыл actual ORIGINAL/STYLE JPEGs, saved ORIGINAL/A/B board, оба native32
и HANDOFF/REVIEW. B чуть улучшает white margins/green, mouth length, hook endpoint,
cone exposure и staggered shoe whites. Но cap-like forehead с яркой полосой, mask-
like eyes, square-ended nose/неубедительная smile, blocky grasp и slab-like cuffs/
straps/toes остаются. Whole character squat/wide, не убедительный winner. Parent
`reviews/C025.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selection/
live nomination null, target/user approval false.

Ровно A/B: A authored literal native coordinate runs от blank grid, sealed **до**
первого actual inspection; B — одна **62-cell** refinement без переписывания A.
Предыдущие art/models/rows, C023 helper и optional C024 comparison **не читали**.
Нет vector/bitmap/optimizer path. Palette authored, не STYLE-sampled: **14/15 opaque
colors** A/B, только новый третий red tone для двух B toe highlights; прежние tuples
exact, ≤3 tones/material. Это не новая algorithmic method; C022 остаётся rejected.

Independent `audit_c025.py` — **PASS**: AST literal runs → blank-grid A и exact
62 before/after/reason B operations; PNG/raw/rows/palettes/binary alpha/zero exterior,
every NN/matte/crop pixel и board art/reference/contact tiles. Production decoder
art bound не менялся; большие inspection PNG читает отдельный bounded decoder.
Reviewed child `audit.py` — PASS: entire labelled boards, все **30 PNG assets**,
seals и final manifest. Контактный clear tile composited на light canvas, clear
native PNG сохраняет alpha. **58 preparation files/5 protected external inputs**,
все hashes/size/mtime/modes/attributes/inventory unchanged, audit writes zero.
A **531 opaque/493 transparent/14 colors**, B **530/494/15**, bounds `[4,1,28,31]`,
ровно 62 visible changes/одна occupancy removal. Native transparent32×32, большие
views exact NN only. Actual JPEGs открыты; ORIGINAL — disclosed C005 inspection
cache crop без fresh JPEG-equivalence claim, STYLE — separate verbatim C016 display,
не palette/art input. Five explicit pins не доказывают полную runtime dependency closure.

Proof `C025-offline-rejection-verification.json`; ignored **66-file** archive
`analysis/offline-rejections/C025/`, board
`preparation/inspection/ORIGINAL_A_B_board.png`; parent review/proof/audit/helpers/
log отдельно. Journal `C025-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C024 preparation, 11 published candidates/2075 collected files, 11 provenance
receipts/catalog и installed/committed build06/guide source сохранены. Нет C025
promotion/driver/context/consent/MCP/offer/publication/Undo/runtime profile;
poor art не production-defect claim, integrity не художественная приёмка.

### C026: forehead strip уменьшена, whole-character winner нет

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled ORIGINAL/rejected BASE/A/B
board, оба native32, HANDOFF/REVIEW и pre-B intent. A убирает broad light forehead
band, но curl, eye/muzzle boundary и near eye остаются angular/mask-like. Separate
трёхпиксельный nose и warm smile corner не передают gentle expression. B усиливает
detail contrast, не geometry; inherited blocky grasp/slab footwear и squat/wide
силуэт сохраняются. Parent `reviews/C026.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**, selection/live nomination null,
target/user approval false.

Ровно A и одна B refinement на rejected C025 B: manual top16 literal rows,
**60/61** visible BASE changes, ровно **5 A→B** `n→d` detail-color changes.
Bridge marks `(8,11),(10,11)` отдельно от nose `(5,12),(6,13),(7,13)`;
author-chosen `d=[23,31,52,255]`, old palette tuples exact. A/B sealed до actual
review, A не переписан; никакого source raster fit/geometry optimizer/hidden trial.

Independent `audit_c026.py` — **PASS**: AST literal rows и added-color declaration
replay без artist imports; PNG/raw/rows/palette/alpha, every NN16/matte/crop pixel,
complete BASE/A/B deltas и board art/reference/face/contact tiles. Reviewed child
audit reconstructs entire labelled boards. Production art decoder bound unchanged;
inspection PNG — separate bounded decoder. **Lower16 symbols/RGBA, полный ice
coordinate-symbol-RGBA set, silhouette и old tuples independently exact**.
**72 preparation files/11 explicit external inputs**, full hashes/metadata/inventory
unchanged, zero audit writes/pycache. A/B **530 opaque/494 transparent**,
bounds `[4,1,28,31]`, **15/16 opaque colors**; five recolors не likeness score.
Native transparent32×32, enlargements exact NN only. Clear board tiles на light
backing, clear native PNG transparent. Actual JPEGs открыты; ORIGINAL display —
disclosed C005 cache crop без fresh JPEG-equivalence claim, STYLE — separate
verbatim C016 display, не art/palette input. Eleven pins не full dependency closure.

Proof `C026-offline-rejection-verification.json`; ignored **81-file** archive
`analysis/offline-rejections/C026/`, board
`preparation/inspection/ORIGINAL_rejected_BASE_A_B_board.png`; parent review/proof/
audit/helpers/log отдельно. Journal `C026-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C025 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет promotion/driver/context/
consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не меняет прошлые rejection verdicts.

### C027: 22×31 composition не означает likeness; B scoop regression сохранён

Parent открыл actual ORIGINAL/STYLE JPEGs, ORIGINAL/A/B board, оба native32 и
handoff/review. Taller occupied **22×31**, unequal white/green openings, два rear
points и leg clearance — local gains. Но expression rigid, curl/eye/muzzle/nose
angular, arm/grasp schematic, footwear block-like. B уменьшает brown mouth corner
и достраивает нижнюю glove curve, но **делает scoop staircase/wedge**. Parent
`reviews/C027.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**;
selection/live nomination null, target/user approval false. Нельзя объявлять 29
изменений улучшениями или автоматически объединять rejected variants.

Ровно manual A из fixed pre-A source-landmark plan и одна predeclared **29-cell B**
correction после frozen-A review; оба sealed до image review. Source-plan и B-intent
seals сохранены, palette exact; B occupancy **+1/−2**. Нет bitmap classifier,
curve/coverage/graph optimizer или hidden trial. No earlier candidate art reads —
artist disclosure, не parent historical telemetry certification. 22×31 bbox не
likeness score; прошлые manual/geometric rejections и отсутствие novelty claim сохранены.

Independent `audit_c027.py` — **PASS**: literal JSON scanlines from blank без artist
imports, все B coordinate/token/RGBA deltas, PNG/raw/rows/palette/alpha, every NN/
matte/crop pixel и board art/reference/native-background tiles. Reviewed child
`audit.py --final` проверяет entire labelled boards. Production art decoder bound
unchanged; большие PNG — отдельный bounded inspection decoder. **71 preparation
files/6 explicit external inputs**, full hashes/metadata/file-directory inventory
unchanged, zero audit writes/denied effects/pycache. **35 PNGs**: 2 art, 28 views/crops,
5 presentation. A **476/548**, B **475/549** opaque/transparent, оба **16 opaque
colors**, exclusive bounds `[5,0,27,31]`, size22×31. Это integrity, не art score.

Native transparent32×32, enlargements exact integer NN only. Actual JPEGs открыты;
ORIGINAL display — disclosed C005 cache crop без fresh JPEG equivalence, STYLE —
separate exact C016 display, не art/palette input. Six pins не full OS/runtime
closure, read-only/local hashes не tamperproof storage.

Proof `C027-offline-rejection-verification.json`; ignored **80-file** archive
`analysis/offline-rejections/C027/`, board `preparation/boards/ORIGINAL_A_B.png`;
parent review/proof/audit/helpers/log отдельно. Journal
`C027-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C026 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет promotion/driver/context/
consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не меняет прошлые verdicts.

### C028: local arm direction не решает grasp; B cone separation сохранён

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled BASE/A/B board, оба native32
и handoff/review. На **rejected C027 A** arm direction яснее и glove contiguous;
B локально уменьшает square corner. Но crossing stiff, white fist angular bulb,
rear hand omitted, cool crease chip-like. B добавляет clear space у слабого cone tip
и усиливает его detached appearance. Inherited rigid face/brown mouth corner,
square scoop и block shoes не исправлены. Parent `reviews/C028.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selection/live nomination null,
target/user approval false. Local contour preference не selection, пять edits не
пять улучшений и не основание автоматически объединять rejected variants.

Ровно manual A и одна predeclared **5-cell B** после frozen-A review, seals до
image reviews. Exact BASE reproduction — не третий authored output. Изменения
только y15..22 вне ice; rows0..14/23..31, **все15 C/D ice coordinate-symbol-RGBA**
и palette tuples exact, без новых цветов. C027 B wedge regression не унаследован;
frozen features не approved art. Это controlled revisit C020/C021 body failures
при другой composition, не novelty/classifier/coverage/graph search или обещание.

Independent `audit_c028.py` — **PASS**: literal JSON replay без artist imports,
полные BASE/A/B deltas, PNG/raw/rows/palette/alpha, every NN/matte/crop pixel,
frozen rows/full ice/bbox и board art/reference/native-background tiles. Reviewed
child `audit.py --final` дополнительно reconstructs complete labelled boards;
zero-write/denied-effects PASS. Production art decoder bound не менялся; большие
PNG проверены separate bounded inspection decoder. **81 preparation files/15
external inputs**, hashes/metadata/full file-directory inventory unchanged, pycache
нет. **36 PNGs**: 2 art, 28 views/crops, 2 BASE presentation, 2 references, 2 boards.
BASE deltas **47/48**, A→B **5**; A **476/548**, B **474/550** opaque/transparent,
оба **16 opaque colors**, exclusive bounds `[5,0,27,31]`, size22×31 — не art score.

Native transparent32×32, enlargements exact integer NN only. Actual JPEGs открыты;
ORIGINAL — disclosed C005 crop, STYLE — separate C016 display, не art/palette input.
Нет fresh JPEG/cache equivalence или independent historical read-telemetry claim.
Fifteen pins не full OS/stdlib closure; read-only/local hashes не tamperproof storage.

Proof `C028-offline-rejection-verification.json`; ignored **90-file** archive
`analysis/offline-rejections/C028/`, board
`preparation/boards/ORIGINAL_REJECTED_BASE_A_B.png`; parent review/proof/audit/helpers/
log отдельно. Journal `C028-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C027 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет promotion/driver/context/
consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не меняет прошлые verdicts.

### C029: separate nose — local gain, pointed eye/muzzle — всё ещё rejection

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled BASE/A/B board, оба native32
и handoff/review. На **rejected C028 A** A отделяет two-cell nose от blue bridge,
убирает straight highlight cap и brown mouth corner. Но near eye slab-like, green
chunky, muzzle shelf плоский, nose rectangular dash. B сужает green/tapers cheek,
но даёт pointed white eye tip и abrupt muzzle corners. Fixed square scoop,
angular grasp/cone и block shoes не исправлены. `reviews/C029.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**; selection/live nomination null,
target/user approval false. Шестнадцать edits не шестнадцать improvements.

Ровно manual upper16 A и одна predeclared **16-cell B** после frozen-A review,
seals до image reviews. Exact BASE reproduction — не третий authored output.
Lower16 symbols/RGBA, **все15 C/D ice coordinate-symbol-RGBA**, **17 palette entries
и palette bytes** exact; новых цветов нет. Upper silhouette не frozen: **11 alpha
cells** отличаются от BASE. Shape freedom отличает контроль от C026 recolors,
но это revisit C019/C026 failures, не novelty или обещание likeness.

Independent `audit_c029.py` — **PASS**: literal JSON replay без artist imports,
exact BASE, все85/89/16 token/RGBA deltas и16 B operations, PNG/raw/rows/alpha,
every NN/matte/crop pixel, lower16/full ice/palette, board art/reference/native
tiles, seals/manifests/full inventory. Reviewed child `audit.py --final` проверил
complete labelled boards; read-only/unchanged inventory PASS. Его один synthetic
write-guard denial ожидаем, это не actual write attempt. Decoder art bound unchanged;
large inspection PNG проверены separate bounded decoder.

**87 preparation files/12 explicit external inputs плюс отдельно pinned runner**,
**41 PNGs** decoded/replayed, hashes/metadata/full inventory unchanged. BASE deltas
**85/89**, A→B **16**; оба **467 opaque/557 transparent**, **15 used opaque colors**,
exclusive bounds `[5,0,28,31]`, size23×31 — не art score. Все17 palette entries
сохранены, включая unused former mouth color. Native transparent32, NN inspection-only.

Initial clipped STYLE labels сохранены в `boards/STYLE_LABEL_FAILURE.png`;
`STYLE_BOARD_REPAIR.json` описывает presentation-only repair, не sprite rerender.
Actual JPEGs открыты, C005 ORIGINAL/C016 STYLE caches disclosed inspection-only:
нет fresh JPEG equivalence, artwork/palette transfer или certified historical
read telemetry. Local read-only/hash seals не tamperproof storage. Первый parent
check остановился до proof/log writes из-за mixed spaced/compact scanlines;
исправлен только parent parser, artist/production unchanged. Это не runtime defect.

Proof `C029-offline-rejection-verification.json`; ignored **96-file** archive
`analysis/offline-rejections/C029/`, board
`preparation/boards/ORIGINAL_REJECTED_BASE_A_B.png`; parent review/proof/audit/helpers/
log отдельно. Journal `C029-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C028 preparation, 11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет promotion/driver/context/
consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не пересматривает прошлые verdicts.

### C030: whole-character rebuild отклонён; local scoop/strap gains не winner

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled A/B board, оба native32,
`HANDOFF-final.md` и review. B закрывает cyan scoop и улучшает strap continuity,
но mask-like eyes, angular muzzle/weak nose-smile, upright tan arm и geometric
mitten/grasp не стали убедительными. Удаление highlight уплощает blue head;
feet остаются broad/slab-like. `reviews/C030.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**, selection/live nomination null,
target/user approval false. **82 edits** не означают82 improvements.

Ровно fresh manual whole-character A from blank и одна declared **82-cell B**
после frozen-A review, seals до image reviews. Silhouette/face/scoop/grasp/footwear
unlocked вместе; prior candidate art/rows/recipes/models не reused. C025 pure helper
и C005/C016 inspection resources disclosed отдельно. A/B palette exact; B использует
ранее unused tuple, не добавляет цвет. Это deliberate revisit failed manual studies,
не novelty, classifier/coverage/graph optimizer или обещание успеха.

Independent `audit_c030.py` — **PASS**: literal JSON manual-run replay без artist
imports, все82 B coordinate/token/RGBA/reason deltas, PNG/raw/rows/palette/alpha,
каждый NN/matte/crop pixel, board art/reference/native tiles, stage chronology,
оба manifests/full inventories. Reviewed child `audit-final.py` reconstructs complete
labelled boards; local/external entry–exit metadata unchanged. Не whole-machine
write attestation. Production art decoder bound unchanged; large inspection PNG
проверены separate bounded decoder.

**67 preparation files/6 explicit external inputs**, runner включён; hashes/metadata/
full inventory unchanged. **30 PNGs**:8 native backgrounds (включая2 authored clear),
8 whole NN12 views,12 crops,2 boards. A **539 opaque/485 transparent**, **16 used
opaque colors**; B **538/486**, **17 colors**, exclusive bounds `[5,1,29,31]`, size24×30.
Это measurements, не likeness score. Transparent native32; exact NN inspection-only.

Authoritative final files — `HANDOFF-final.md`, `audit-final.py`, `manifest-final.json`
(66 records/67 files). Исторические handoff/audit/manifest retained; все62 original
records exact. Initial audit failure — ordering-only: Windows Path против string
sorting. Keyed comparison исправлен отдельно, read-only evidence/sprites не менялись.
Pre-output STYLE subtitle-boundary failure retained в `presentation-initial-failed.py`
с `presentation-repair.json`, без board write или sprite rerender; initialization
quoting/encoding stops были до art effects. Actual JPEGs открыты, caches inspection-only,
без fresh JPEG equivalence, STYLE art/palette transfer или independently certified
read telemetry. Local seals не tamperproof storage. Первый parent check остановился
до proof/log writes: string вместо `Path` для inspection decoder; исправлен caller,
не artwork/production. Это не runtime defect или дополнительный trial.

Proof `C030-offline-rejection-verification.json`; ignored **76-file** archive
`analysis/offline-rejections/C030/`, board `preparation/boards/comparison.png`;
parent review/proof/audit/helpers/log отдельно. Journal
`C030-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C029 preparation,11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет promotion/driver/context/
consent/MCP/offer/publication/Undo/runtime profile или production-defect claim;
integrity не artistic acceptance и не пересматривает прошлые verdicts.

### C031: selective contours отклонены; strict trial failure отдельно от saved integrity

Parent открыл actual ORIGINAL/STYLE JPEGs, labelled A/B board, оба native32,
`HANDOFF.md` и review. B локально уточняет cone diagonal/cuff separation, но green
eyes читаются bars, nose теряет separate identity, expression слабый. Angular
forearm/fist и flat toes не дают rounded source likeness. `reviews/C031.json` —
**OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**, selection/live nomination null,
target/user approval false. **104 edits** не означают104 improvements.

**Strict no-hidden-complete-buffer protocol FAIL:** до sole saved A render validation
собрала unsaved/unopened complete RGBA draft, затем cuff spacing исправили. Это
extra complete intermediate, даже без persisted PNG. Два sealed outputs и A=1/B=1
saved render counts не подтверждают strict two-trial compliance. Selection явно
ставит `strict_no_hidden_complete_buffer_compliance_claimed:false`; parent proof/
review — `strict_no_hidden_complete_buffer_protocol_pass:false`. Transient draft
независимо не recoverable; это disclosed protocol exception/failure, не выданная
задним числом проверка отсутствия drafts. Ранний «only complete A» note retained,
но superseded explicit disclosure. Saved-artifact PASS не отменяет failure.

Persisted A — manual literal spans from blank; B — одна predeclared104-cell correction
после frozen-A review, palette unchanged, stage seals до reviews. C030 art/recipe/model
не used; negative historical-read claims не independently witnessed telemetry.
C025 pure helper и C005/C016 inspection resources disclosed отдельно, не artwork sources.

Independent `audit_c031.py` — **saved-artifact PASS**: literal JSON span/B declaration
replay без artist imports, все104 coordinate/token/RGBA/reason changes, PNG/raw/rows/
palette/alpha, каждый NN/matte/crop pixel, inspection/board artwork/reference/native
tiles, chronology/seals/manifest/full inventories. Reviewed child `cycle.py audit`
reconstructs complete labelled boards; local/external entry–exit metadata unchanged.
Нет whole-machine write/read attestation, strict trial или artistic acceptance.
Production art decoder bound unchanged; large inspection PNG — separate bounded decoder.

**61 preparation files/6 explicit external inputs**, interpreter включён; metadata/
inventory exact, manifest60 self-excluded records. **38 saved PNGs**; child44 reconstructed
artifacts включает non-PNG stage records/boards, не44 PNGs. A **545 opaque/479 transparent**,
**18 used colors**; B **534/490**, **17 colors**, exclusive bounds `[6,0,30,32]`, size24×32.
Palette unchanged; measurements не likeness score. Transparent native32; exact NN
inspection-only. Presentation repairs0, path-string sorting check PASS. Actual JPEGs
открыты, caches inspection-only; без fresh JPEG/cache equivalence, STYLE artwork/
palette transfer или tamperproof remote-storage claims.

Proof `C031-offline-rejection-verification.json`; ignored **70-file** archive
`analysis/offline-rejections/C031/`, board `preparation/boards/comparison.png`;
parent review/proof/audit/helpers/log отдельно. Journal
`C031-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_ONLY`, все archived hashes проверены.
C030 preparation,11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source unchanged. Нет promotion/driver/context/
consent/MCP/offer/publication/Undo/runtime profile или production-defect claim.
Saved integrity PASS, strict protocol FAIL и artistic rejection сохраняются раздельно.

### C032: одна rejected A; mandatory metadata FAIL не переименован в PASS

Parent actual review: vertical irises лучше bars, но eyes остаются rectilinear/staring,
nose — blocky dash, smile — blunt brown bar. Glove occludes почти весь cone, отдельные
orange/pale flecks не дают source-like rounded grasp; arm/body fragmented, toes flat,
head rigid. `reviews/C032.json` — **OFFLINE_REJECTED_NO_SELECTION_NOT_TARGET**;
selection/whole nomination null, target/user approval false. После A работа остановлена:
**B не объявлен/не rendered**, `B NOT RUN` — label на board, не второй authored sprite/BASE.

Fresh authored manual plan:263 spans from blank, interval/overlap metadata-only
preflight до composed image, fixed pre-A seal, attempt-start и native-before-review
seal. A=1/B=0 согласуется с saved declarations/chronology. Hidden draft не reported,
но отсутствие transient intermediates независимо saved seals не доказывают. Earlier
candidate art/recipes/layout/palettes не sources; это manual retry, не algorithmic novelty.

Independent parent `audit_c032.py` — **saved/count integrity PASS** без artist imports:
AST plan/spans и полный delta от transparent canvas, PNG/raw/rows/palette/alpha,
каждый NN/matte/crop pixel, board art/reference tiles, seals/chronology/manifest.
Reviewed child `audit.py` проверяет complete labelled-board pixels. Production art
decoder bound не менялся; large saved inspection PNG — separate bounded decoder.

**Aggregate audit pass=false; mandatory expanded metadata unchanged — FAIL.** Child
final audit завершён с **exit2**; parent также наблюдает `st_atime_ns` changes при
reads. Stable SHA256/bytes/mtime/mode/attributes не означают full metadata equality.
Timestamps не восстановлены, filesystem policy не менялась, failed requirement не
waived. Оба pre-seal failures и original auditors сохранены. Первый stop не даёт
exact changed field; second diagnostic/final/parent runs указывают atime. Раздельный
pixel PASS перед failing exit не является overall protocol acceptance.

Preparation exceptions тоже retained: optional exact C016 cache отсутствовал;
первый PowerShell script получил execution-policy refusal, artist сообщил retry с
**process-scoped Bypass**. Это отдельное exception, не endorsed success или permission
повторять bypass. Parent такой retry не выполнял. Render/presentation failures0;
audit repair не добавил creative trial. Explicit input pins7: actual JPEGs, C025 pure
helper, C005 ORIGINAL inspection raw, Python/PowerShell и System.Drawing assembly;
не exhaustive whole-machine read/write telemetry.

**57 read-only preparation files**, manifest56 self-excluded records; **16 PNGs**:
six standalone full-character views включая sole authored A, six crops, four boards.
One creative trial reported, не six. A **496 opaque/528 transparent**, **19 used
opaque colors**, exclusive bounds `[5,1,27,31]`, size22×30. Transparent native32;
NN16 inspection-only, measurements не likeness score. Actual JPEGs parent открыл;
ORIGINAL board из disclosed C005 cache, STYLE separate in-package reference decode.
Нет fresh ORIGINAL JPEG/cache equivalence claim, STYLE art/palette transfer или
tamperproof-storage attestation.

Proof `C032-offline-rejection-verification.json`, stdout/exit в
`C032-parent-offline-check.log`; ignored **66-file** archive
`analysis/offline-rejections/C032/`, board `preparation/boards/ORIGINAL-A-B.png`.
Journal `C032-offline-rejection-archive-intent.json` —
`COPIED_AND_VERIFIED_OFFLINE_REJECTION_WITH_METADATA_FAILURE`, все hashes проверены.
C031 preparation,11 published candidates/2075 collected files, provenance/catalog
и installed/committed build06/guide source сохраняют hashes/recorded stable fields,
не access times. Нет production change/defect claim, driver/context/consent/MCP/
offer/publication/Undo/new runtime profile или художественной приёмки.

На остановке C032 новый artist не был запущен до решения пользователя об unmet
metadata condition. Этот historical FAIL и исходные доказательства остаются без
изменений; последующее проспективное решение не превращает C032 в PASS.

### C033: повтор с учётом R001-F001, последующая общая оценка — регресс

Пользователь выделил №78/79 за узнаваемость, детали и мультяшные глаза; №77 —
локально scoop/footwear; №112/113 — лицо/глаза/нос/рот. Это **feature-level praise**,
не whole-character approval. Постоянный указатель R001 и исходная обратная связь
`review-feedback/R001-F001.json` сохранены; новая пара называется **C033-A/B**,
старые №001–120 не перенумерованы. №112/113 имеют byte-identical upper16 face;
их пять различий находятся в кисти, а не в двух разных лицах.

Точная пиксельная основа — №79 / `C016/v3/C_SOURCE_ROUND/native32.png`.
`REUSE_LINEAGE.json` различает заимствованные пиксели и адаптированные идеи:
077 scoop/shoes, 078/079 silhouette/ears/eyes/pose, 112/113 face treatment.
В A предпринята попытка дополнить clipped ear, уточнены nose/smile, увеличен scoop и rear shoe;
B меняет larger-eye opening и scoop/palm. Это не автоматическая склейка деталей
и не объявление каждой правки улучшением. ORIGINAL задаёт pose/expression/overlap;
STYLE — только visual reference, не источник artwork/palette pixels. Палитра
наследуется от C016 v3 без новых tuples/retags; caches inspection-only, без fresh
JPEG/cache-equivalence claims.

Пользователь явно выбрал **«Atime отдельно (рекомендую)»** для будущих прогонов.
`C033-prospective-contract.json`: hashes/content, размер, modification times,
права/атрибуты и остальные записанные stable fields обязательны; access times —
отдельная фактическая диагностика. C032 metadata FAIL и первоначальный C033
input-copy full-metadata FAIL сохранены. M001–M003 disposable probes не отменяют
реальный failed copy. Frozen inputs — **31 read-only file**, исходные байты проверены;
времена не восстанавливались, filesystem/ExecutionPolicy не менялись, Bypass не повторялся.

Только A и один predeclared B, оба native transparent32, **446 opaque/578 transparent**,
**23 used colors**, exclusive bounds `[5,1,27,31]`. A меняет **87** видимых клеток №79;
B — **16** от A и **94** от №79. Рецепты/дельты/причины и freeze-before-review seals
сохранены. Saved chronology согласуется с двумя outputs, но отсутствие transient
creative buffers независимо не доказывает. На момент этой фиксации C034 ещё не был
запущен; последующая обратная связь и отдельный ограниченный цикл описаны ниже.

Parent открыл actual native A/B, обе actual reference JPEG copies и saved boards.
Ухо/считываемость scoop и отдельные shoe/face детали дают материал для сравнения;
ступенчатые края глаз, upright forearm и angular glove/cone overlap остаются спорными.
Зафиксированный при передаче **`OFFLINE_CANDIDATES_PENDING_USER_REVIEW`**: selection/live nomination null,
target/user approval false. Локальная польза прежних решений не отменяет прежние
whole-character rejections и не подменяет нового пользовательского выбора.

Independent parent `audit_c033.py` — saved replay/stable-field **PASS** без artist
imports: exact baseline/87–94–16 deltas, rows/raw/PNG/palette/binary alpha/zero exterior,
каждый derivative pixel и board art/reference blocks. Reviewed final child отдельно
восстанавливает полные шесть labelled boards. **101 preparation files/110 entries**,
**39 derivatives включая шесть boards**, 90 unclipped labels, восемь stage seals/78
references; input/package stable-field failures отсутствуют, atime drift отдельно.
Proof `C033-parent-verification.json`, stdout `C033-parent-offline-check.log`.
Это не whole-machine attestation, native/runtime/full/Linux/release или artistic acceptance.

Первый final audit остаётся **FAIL**: Windows case-insensitive `*SEAL.json` glob
включил `source-preseal.json` как девятый stage seal. Original engine/manifest
не изменены. Отдельный `audit_readonly_final.py --final` проверяет точные восемь
stage seals, авторитетен **`MANIFEST-FINAL.json`**; snapshot по-прежнему pinned.
Art не rerendered/changed. Первые reads до snapshot, helper-extraction stop,
interrupted empty patch и два partial label-render failures тоже disclosed/retained.

Ignored archive — **148 files** в `analysis/user-review/C033/`:101 preparation,
31 frozen inputs, contract и parent evidence. Boards:
`preparation/comparisons/USER_CHOICE.png` и `ORIGINAL_BASE_A_B.png`;
точный новый lookup — `REVIEW_INDEX.json`. Journal `C033-user-review-archive-intent.json`
имеет `COPIED_AND_VERIFIED_PENDING_USER_REVIEW`; все planned hashes проверены.
Первый archive-preflight остановился до записи: старые published directories уже
содержат **415 дополнительных `.png.import`**. Все **2075** original collected hashes
и **13** provenance/catalog pins совпали, но **старый exact inventory gate — FAIL**.
Он не waived: current namespace с extras отдельно зафиксирован/сохранён,
старые sidecars не удалялись/не менялись. Только новый review archive получил
пустой `.gdignore` перед копированием PNG. Это не новая Godot publication.

Работа только в **development**, новых веток/checkout switches нет. Координация —
append-only `<project>/addons/chat_model.txt`: 2D не редактирует claimed 3D/editor/modeling paths;
**`docs/PROGRESS.md` оставлен 3D до явного handoff**. Этот отчёт меняет только
`docs/graphics-ai-plan.md`; чужие dirty/staged файлы не включаются в 2D commit.
Production/runtime/EXE и live/MCP не менялись этим 2D-циклом.

**Последующая оценка пользователя:** стало хуже в целом; мороженое, ботинки,
руки и волосы лучше, уши по-прежнему выглядят обрезанными, глаза хуже, морда немного
хуже. Пользователь не разделил A/B и не выбрал вариант. Отдельный record —
`review-feedback/C033-F001.json`; прежние reviews/аудиты не переписаны. Ранее
заявленное исправление уха **не принято**. Ответный ограниченный C034 — ниже.
Приёмка рисования дополнительно требует
**новых изображений пользователя**, технических/визуальных проверок на них и
его **явного принятия** до следующих стадий разработки. Хороший Sonic сам по себе
этот gate не закрывает. Для будущего live по-прежнему нужны worthwhile nomination,
tested driver, fresh owned context и отдельное consent.

### C034: два ограниченных контроля лица, удачные части заморожены

После C033-F001 вместо новой переработки всего персонажа сохранена явная
экспериментальная основа **C033-A**. Это не выбор пользователя между C033-A/B.
Редактируемая маска лица — x5–15/y8–15; отдельная ушная проба состоит только из
трёх объявленных spans на y2–4/x6–9. Всё вне объединения масок **byte-identical**
основе: scoop/мороженое, руки, обувь, тело, crown/rear hair; в частности все
y>=16 и x>=16. Синий bridge/brow внутри лицевой маски является частью опыта,
а не ошибочно заявленной полностью замороженной причёской.

- **C034-A:** адаптация точной topology №112 в существующую палитру; **26**
  видимых изменений от C033-A, **452 opaque/572 transparent**.
- **C034-B:** восстановление точной лицевой маски №79 с тем же ушным опытом и
  телом; **39** видимых изменений от A, **32** от C033-A,
  **449 opaque/575 transparent**. Это контроль восстановления, не новая A-правка.

Только A и один B, оба transparent native32; палитра без новых tuples. Declarations
предшествуют сборке новых полных grids, seals — visual review; A parent review
предшествует B. Saved chronology не доказывает отсутствие transient history.
Номера R001 не менялись. ORIGINAL задаёт anatomy/expression; STYLE не переносился
в artwork/palette, inspection cache не объявляется fresh JPEG decode/equivalence.

Parent открыл actual native/NN A/B и оба новых boards. A сохраняет angular
eye/bridge и fragmented muzzle; B возвращает отличимое решение №79, но flat
muzzle/крупные white-green массы остаются спорными. Ушная проба может по-прежнему
читаться как жёсткий срез/блок: **ears resolved=false**, победителя и пользовательской
приёмки нет. `OFFLINE_FACIAL_CONTROLS_PENDING_USER_REVIEW`, selection/live null/false.

Parent `finish_c034.py` независимо от `cycle.py` воспроизводит точные facial/ear
правила и полные 26/32/39 deltas, проверяет PNG/raw/rows/palette/binary alpha/zero
exterior, каждый NN pixel и artwork/reference blocks двух boards. Двенадцать
input copies сверены с source pins. Обязательные recorded non-atime fields и
закрытые inventories/seals сохранены; atime отдельно, без восстановления timestamps
или policy bypass. Все **132 files/155 entries** C033 и C033-inputs сохранили
recorded stable fields. Labels bounds проверены и фактически просмотрены; полного
независимого labelled-font reconstruction/whole-machine attestation не заявлено.

**44** read-only preparation files; parent proof `C034-parent-verification.json`.
Ignored user-review archive — **50 files** в `analysis/user-review/C034/`, журнал
`C034-user-review-archive-intent.json`: `COPIED_AND_VERIFIED_PENDING_USER_REVIEW`.
Начинать с `preparation/boards/COMPARISON.png` и `HEADS.png`; постоянные новые ID —
**C034-A/B**, lookup `REVIEW_INDEX.json`. Все archived hashes проверены. Старые
2075 collected hashes и текущий published namespace сохранены; **415** прежних
import sidecars и historical exact-inventory FAIL не удалены и не waived.

Только offline art/evidence и этот graphics report; нет production changes,
нового runtime/native/MCP/Undo acceptance или нового artist после A/B. Coordination
`[2D-C034-START]` оставляет PROGRESS/3D/editor/modeling/runtime/EXE другим чатам;
чужой dirty worktree не включается в 2D commit. Работа только development.
**Дальше:** получить отдельную оценку C034-A/B, особенно лица и ушного контура;
новые пользовательские изображения и явная приёмка остаются обязательным будущим gate.

Прикладной опыт после решения оставить инструмент в разработке:
[сундук с MCP-текстурами](chest-mcp-usability.md). Два материальных тайла 32×32
прошли настоящий Graphics MCP и опубликованы для 3D-модели; это полезный пример
контролируемой задачи, не новая художественная приёмка персонажей. Временная
шкала открытия сделана отдельной обычной Godot-интеграцией, не Graphics/MCP.

## Сценарий

Пользователь открывает графический документ и выбирает браузерный/API чат
или конкретное MCP-соединение. После отдельного разрешения на передачу
пиксельного контекста модель получает progressively loaded `graphics_skill`:
план → силуэт → именованные цветовые области → раскраска → тени/свет →
детали → проверка → применение. Завершённый результат — один Undo.
Неоконченная попытка не меняет рабочий рисунок. Публикация файлов использует
существующую воронку и видимую default-on настройку файлового согласия.

Первый художественный тест по полученной картинке пользователя: Соник 32×32
через настоящий MCP выполнен. Пользователь считает результат узнаваемым, но
нелепым: техническое прохождение не является художественной приёмкой.
Платные API-запросы не выполняются.

## Контракт первой версии

- AI-холст до 64×64; ручной редактор сохраняет свой лимит 256×256.
- До 16 именованных ролей; для каждой тень / база / свет, все цвета RGBA8.
- Отдельные смысловые слои: силуэт, база, тени, свет, детали. Не новый слой
  на каждый жест. Исходные слои сохраняются и не входят в область AI-записи.
- Именованные области — ограниченные маски внутри силуэта. Перекрашивание
  и оттенки ограничены областью; выход за силуэт и чужие слои не разрешён.
- Контроль после этапа: ревизия, alpha-bounds, число цветов, покрытие областей,
  палитра, доступный preview. Проверка не выдаёт эстетическое качество за факт.
- Просмотр ограниченного tile до 32×32: матрица индексов + RGBA-палитра + PNG.
  Браузер/API получают структурированный текстовый feedback, не новый механизм
  загрузки вложений. MCP дополнительно отдаёт PNG как image content.
- Переход этапа требует просмотра текущей ревизии; последующая правка
  инвалидирует отметку просмотра. Применяется только завершённый workflow.
- Версия `.gagraphics.json` остаётся прежней: служебные маски/план/контрольные
  точки живут в private WAL, итоговые слои и палитра — в обычном исходнике.
- Server-owned scope привязан к проекту, чату, получателю, identity/revision,
  конкретному draft и соединению. До 32 команд / 300 секунд; отзыв/смена
  получателя/устаревшая ревизия/закрытое MCP-соединение прекращают полномочия.
- Скилл не повышает права, JSON `approved` не выдаёт scope, чтение файлов,
  скрипты, произвольные URL и публикация из AI-инструмента запрещены.

## Этапы работ

| Этап | Реализация | Наблюдаемая приёмка |
|---|---|---|
| A01 | Чистый workflow: роли, маски, защищённые слои, порядок этапов | Независимые RGBA-примеры; ошибка оставляет вход неизменным |
| A02 | Скилл, private drafts, replay, preview/check, применение одним Undo | Скилл discover/load; stale/replay/atomic/one-Undo тесты |
| A03 | Раздельная authority, MCP ресурс/команды/image content, native consent | Реальный stdio; до согласия отказ; чужой scope/expiry/disconnect отказ |
| A04 | Общий assistant turn для браузера/API, UI запуска/остановки | Один владелец команд; browser parser/loop и cancel; API только без сети |
| A05 | Native + Windows candidate/installed EXE, регрессии и документация | Реальный Godot; байты/Undo; security/corpus/quick затронутых владельцев |

## Проверки и ограничения отчёта

Перед кодом — RED на ожидаемом контракте. После — тот же GREEN, независимые
пиксельные ожидания, отрицательные/security случаи, generator контрактов,
корпус и scoped quick. Реальные браузер и MCP проверяются отдельно;
тестовый provider double не называется live-проверкой сайта. Если рабочий
браузерный профиль не доступен, это явный незакрытый этап, не PASS.
Работа только на временных проектах и собственных портах. Предыдущие dirty
документы, skill правки и установленная пользовательская сборка сохраняются.
Новые функции — `development`, не `main` и не релизный кандидат.

## После первой версии

Визуальные вложения для всех браузерных площадок, область AI больше 64×64,
анимация и свободное перерисовывание существующих не-AI слоёв — отдельные
расширения с явно выбранным объёмом передаваемых данных.

## Результаты реализации и оставшаяся приёмка

- A01–A02: единый `graphics.editor`, progressive `graphics_skill`, отдельные
  purpose-слои, маски и оттенки ролей; private drafts, адресный preview,
  проверка текущей ревизии, возврат к этапу и один Undo при готовом результате.
  `graphics.editor` selfcheck: 47 unit / 4 corpus, общие guards PASS.
  Корпус содержит независимо заданную диагональ после полного AI workflow
  и Undo/Redo, а не только ручные операции.
- A03: настоящий дочерний MCP stdio, PNG image content, native approval в
  обычном EditorPlugin Godot 4.6.3 и общая recovery-база установленного
  server candidate. Проверены исходный ручной пиксель, шесть итоговых слоёв,
  Undo/Redo и отсутствие записи игровых файлов. Exact retry после сбоя
  между working checkpoint и draft receipt не создаёт второй Undo.
- A04: browser/API используют одну assistant-lane и существующий gateway.
  Offline HTTP/provider-пакеты проверяют progressive loading, отказ без
  pixel consent, одноразовый ticket, смену чата/получателя/ревизии, отмену
  позднего ответа и неприменение незаконченного draft. Это **не** live-LLM.
  Обычные/Modeling turn сохраняют прежний предел восьми раундов.
- Live-браузер: owned gateway был действительно запущен для проверки
  доступности Qwen; навигация завершилась `TimeoutException`, данные рисунка
  модели не отправлялись. `test_graphics_browser.py` требует явно выбранную
  площадку `GODOT_AGENT_GRAPHICS_BROWSER_SITE` и Chrome через
  `GODOT_AGENT_CHROME_PATH`. Пропуск из-за отсутствия конфигурации — не PASS.
  Необходим следующий запуск с доступной авторизованной площадкой;
  чужой браузер/профиль не присоединяется. Платный API не вызывался.
- A05: Windows installed-EXE scoped quick — PASS: 128 module unit, 14 corpus
  и 94 selected cases без ошибок/пропусков, общие architecture/limits/contract/
  security guards PASS (4 предупреждения limits, не ошибки). Проверены
  `graphics.editor`, `assistant.write`, `modeling.ai`, `modeling.workspace`;
  отчёт `graphics-ai-installed-wal-quick-20261204.json` во внешнем test-root.
  Реальные Godot/MCP проверки включают готовый draft, сохранённый ручной пиксель,
  шесть слоёв, один Undo/Redo, публикацию и совместимость Modeling. Отдельно
  повторены atomic/Graphics MCP/Modeling MCP: 10 прогонов, 130 passed, 0 skips.
  Первые два quick не прошли; зафиксированный отказ фиксированного `.intent.tmp`
  воспроизведён до исправления. Теперь private WAL использует эксклюзивный
  уникальный staging в том же каталоге с прежними fsync/conflict гарантиями.
  Системный держатель прежнего Windows-файла не установлен; первый эпизод без
  подробностей ответа не объявляется доказанно тождественным второму.
- Отдельный request-boundary набор: 34 passed / 1 skipped, Windows `WinError 1314`
  запрещает создание symlink. Этот сценарий не засчитан как PASS; требуется
  native Linux/тестовая среда с нужными правами. `full`, Linux и release gates
  не запускались; `native_complete=false`. Нативный synthetic workflow не
  заменяет художественную оценку пользователем.

### Инициализация, качество спрайта и прозрачность — 4 декабря 2026

- В настоящем Godot 4.6.3 воспроизведена сообщённая пара ошибок:
  `graphics/workspace.gd:38` (`Nonexistent function 'new'`) и
  `workbench.gd:18` (`files_changed` у Nil). В изолированном EditorPlugin
  Graphics-клиент компилируется против старого кешированного Modeling base без
  `project_header_name`, после чего base восстанавливается. Derived-script
  остаётся невалидным. До правки normal PASS / stale RED с обеими точными ошибками;
  после — normal / stale / permanent-invalid PASS. Исторический первичный
  compile-log редактора пользователя не получен: это воспроизведённый механизм,
  а не доказательство порядка всех событий в его сеансе.
- Graphics проверяет `can_instantiate()` и однократно перекомпилирует только
  невалидный кешированный клиент. Исправный клиент и общий base не перезагружаются.
  Если исходник действительно сломан, вкладка показывает путь/код ошибки,
  Modeling остаётся доступным; workbench не подключает сигналы или межрежимные
  links неинициализированной публикации. Регрессия:
  `tests/py/live/test_graphics_startup.py`; parser errors в двух отрицательных
  fixture проверяются точно, посторонние runtime errors не разрешены.
- В общий существующий `graphics_skill` добавлены план позы/пропорций,
  различимый силуэт и negative space, осмысленные перекрытия, чистый ритм
  диагоналей, цветовые кластеры, сдержанная палитра, единый свет и проверка
  читаемости в исходном масштабе. Плохую геометрию нужно исправлять возвратом
  к силуэту, а не детализацией. Это инструкция модели, не автоматический
  эстетический оценщик. Основные ориентиры: Derek Yu, *Pixel Art Tutorial:
  Basics* (`https://www.derekyu.com/makegames/pixelart.html`).
- Для игровых персонажей явно требуется прозрачный фон, без scenery,
  запечённой шахматной подложки, непрозрачной карточки и общей фоновой тени.
  Это не запрет непрозрачных тайлов/фонов, отдельно заказанных пользователем.
  Alpha вне силуэта проверяется после всех AI-этапов; отдельная проверка
  подтверждает прозрачность именно экспортированного PNG.

### MCP-пример 32×32 и оценка токенов

Сохранённый пример содержит шесть слоёв, 15 Graphics-AI вызовов, пять previews
и один Undo. Итоговый опубликованный PNG совпадает с MCP preview: **521 opaque /
503 transparent pixels**. Светлая подложка увеличенного просмотра не является
фоном PNG. PNG, `.gagraphics.json`, Sprite2D-сцена и материал опубликованы в
изолированной acceptance-fixture, не в рабочей игре. Evidence:
`sonic32-mcp-reference-20261204/mcp-transcript.jsonl`, `result.json` и
`project/art/sonic32/` во внешнем test-root. Результат не объявляется красивым
или готовым игровым ассетом: замечание пользователя о форме сохраняется.

В журнале **19 tool calls** (4 skill + 15 AI): компактные JSON-запросы занимают
14 401 символ, текстовые tool-ответы — 39 297 символов; native approval исключён,
пять PNG image contents считаются отдельно. Иллюстративное деление 53 698 символов
на 4–2 символа/токен даёт **примерно 13–27 тыс. текстовых токенов** за однократное
представление этих тел. Это не измеренный tokenizer/usage и не верхняя граница
полной стоимости: не учтены системные инструкции, определения инструментов,
повторная передача истории, кеширование, reasoning, изображения и переделки.
Счётчик billed input/output предыдущего сеанса не записывался; долларовому
расчёту и прогнозу для произвольного персонажа этих данных недостаточно.

### Повтор: интерпретация референса и игровой профиль 32×32

4 декабря 2026 по новому запросу созданы два отдельных рисунка. Не используем
старый 521-pixel пример в качестве результата повторной проверки.
Доставлены локально в `examples/graphics/sonic32/`:

- `reference.png`: упрощённая исходная поза с двумя зелёными глазами,
  мороженым и красными ботинками; 450 opaque / 574 transparent.
- `side.png`: отдельно построенный правый профиль, различимые ноги и общая
  линия подошв; 400 opaque / 624 transparent. Это один idle-кадр, не анимация.
- Оба PNG — 32×32 RGBA, 18 непрозрачных цветов, без фона/сглаживания. Для каждого
  есть шестислойный `.gagraphics.json` и `Sprite2D`-сцена с Nearest. Увеличение и
  исходный размер показаны на `comparison.png`; клетка только в листе сравнения.

Уточнение хранения от 5 декабря 2026: весь `/examples/` исключён из Git, включая
спрайты; локальные файлы сохранены, старые коммиты не переписываются. После clone
набор не поставляется. Четыре проверки спрайтов сохранены как `needs_live`:
`GODOT_AGENT_SONIC_EXAMPLE_DIR` задаёт каталог `sonic32`, по умолчанию локальный
`examples/graphics/sonic32/`. Явный запуск без набора заканчивается ошибкой, не
автоматическим skip; для runtime дополнительно нужен `GODOT_AGENT_GODOT_BIN`.
Прежние хеши, alpha/композиция и Godot-проверки не ослаблены. Для full/release
обязательный внешний набор должен быть доступен; отсутствие не означает успех.

Реальный MCP child process работает с установленным Windows EXE SHA256
`465FFAB086FFB31671615343A58DB8435B53D83611B7047C5D2779A67EA7F59C` и обычным
EditorPlugin с настоящим workbench. Для обоих рисунков отдельное native-согласие,
стадии с просмотром, готовый offer, один Undo до чистого документа и Redo,
native-публикация. У reference 15 AI-вызовов / 5 previews; у side 21 / 7, включая
реальный `draft_back` к силуэту после обнаружения отверстия. Всего 47 записей
успешного журнала, 36 Graphics-AI вызовов, 12 previews и две публикации.
Маркеры `SONIC32_DUAL_NATIVE_OK` / `SONIC32_DUAL_SESSION_COMPLETE`; script errors
нет. Evidence — `sonic32-dual-20261204/accepted-run` во внешнем test-root;
хеши транскрипта, native-fixture и PNG сохранены в `acceptance.json` примеров.

Первый приёмочный export в addon-каталог закономерно отклонён fail closed.
Новый успешный запуск экспортировал в `res://art/sonic32/`; защиту не отключали.
Сборщик перед копированием записал intent, отказал бы при существующем destination
и проверил точное совпадение PNG с финальным MCP preview и композицией слоёв.
PNG/документы не менялись; в сценах перебазирован только путь текстуры на примеры
основного репозитория. Автоматический 3D-материал не включён в 2D-демонстрацию.

Два новых test-файла проверяют хеши/композицию/alpha/сцены и реальный импорт
доставленных ресурсов: **4 PASS**, без skips. Godot/OpenGL сохраняет размер,
Nearest, все alpha и каждый видимый RGBA. `fix_alpha_border` заполняет часть RGB
при alpha=0; такие невидимые значения не подменяют сравнение исходных PNG.
Первая чрезмерно строгая проверка всех imported RGBA остановилась на этом
различии; raw PNG goldens не менялись, исправлена семантика проверки текстуры
и добавлен ограничитель выхода, чтобы assertion не оставлял fixture зависшей.

Первый scoped quick: 13 selected / 51 module unit / 4 corpus и guards прошли,
без skips (4 limits warnings). Общий verdict **FAIL**: во время прогона обновлялась
документация, поэтому `source-stability` потребовал повтор. Первая попытка сохранена
в `sonic32-dual-quick-20261204.json`, не засчитывается как успешный профиль.
Повтор на неизменном дереве — **quick PASS: 13 selected / 51 module unit /
4 corpus**, без ошибок/пропусков; guards PASS, 4 limits warnings,
`native_complete=false`. Итог: `sonic32-dual-final-quick-20261204.json`.

Техническое завершение не означает художественного одобрения. При 32×32 первый
рисунок — пиксельная интерпретация, не точный downsample. Установленный runtime
сохраняет прежние локальные Modeling-изменения, его не пересобирали. Платный API и
живой browser provider не использовались; billed token usage не измерена.
`full`, Linux и release этой демонстрацией не проверены.

### Проверка исправлений и Windows-артефакта

Итоговый `quick --module graphics.editor --module modeling.editor` с девятью
выбранными test-файлами: **24 selected PASS, 243 module unit PASS, 11 corpus PASS,
guards PASS, без skips**. Проверены обычный/невалидный/stale startup в Godot,
реальные GPU/native gestures, alpha публикации, staged AI/consent/security,
child-process MCP/turn и установленный packaged EXE. Отчёт:
`graphics-startup-final-quick-20261204.json` во внешнем test-root.
`native_complete=false`; это не full, Linux или release acceptance.

Для артефакта коммита выполнен отдельный build из Git index во внешнем build-root,
без включения прежних незакоммиченных Modeling-изменений. Subprocess build exit 0.
Чистый EXE прошёл Graphics MCP/skill-byte и Modeling-core packaged acceptance
как кандидат и **после установки в основной `python/dist`** (2 PASS).
SHA256 коммитируемого Windows EXE:
`9E3E4C581E38FFB9C46BA847437947F0F4D9D9B3C5349BA785D19C1E0DD7B052`.

Исходный локальный EXE сохранён до замены; затем установлен и проверен runtime,
соответствующий текущему рабочему дереву с прежними локальными Modeling-правками.
После приёмки чистого EXE этот проверенный локальный вариант восстановлен:
`465FFAB086FFB31671615343A58DB8435B53D83611B7047C5D2779A67EA7F59C`.
Поэтому `python/dist/godot_agent_server.exe` намеренно остаётся unstaged-различием
от чистого артефакта index; это не потерянная пользовательская модификация.
Журналы установок — `graphics-startup-install-20261204.json` и
`graphics-startup-clean-install-20261204.json`, backup —
`graphics-startup-installed-before-20261204.exe` во внешнем test-root.
Первый PowerShell-wrapper локальной сборки сообщил exit 1 при INFO в stderr;
его лог содержит PyInstaller success, но это не объявляется нулевым exit wrapper.
Работоспособность локального EXE установлена отдельными runtime-тестами.

### Сборки первой серии staged Graphics AI (до startup-исправления)

- Опубликованный Windows EXE построен из отдельного снимка owned Git index,
  без прежних незакоммиченных изменений `modeling.skill`. SHA256:
  `83B3582ABCA54DC629C53B9578BAA9D8D8C29DFA71052FB9C9AAD192520BD22F`.
  На этом снимке selfcheck Graphics (47 unit / 4 corpus) и assistant.write
  (49 unit / 4 corpus) PASS; чистая сборка прошла четыре native workflow:
  Graphics AI/stdio, Graphics publication, Modeling manual и publication.
- Локально сохранена пользовательская разновидность сборки с прежними skill
  изменениями; установленный EXE проверен отдельно, SHA256:
  `D30003566C710E4C056CB9386B3A37470697550857C27885BEFCF9FD00C04A8B`.
  Он намеренно отличается от чистого артефакта коммита. Перед заменой проверено
  отсутствие запущенного installed EXE, сделана и сверена резервная копия
  `graphics-ai-prewal-20261204-2D96EBD54F71.exe` во внешнем test-root; её SHA256
  `2D96EBD54F71A72F9715D0456344DA2B31425BFF3C7EE4E62BCA5EA8E14A2AB9`.
  Независимые документация/skill/packaged-test/UID изменения не включены в работу.

## Как запустить

1. Перезапустить Godot и MCP-сервер/подключение клиента, чтобы загрузились новые
   инструменты. В `Мастерская → Графика` открыть или создать рисунок (для теста 32×32).
2. Для MCP: `AI / MCP → Разрешить MCP-рисование…`, выбрать своё живое соединение
   и отдельно разрешить передачу его клиенту пиксельного контекста. Инструменты
   `graphics_skill` / `graphics_ai` и ресурс `godot-agent://graphics/connection`
   используют именно это согласие, а не файловую галочку.
3. Для браузера/API: выбрать чат агента и `AI / MCP → Нарисовать по этапам…`.
   Browser/API имеют общую реализацию, но живой браузерный прогон пока заблокирован,
   платный API не проверялся. Применение готового результата — один Undo.
4. До `draft_offer` рабочие слои не меняются. `Остановить AI` и
   `Отозвать MCP-пиксели` прекращают соответствующую работу; наличие скилла
   не даёт новых полномочий. Сохранение использует прежнюю файловую настройку.
