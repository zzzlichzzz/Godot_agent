"""Fixed data-only runtime wrapper, never a model-authored script or scene action."""
import json
import re
from .commands import fail

RUNTIME = 'res://addons/godot_agent/editor/runtime/model_preview.gd'


def output(document, scene_path):
    model_id = document['model_id']
    if not isinstance(model_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',model_id):
        fail('Invalid model ID for preview directory.')
    preview_path = f'res://model_previews/{model_id}/preview.tscn'
    if preview_path.casefold()==scene_path.casefold():
        fail('Preview output must not replace its same-plan model scene; choose another source path.')
    # scene_path has already passed the same policy/path checks as the model scene.
    quoted = lambda value: json.dumps(value,ensure_ascii=False)
    text = '''[gd_scene load_steps=4 format=3]

[ext_resource type="PackedScene" path=%s id="1_model"]
[ext_resource type="Script" path="%s" id="2_viewer"]

[sub_resource type="Environment" id="Environment_preview"]
background_mode = 1
background_color = Color(0.035, 0.045, 0.065, 1)
ambient_light_source = 3
ambient_light_color = Color(0.8, 0.86, 1, 1)
ambient_light_energy = 0.65
tonemap_mode = 2

[node name="ModelPreview" type="Node3D"]
script = ExtResource("2_viewer")
model_label = %s
metadata/gamodel_preview_id = %s
metadata/gamodel_revision = %d

[node name="Model" parent="." instance=ExtResource("1_model")]

[node name="Camera3D" type="Camera3D" parent="."]
current = true
fov = 38.0

[node name="WorldEnvironment" type="WorldEnvironment" parent="."]
environment = SubResource("Environment_preview")

[node name="KeyLight" type="DirectionalLight3D" parent="."]
rotation_degrees = Vector3(-38, -32, 0)
light_energy = 1.1

[node name="FillLight" type="DirectionalLight3D" parent="."]
rotation_degrees = Vector3(-20, 130, 0)
light_energy = 0.65
''' % (quoted(scene_path),RUNTIME,quoted(document['name']),quoted(model_id),document['revision'])
    return preview_path, text.encode('utf-8')
