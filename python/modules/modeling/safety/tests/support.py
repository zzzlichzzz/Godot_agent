"""Existing selfcheck test-host discovery supplies the real public core factory.

Production safety only consumes its supplied port; no sibling module is imported
here either. Test-host discovery stays outside the feature layer, without adding
an architecture waiver or a second module loader.
"""
from tools.selfcheck import _catalogue


def core():
    loaded, failed = _catalogue()
    assert not any(row['module'] == 'modeling.editor' for row in failed)
    manifest = next(row.spec for row in loaded if row.spec.id == 'modeling.editor')
    return manifest.port_factories['modeling_core'](None)


def document(*operations):
    port = core()
    return port.apply(port.new('safety_fixture'), list(operations), 'fixture')[0]


def box(id, position=None, size=None, **extra):
    return dict(op='add', id=id, type='box', position=position or [0, 0, 0],
                geometry=dict(size=size or [.25, .25, .25]), **extra)


def hinge(group='hinge', low=0, high=90):
    return [dict(group=group, axis='z', min_deg=low, max_deg=high)]
