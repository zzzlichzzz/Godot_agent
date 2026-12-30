"""Disposable scene with a saved scalar and a scripted resource behind its link (#42)."""
import json


CATALOG = 'data/voxel/voxel_texture_catalog.tres'
UID = 'uid://oilk4pvurdr2'
WORLD = 'surface_live_world.tscn'
CATALOG_REF = (f'[ext_resource type="Resource" uid="uid://cke0ydq7xnxn" '
               f'path="res://{CATALOG}" id="c"]\n').encode()
ASSEMBLY = (f'[gd_scene format=3]\n'
            f'[ext_resource type="PackedScene" uid="{UID}" path="res://{WORLD}" id="1"]\n'
            '[node name="Assembly" type="Node3D"]\n'
            '[node name="World" parent="." unique_id=112900 instance=ExtResource("1")]\n'
            'radius = 12\n').encode()


def setup_world(project):
    marker = project.parent / 'catalog-executed'
    (project / CATALOG).parent.mkdir(parents=True)
    (project / CATALOG).write_bytes(
        b'[gd_resource type="Resource" script_class="VoxelTextureCatalog" format=3 uid="uid://cke0ydq7xnxn"]\n'
        b'[ext_resource type="Script" path="res://catalog.gd" id="s"]\n[resource]\nscript = ExtResource("s")\n')
    (project / 'catalog.gd').write_bytes((
        '@tool\nclass_name VoxelTextureCatalog\nextends Resource\n'
        f'static var mark = FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)\n').encode())
    (project / 'world.gd').write_bytes(b'extends Node3D\n@export var radius: int = 8\n@export var catalog: Resource\n')
    (project / WORLD).write_bytes(
        f'[gd_scene format=3 uid="{UID}"]\n'.encode() +
        b'[ext_resource type="Script" path="res://world.gd" id="w"]\n' + CATALOG_REF +
        b'[node name="World" type="Node3D"]\nscript = ExtResource("w")\ncatalog = ExtResource("c")\n')
    (project / 'assembly.tscn').write_bytes(ASSEMBLY)
    return marker
