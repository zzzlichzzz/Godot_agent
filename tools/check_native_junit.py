"""Require named native acceptance cases, not a count that can hide substitution."""
import argparse
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET


def case(file, name):
    return 'tests.py.live.' + file + '::' + name


DOCK = (
    *(case('test_installed_server_start', 'test_packaged_exe_from_godot_then_standalone[' + p + ']')
      for p in ('False', 'True')),
    *(case('test_cold_start_dock', 'test_browser_menu_waits_without_replacing_the_notice[' + p + ']')
      for p in ('sites-sites', 'chats-list')),
    case('test_linux_owned_browser', 'test_linux_owns_its_browser_and_refuses_foreign_listener'),
    case('test_browser_setup_dock', 'test_browser_setup_from_failed_navigation'),
    case('test_browser_setup_dock', 'test_generic_error_leaves_a_visible_independent_browser_check'),
    case('test_busy_turn_dock', 'test_startup_cache_check_does_not_race_chat_creation'),
    case('test_busy_turn_dock', 'test_manual_login_is_quiet_until_send'),
    case('test_busy_turn_dock', 'test_timed_out_titles_do_not_interrupt_a_long_answer'),
    case('test_busy_turn_dock', 'test_open_deepseek_chat_mirrors_draft_without_sending'),
    case('test_enter_to_send', 'test_enter_sends_the_multiline_draft_once'),
    *(case('test_addon_folder_name', 'test_all_shipped_scripts_compile_with_actual_addon_folder[' + p + ']')
      for p in ('godot_agent', 'Godot_agent-main',
                'Агент с пробелами'.encode('unicode_escape').decode('ascii'))),
    case('test_addon_update_ui', 'test_updater_reads_actual_renamed_addon_version_and_refuses_raw_zip'),
    case('test_addon_update_ui', 'test_real_menu_badge_opens_release_details_without_applying'),
    case('test_bundled_mcp_update', 'test_bundled_update_applies_and_rolls_back_without_running_archive'),
    case('test_bundled_mcp_update', 'test_bundled_mcp_starts_and_only_previews'),
    case('test_bundled_mcp_update', 'test_installed_mcp_holds_lease_and_helper_waits_before_any_write'),
    case('test_update_choice_dock', 'test_update_offer_is_optional_persistent_and_manual_check_still_works'),
)
DOTNET = (
    case('dotnet_script_rename', 'test_partial_class_constructors_and_qualified_references_in_panel'),
    *(case('dotnet_script_rename', f'test_unverified_class_never_falls_back_to_text_replacement[{reason}]')
      for reason in ('wrong-type', 'not-node', 'occupied', 'compile-error', 'directive', 'keyword',
                     'contextual-keyword', 'global-class', 'type-string', 'escaped-reference')),
    case('dotnet_installed_rename', 'test_installed_rename_runs_game_and_rejects_conflicting_rollback'),
)
EXPECTED = {
    'dock': DOCK,
    'archive': (case('test_full_addon_release', 'test_complete_native_archive_previews_applies_and_rolls_back'),),
    'dotnet': DOTNET,
}


def validate(path, scope):
    raw = Path(path).read_bytes()
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError('JUnit evidence exceeds 8 MiB')
    cases = ET.fromstring(raw).findall('.//testcase')
    actual = Counter(c.get('classname', '') + '::' + c.get('name', '') for c in cases)
    expected = Counter(EXPECTED[scope])
    if actual != expected:
        raise ValueError('Native case identity mismatch: missing=%r unexpected=%r' %
                         (list((expected - actual).elements()), list((actual - expected).elements())))
    if any(c.find(tag) is not None for c in cases for tag in ('skipped', 'failure', 'error')):
        raise ValueError('Native evidence contains skipped, failed or errored cases')
    return len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope', choices=EXPECTED)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    try:
        count = validate(args.report, args.scope)
    except (ValueError, OSError, ET.ParseError) as error:
        parser.error(str(error))
    print('%s: %d named native cases passed' % (args.scope, count))


if __name__ == '__main__':
    main()
