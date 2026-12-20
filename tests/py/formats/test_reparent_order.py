"""Parent ordering is a lossless format transform shared by both preparers."""
import pytest

from python.formats import tscn


@pytest.mark.parametrize('eol', ['\n', '\r\n'])
@pytest.mark.parametrize('final', [False, True], ids=['no-final-eol', 'final-eol'])
def test_reorder_whole_node_blocks_without_touching_resources_or_connections(eol, final):
    preamble = '\ufeff[gd_scene format=3]\n; preamble\n[sub_resource type="Animation" id="1"]\n'
    root = '[node name="Root" type="Node3D"]\nmetadata/keep = "root"\n\n'
    moving = '[node name="Moved" type="Node3D" parent="Later/Socket"]\nmetadata/keep = "moved"\n\n'
    child = '[node name="Child" type="Marker3D" parent="Later/Socket/Moved"]\nmetadata/keep = "child"\n\n'
    other = '[node name="Other" type="Node3D" parent="."]\nmetadata/keep = "other"\n\n'
    # Socket is inside an instance; the nearest serialized parent is Later.
    later = '[node name="Later" parent="." instance=ExtResource("1")]\nmetadata/keep = "later"\n\n'
    tail = '[connection signal="ready" from="Later/Socket/Moved" to="." method="notify"]\n[editable path="Later"]'
    text = (preamble + root + moving + child + other + later + tail + ('\n' if final else '')).replace('\n', eol)
    expected = (preamble + root + other + later + moving + child + tail + ('\n' if final else '')).replace('\n', eol)
    assert tscn.parent_first(text) == expected
    assert tscn.parent_first(expected) == expected


@pytest.mark.parametrize('eol', ['\n', '\r\n'])
def test_last_node_without_final_eol_can_become_parent_of_earlier_node(eol):
    text = ('[gd_scene format=3]\n[node name="Root" type="Node"]\n'
            '[node name="Moved" type="Node" parent="Later"]\n'
            '[node name="Later" type="Node" parent="."]').replace('\n', eol)
    expected = ('[gd_scene format=3]\n[node name="Root" type="Node"]\n'
                '[node name="Later" type="Node" parent="."]\n'
                '[node name="Moved" type="Node" parent="Later"]').replace('\n', eol)
    assert tscn.parent_first(text) == expected
