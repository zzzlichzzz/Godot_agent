"""Actual native selection/preview/confirmation/rollback, not a provider trial."""
import pytest
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


@pytest.mark.needs_live
def test_static_export_native_choice_preserves_source_and_file_confirmation(tmp_path):
    run_native_roundtrip(tmp_path,'static_publication','MODELING_STATIC_PUBLICATION_NATIVE_OK')
