# ADR-0143 — NodePath exports и диагностика Node-портов

## Воспроизведение

Установленный Windows EXE на Godot 4.6.3 и 4.8 отклоняет привязку поля
`GeneratedWorld.edit_store_node: Node`, когда tagged NodePath равен
`TerrainEdits`. По ADR-0138 этот аргумент отсчитывается от корня сцены, поэтому
`GeneratedWorld/TerrainEdits` проходит и сериализуется как owner-relative
`NodePath("TerrainEdits")`. Поведение адаптера верно; общий текст `invalid_target`
ошибочно говорит о пропавшем свойстве. Обычный экспорт типа NodePath, включая
`@export_node_path("Node")`, отдельно отклоняется анализатором изоляции.

## Решение

- Не менять контракт Variant: `Node` не является tagged типом. Не угадывать
  относительность и не пробовать второй путь после отказа. Node-порт по-прежнему
  принимает цель от корня сцены; обычный NodePath остаётся значением свойства.
  Различие и пример с non-root владельцем публикуются в схеме, MCP instructions
  и подсказке панели. `invalid_target` для scene action получает точное объяснение
  и закрытую подсказку; для resource action смысл прежний. Native/editor pins
  не меняются, engine output не становится публичной диагностикой.
- Дополнить чистый инертный интерфейс NodePath-export с plain `@export` либо
  `@export_node_path` с явными native Node-фильтрами. Допустимы явно указанный
  тип без initializer, закрытый `^"..."` или `NodePath("...")`, а также вывод
  типа из такого literal. Renderer заново строит декларацию из значения,
  а фильтры подтверждает поставляемым ClassDB. Оригинальные выражения, setter,
  getter, вычисления и пользовательские типы не переносятся.
- В этой узкой коррекции принимаются только пустой путь, точка и локальные
  дочерние пути без parent traversal, абсолютных/URI путей и subnames. Это не
  расширяет прежний scanner сцен и не разрешает файловый IO через NodePath.
  Сохраняются проверки top-level/duplicate/shadow, `@tool` и inheritance.
  Typed Node-порты и ADR-0141/0142 остаются отдельными путями.
- Preview/отказ не меняют проект, script dependency остаётся guard, запись
  проходит consent/WAL, rollback сверяет bytes. Ни успешная сериализация,
  ни статический `verify(kinds=["gd"])` не доказывают запуск/рендер игры.

## Проверка

RED→GREEN: инертный scratch без исходного кода, отказ небезопасных annotations,
types/defaults/accessors до Godot; MCP с неправильным и правильным Node-портом,
отдельным обычным NodePath, canary, reject/stale-plan, target-only apply,
повторным HUD и точным rollback. Проверяется source и свежий Windows EXE на
временных проектах. Оригинальная игра не редактируется. Отсутствие `godot` в
PATH не отменяет существующий `GODOT_AGENT_GODOT_BIN`; editor bridge и запуск
движка проверяются отдельно. Linux/полная release-проверка не подразумеваются.
