"""ADR-0106: exact native-only identities shared by every strict pytest lane."""

LIVE = 'tests/py/live'
LINUX_CASES = (
    'tests/py/panel_tf/test_exe_bootstrap.py::'
    'test_linux_panel_server_launch_can_bind_its_parent_editor',
)
NTFS_WINDOWS_CASES = (
    'tests/py/integration/test_file_refactor_sync_decisions.py::'
    'test_ntfs_completed_alias_is_proven_or_conflict[None]',
    'tests/py/integration/test_file_refactor_sync_decisions.py::'
    'test_ntfs_completed_alias_is_proven_or_conflict[sha]',
    'tests/py/integration/test_file_refactor_sync_decisions.py::'
    'test_ntfs_completed_alias_is_proven_or_conflict[casing]',
    'tests/py/integration/test_file_refactor_sync_decisions.py::'
    'test_ntfs_completed_alias_is_proven_or_conflict[realpath]',
    'tests/py/integration/test_file_refactor_sync_decisions.py::'
    'test_completed_alias_with_patches_has_no_anchor_receipt_and_keeps_casing',
    'tests/py/integration/test_file_refactor_sync_decisions.py::'
    'test_parent_case_requires_rename_for_each_changed_segment',
    'tests/py/integration/test_file_refactor_transfer_primitives.py::'
    'test_directory_case_changes_actual_segments_and_inverse_bytes[chars-Chars]',
    'tests/py/integration/test_file_refactor_transfer_primitives.py::'
    'test_directory_case_changes_actual_segments_and_inverse_bytes[chars/items-Chars/Items]',
)
WINDOWS_CASES = (
    'tests/py/channels_t1/test_stale_endpoint_archive.py::'
    'test_win32_access_denied_treats_pid_as_live_fail_closed',
    'tests/py/channels_t1/test_stale_endpoint_archive.py::'
    'test_win32_wait_without_exit_proof_is_fail_closed',
    'tests/py/channels_t1/test_stale_endpoint_archive.py::'
    'test_exited_pid_with_retained_handle_does_not_block_startup',
    'tests/py/engine_cache/test_history_reference.py::'
    'test_history_corpus[history-023-busy-real-Windows-file]',
    'tests/py/live/test_browser_startup_latency.py::'
    'test_owned_browser_start_and_first_navigation[True]',
    'tests/py/live/test_browser_startup_latency.py::'
    'test_owned_browser_start_and_first_navigation[False]',
    'tests/py/live/test_server_launch_responsiveness.py::'
    'test_server_autostart_keeps_editor_responsive',
    *NTFS_WINDOWS_CASES,
)
LINUX_FILES = (LIVE + '/test_linux_owned_browser.py', LIVE + '/test_browser_setup_dock.py')


def platform_exclusions(platform):
    if platform == 'win32':
        return (['--ignore=' + path for path in LINUX_FILES]
                + ['--deselect=' + case for case in LINUX_CASES])
    if platform == 'linux':
        return ['--ignore=' + LIVE + '/test_console_shutdown.py',
                *('--deselect=' + case for case in WINDOWS_CASES)]
    raise ValueError('full/release require native Windows or Linux')
