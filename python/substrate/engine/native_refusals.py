"""Public explanations for trusted SDK refusal codes; never copy editor/page output."""
_GROUPS = (
    ('invalid_parent reparent_invalid reparent_ownership node_not_local', 'Проверьте путь к узлу и его родителю: оба должны принадлежать редактируемой сцене.'),
    ('node_exists scene_exists connection_exists script_exists track_exists animation_exists source_exists theme_item_exists autoload_conflict', 'Цель с таким именем уже существует.'),
    ('invalid_root_type invalid_node_type invalid_resource_class wrong_resource_type script_base_mismatch', 'Указанный класс нельзя использовать для выбранного узла или ресурса.'),
    ('property_missing invalid_target', 'Сохраняемое свойство или его владелец не найдены.'),
    ('property_denied property_forbidden external_target', 'Это свойство нельзя менять выбранной операцией.'),
    ('property_type type_mismatch value_type value_schema property_rejected unsupported_value theme_value_type texture_type', 'Тип или значение свойства не подходит.'),
    ('method_missing signal_missing script_missing input_action_missing scene_missing', 'Указанная цель не найдена.'),
    ('invalid_operation unknown_operation operation setting_unsupported event_type key_unknown', 'Исполнитель не поддерживает указанную операцию или её параметры.'),
    ('scene_path invalid_path', 'Проверьте путь и расширение выбранного файла.'),
    ('load_failed reload_failed resource_load_failed reference_load_failed import_failed instantiate_failed', 'Godot не смог загрузить цель или её зависимость.'),
    ('game_running scene_open resource_open import_not_ready', 'Остановите игру, завершите импорт и сохраните изменения в редакторе.'),
    ('uid_changed uid_preserve_failed', 'Не удалось сохранить идентификатор ресурса (UID).'),
    ('no_changes', 'Операция не меняет состояние ресурса.'),
    ('reference_count key_out_of_range tile_out_of_bounds', 'Проверьте число совпадений и границы выбранного элемента.'),
    ('editor_unavailable editor_api_unsupported', 'Нужная функция редактора Godot недоступна.'),
    ('stale_scene stale_resource stale_project_settings dependency_changed saved_file_changed source_changed preview_mismatch', 'Состояние цели или зависимости не совпало с предпросмотром.'),
    ('pack_failed save_failed backup_cleanup_failed backup_exists backup_failed temporary_exists temporary_reload_failed temporary_semantic_mismatch stale_temporary recovery_conflict recovery_failed replace_failed saved_semantic_mismatch overlay_publish_failed postcondition_failed connect_failed tile_create_failed theme_item_rejected native_refusal', 'Godot не смог подтвердить результат в проверочной копии проекта.'),
)
KNOWN = {code: message for names,message in _GROUPS for code in names.split()}


def explanation(action, code):
    if not isinstance(code,str) or code not in KNOWN: code='native_refusal'
    message = KNOWN[code]
    if code == 'invalid_target' and action in ('create_scene', 'edit_scene'):
        message = ('Узел назначения Node-порта не найден в редактируемой сцене. '
                   'Укажите путь от корня сцены, например GeneratedWorld/TerrainEdits, а не TerrainEdits.')
    return code, f'Godot отклонил {action} ({code}). {message} Файлы проекта не изменены.'


def hint(action, code):
    if code == 'invalid_target' and action in ('create_scene', 'edit_scene'):
        return 'Для экспортного Node-поля NodePath задаёт цель от корня сцены; обычный NodePath остаётся значением свойства.'
    return ''
