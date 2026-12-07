"""Pure operator registry; authorization and request validation stay in editor."""
from .extrude import prepare as extrude, apply as apply_extrude
from .inset import prepare as inset, apply as apply_inset
from .bevel import prepare as bevel, apply as apply_bevel
from .bridge import prepare as bridge, apply as apply_bridge
from .split import prepare as split, apply as apply_split

OPERATORS = {
    'mesh_extrude': (('face_id', 'distance'), extrude, apply_extrude, ((1, 1e-9, 1e6),)),
    'mesh_inset': (('face_id', 'distance'), inset, apply_inset, ((1, 1e-9, 1e6),)),
    'mesh_bevel': (('face_id', 'distance', 'depth'), bevel, apply_bevel,
                   ((1, 1e-9, 1e6), (2, -1e6, 1e6))),
    'mesh_bridge': (('face_a', 'face_b'), bridge, apply_bridge, ()),
    'mesh_split': (('face_id', 'corner_a', 'corner_b'), split, apply_split, ()),
}
