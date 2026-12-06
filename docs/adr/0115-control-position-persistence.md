# ADR-0115: сохранение Control.position в изолированном scene preview

Статус: принято для исправления release/0.10.1, 6 декабря 2026.

## Наблюдаемый сбой

В ручном mixed-пакете первые два скрипта COMMITTED, но следующий create_scene
отказал на операции 13: Label.position = Vector2(24, 18), property_missing.
Для Control позиция — native getter/setter над сохраняемыми offset_left/top/
right/bottom. Отсутствие STORAGE у самого position не означает, что положение
нельзя сохранить. Тот же сценарий воспроизведён через HTTP и реальный Godot.

## Решение

Frozen native scene executor не менять. В существующем внешнем overlay использовать
его доверенный подкласс-адаптер, аналогично resource publication observer.
Исключение из проверки STORAGE — только position локального Control, только
Vector2 с конечными компонентами и только при наличии float STORAGE без READ_ONLY
для всех четырёх offsets в фактическом property list узла. Остальные
свойства/типы/узлы идут в прежний executor.
Setter самого Godot сохраняет размеры; не вычислять offsets в Python, не
переписывать TSCN вручную, не ослаблять общую проверку STORAGE. Разрешены только
нулевые anchors и свободная LTR-раскладка вне Container: detached Godot не имеет
размеров родителя для вычисления anchored координат. Эти случаи отказывают,
вместо ошибочного обещания, что detached position равна позиции после layout.

После операций адаптер повторно проверяет допустимость раскладки, затем
pack/instantiate проверяет сохранение offsets и position у затронутых Controls.
Поэтому последующий set anchors/reparent не обходит ограничение.
Native semantic/output hashes, изоляция скриптов ADR-0113,
повторная проверка исходников и target-only delta остаются обязательными.
Адаптер включён в offline EXE и копируется вместе с неизменённым native parent.
Никаких прямых эффектов в проекте: preview → отдельное согласие → прежний WAL.

## Границы и проверка

Не разрешать произвольные non-STORAGE свойства, script/owner/name или чужие узлы.
Не обещать поведение Container/layout в запущенной игре: проверяется detached
PackedScene, не gameplay. Регрессия повторяет ручной пакет: скрипты → сцена с
камерой и UI/ScoreLabel → main scene, один ответ модели, без эффектов до consent,
без исполнения исходных скриптов и с точным reverse rollback. Дополнительно
проверить размеры Control при edit_scene, отказ layout-зависимых координат,
неверного типа/неподдерживаемых свойств, dependency conflict, сборку и
установленный EXE на временном проекте. Расширение для nonzero anchors/Container
требует отдельного native layout-свидетельства; это ограничение, а не parity.
