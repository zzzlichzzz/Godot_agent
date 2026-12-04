"""Allowlisted, versioned GPU recipe data. No user shader or project code execution."""
import copy
from .document import color, fail, integer

PRESETS = ('checker', 'gradient', 'noise', 'wood')
SHADER = '''shader_type canvas_item;
render_mode unshaded;
uniform vec4 color_a : source_color = vec4(0.1,0.2,0.3,1.0);
uniform vec4 color_b : source_color = vec4(0.9,0.8,0.6,1.0);
uniform float scale = 8.0;
uniform int seed = 0;
uniform int mode = 0;
uniform vec2 pixel_size = vec2(32.0);
float random_cell(vec2 cell) {
    return fract(sin(dot(cell+vec2(float(seed)),vec2(12.9898,78.233)))*43758.5453);
}
void fragment() {
    vec2 pixel = floor(UV*pixel_size);
    vec2 cell = floor(pixel / scale);
    float mix_value = 0.0;
    if (mode == 0) { mix_value = mod(cell.x+cell.y,2.0); }
    else if (mode == 1) { mix_value = pixel.x/max(pixel_size.x-1.0,1.0); }
    else if (mode == 2) { mix_value = step(0.5,random_cell(cell)); }
    else {
        float rings = length((pixel-pixel_size*0.5)/scale)+random_cell(cell)*0.3;
        mix_value = step(0.5,fract(rings));
    }
    COLOR = mix(color_a,color_b,mix_value);
}
'''


def validate_generator(value):
    if not isinstance(value, dict) or set(value) != {'version', 'preset', 'params'}:
        fail('Invalid shader recipe fields')
    integer(value['version'], 1, 1, 'Generator version')
    if value['preset'] not in PRESETS: fail('Unknown shader generator')
    params = value['params']
    if not isinstance(params, dict) or set(params) != {'color_a', 'color_b', 'scale', 'seed'}:
        fail('Invalid generator parameters')
    color(params['color_a']); color(params['color_b'])
    integer(params['scale'], 1, 64, 'Pattern scale')
    integer(params['seed'], 0, 65535, 'Seed')
    return copy.deepcopy(value)


def descriptors():
    return dict(version=1, shader_code=SHADER, presets=[dict(id=name, mode=i,
        defaults=dict(color_a=[40, 55, 70, 255], color_b=[200, 170, 120, 255], scale=4, seed=0))
        for i, name in enumerate(PRESETS)])
