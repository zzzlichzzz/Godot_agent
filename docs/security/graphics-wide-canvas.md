# Ограниченный горизонтальный AI-холст

G014-U02 разрешает native128×64 и необходимый предпросмотр, не новую authority.
Владелец остаётся graphics.editor; отдельного движка, канала или source-edit нет.

- Допускаются ширина1..128 и высота1..64. Прежние square/portrait отказы за этой
  границей сохраняются; тихое resizing, clipping и сборка подменного холста нет.
- До ширины64 включительно tile<=32. Только ширина65..128 разрешает tile<=64,
  всегда внутри границ документа. Canvas-view, scale и comparison не расширяют
  адресуемую инспекцию; после изменения нужна полная свежая инспекция версии.
- Существующее native pixel-recipient согласие связывает фактический контекст,
  размеры и исходные слои. Нет другого получателя, новых файловых/сетевых прав,
  автоматического согласия, продления или увеличения32команд/300секунд.
- PNG-edge остаётся256, integer nearest-neighbor/checkerboard — только UI.
  Произвольные цвета/ownership могут превысить30000символов канала. Замещённый
  либо усечённый ответ не является просмотром: меньшие плитки в прежнем бюджете
  или честная незавершённость, не обход свежести и не увеличение transport caps.
- Оригинальные слои, permanent/local net masks, detached batch atomicity,
  expected revision, exact replay, WAL, preview gate и один Apply/Undo/Redo
  используют прежний путь. Новая область не предоставляет source erasure.
- Первичные случаи: integration/test_graphics_wide_canvas.py, source/package
  test_graphics_wide_canvas_stdio.py, security/test_graphics_wide_canvas.py,
  отдельные wide_ai_roundtrip.gd/test_graphics_wide_native.py. Нативная граница
  должна фактически пройти с EXE/Godot и нулём skip; static review недостаточно.

Полные originals/proposed/diff и conflict-aware rollback находятся во внешнем
G014 sonic-lab. Откат касается только совпадающих собственных after-байтов,
не чужих изменений. Тесты и художественная оценка — разные виды доказательств.
