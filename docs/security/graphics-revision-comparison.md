# Graphics: сравнение ревизий и маска одного batch

## Инвариант G006

`draft_batch.query={"editable_runs":[[y,x0,x1],...]}` — необязательная дополнительная
проверка net-эффекта одного batch на detached copy. Принимаются 1–256 включительных
целочисленных runs в пределах существующего холста. Вне их объединения должны
совпадать rendered RGBA, каждый из пяти приватных drawing layers и владельцы
материальных регионов. Поэтому скрытая правка слоя или same-color transfer тоже
не могут выйти за локальную маску. Промежуточная detached правка допустима только
при точном восстановлении итогового состояния вне маски; IO до принятия нет.

Маска не сохраняет новое полномочие и не заменяет immutable `plan.edit`, source
protection, recipient/project/draft scope, срок и бюджет согласия. Отсутствие
`query` сохраняет прежнее поведение. Более широкая локальная маска не отменяет
постоянную защиту исходного контекста. `local_edit_escaped` возвращает `denied`,
точные `outside_count`, exclusive `outside_bounds`, максимум 16 row-major
`outside_sample` и `sample_truncated`, `atomic:true`. Dispatcher добавляет
сохранённую `current_revision` и `draft_unchanged:true`; batch, receipts, working
artwork, preview bookkeeping и предыдущее сравнение при отказе не сохраняются.

## Приватное сравнение

После успешного batch сохраняется ровно один bounded baseline: его предыдущие
rendered RGBA и owners, размеры, phase и пара revisions. Он заменяется только
следующим успешным batch; stage advance/back очищают его. В stage checkpoints
нет цепочки этих snapshots. Старые запросы по-прежнему могут вернуть сохранённую
квитанцию через прежний bounded receipt cache — это не live arbitrary history.

Обычные summary возвращают только `comparison_pair`. Опциональный
`draft_preview.query.compare_to_revision` строго целочисленный и обязан совпасть
с `from_revision` текущей пары. Без пары — `unavailable`, с другой ревизией —
`stale_plan`, без молчаливого fallback или записи. Старые drafts без baseline
читаются обычным способом; первое новое успешное изменение создаёт пару.

PNG `comparison_2x2` показывает source-aligned before/after/RGBA-change/owner-change
панели. Все панели используют одинаковые source coordinates и nearest-neighbor
scale; masks показывают net canvas changes, независимо от визуального совпадения
цветов. `image_rect` описывает одну source область, `comparison.panels` —
presentation rectangles. Whole-canvas counts/runs отличаются от shown counts
обрезанной области. Общая выходная сторона остаётся ≤256. Checkerboard — только
UI, ни один пиксель исходного artwork/alpha/размеров от него не меняется.

Baseline и дополнительная картинка доступны лишь тому же согласованному
получателю через прежний Graphics context; новых данных проекта, получателей,
путей, IO, автоматически повторённых запросов или consent renewal нет. При
`view:canvas` инспекция по-прежнему засчитывает только адресованный ≤32×32 tile,
не все четыре панели или неадресованные tiles. Offer остаётся прежним одним Undo.

## Проверки и ограничения вывода

- `python/modules/graphics/editor/tests/test_revision_comparison.py`: точность
  четырёх панелей, RGBA против owners, native32/scale4, bounds, crop, availability.
- `python/modules/graphics/editor/tests/test_local_batch.py`: защита RGBA,
  invisible ownership и hidden layers, net semantics, malformed runs и отказ
  при попытке обойти immutable plan.edit.
- `tests/py/integration/test_graphics_revision_comparison.py`: сохранение,
  restart/replay, atomically unchanged failure, freshness и public discovery.
- `tests/py/security/test_graphics_revision_comparison.py`: scope isolation,
  ограниченные diagnostics и detached atomicity.

Эта механика позволяет увидеть и ограничить правку. Число изменённых ячеек — не
художественная оценка и не доказательство более качественного переноса референса.
Native32 artwork не становится 64×64 или 256×256 из-за inspection board.
