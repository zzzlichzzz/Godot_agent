"""Bounded deterministic glTF 2.0 binary writer; no IO or resource loading."""
import json
import math
import struct

from . import png

MAGIC = b'glTF'
VERSION = 2
MAX_ITEMS = 100_000
MAX_VERTICES = 100_000


class _Binary:
    def __init__(self):
        self.data = bytearray()
        self.views = []
        self.accessors = []

    def view(self, raw, target=None):
        if not isinstance(raw, bytes) or not raw:
            raise ValueError('GLB buffer data must be non-empty bytes')
        self.data.extend(b'\0' * (-len(self.data) % 4))
        result = dict(buffer=0, byteOffset=len(self.data), byteLength=len(raw))
        if target is not None:
            result['target'] = target
        self.views.append(result)
        self.data.extend(raw)
        return len(self.views)-1

    def floats(self, values, kind, components, target):
        if not values:
            raise ValueError('Invalid GLB float accessor shape')
        flat = []
        for row in values:
            if not isinstance(row, (list, tuple)) or len(row) != components:
                raise ValueError('Invalid GLB vector value')
            for value in row:
                if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1_000_000:
                    raise ValueError('GLB floating-point value is outside the finite export bound')
                flat.append(float(value))
        try:
            raw = struct.pack('<'+'f'*len(flat), *flat)
        except (OverflowError, struct.error) as exc:
            raise ValueError('GLB float accessor cannot be represented as float32') from exc
        view = self.view(raw, target)
        types = {1:'SCALAR',2:'VEC2',3:'VEC3',4:'VEC4'}
        accessor = dict(bufferView=view, componentType=5126, count=len(values), type=types[components])
        if kind == 'position':
            accessor['min'] = [min(row[i] for row in values) for i in range(components)]
            accessor['max'] = [max(row[i] for row in values) for i in range(components)]
        self.accessors.append(accessor)
        return len(self.accessors)-1

    def indices(self, values, vertex_count):
        if not values or len(values) % 3 or len(values) > MAX_ITEMS*3:
            raise ValueError('GLB indices must contain a bounded number of triangles')
        if any(type(v) is not int or v < 0 or v >= vertex_count for v in values):
            raise ValueError('GLB index is outside its vertex array')
        # Godot source surfaces declare clockwise fronts; glTF uses CCW fronts.
        values = [values[i+j] for i in range(0,len(values),3) for j in (0,2,1)]
        component = 5123 if max(values) <= 65535 else 5125
        code = 'H' if component == 5123 else 'I'
        raw = struct.pack('<'+code*len(values), *values)
        view = self.view(raw, 34963)
        self.accessors.append(dict(bufferView=view,componentType=component,count=len(values),type='SCALAR',
                                   min=[min(values)],max=[max(values)]))
        return len(self.accessors)-1, len(values)//3


def _finite_vector(value, size, bound=1_000_000):
    if (not isinstance(value,list) or len(value)!=size or
            any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>bound for v in value)):
        raise ValueError('Invalid bounded GLB vector')
    return [float(v) for v in value]


def _quaternion(value):
    result = _finite_vector(value,4,1)
    length = math.sqrt(sum(v*v for v in result))
    if abs(length-1)>1e-5:
        raise ValueError('GLB rotation quaternion must be normalized')
    return result


def _decompose(basis):
    b = _finite_vector(basis,9)
    columns = ([b[0],b[1],b[2]],[b[3],b[4],b[5]],[b[6],b[7],b[8]])
    scales = [math.sqrt(sum(v*v for v in col)) for col in columns]
    if any(v < 1e-8 for v in scales):
        raise ValueError('GLB node basis is singular')
    det = (columns[0][0]*(columns[1][1]*columns[2][2]-columns[1][2]*columns[2][1])-
           columns[1][0]*(columns[0][1]*columns[2][2]-columns[0][2]*columns[2][1])+
           columns[2][0]*(columns[0][1]*columns[1][2]-columns[0][2]*columns[1][1]))
    if det < 0:
        scales[0] = -scales[0]
    rows = [[columns[c][r]/scales[c] for c in range(3)] for r in range(3)]
    dot = lambda a,b: sum(a[i]*b[i] for i in range(3))
    if any(abs(dot(columns[i],columns[j])/(abs(scales[i]*scales[j])) ) > 1e-6
           for i,j in ((0,1),(0,2),(1,2))):
        return None
    m00,m01,m02 = rows[0]
    m10,m11,m12 = rows[1]
    m20,m21,m22 = rows[2]
    trace = m00+m11+m22
    if trace > 0:
        s = math.sqrt(trace+1)*2
        q = [(m21-m12)/s,(m02-m20)/s,(m10-m01)/s,.25*s]
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1+m00-m11-m22)*2
        q = [.25*s,(m01+m10)/s,(m02+m20)/s,(m21-m12)/s]
    elif m11 > m22:
        s = math.sqrt(1+m11-m00-m22)*2
        q = [(m01+m10)/s,.25*s,(m12+m21)/s,(m02-m20)/s]
    else:
        s = math.sqrt(1+m22-m00-m11)*2
        q = [(m02+m20)/s,(m12+m21)/s,.25*s,(m10-m01)/s]
    length = math.sqrt(sum(v*v for v in q))
    if length < 1e-8 or not math.isfinite(length):
        raise ValueError('Could not decompose GLB node rotation')
    q = [v/length for v in q]
    if q[3] < 0: q = [-v for v in q]
    return dict(rotation=q,scale=scales)


def _multiply(a,b):
    x,y,z,w = a
    X,Y,Z,W = b
    return [w*X+x*W+y*Z-z*Y, w*Y-x*Z+y*W+z*X,
            w*Z+x*Y-y*X+z*W, w*W-x*X-y*Y-z*Z]


def _elements(spec):
    rows = spec.get('elements')
    if not isinstance(rows,list) or len(rows)>1000:
        raise ValueError('GLB element list exceeds its bound')
    by_id = {}
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or row['id'] in by_id:
            raise ValueError('Invalid or duplicate GLB element ID')
        if row.get('visible') is not True:
            raise ValueError('GLB cannot faithfully represent hidden model elements')
        by_id[row['id']] = row
    for row in rows:
        if row.get('parent') is not None and row['parent'] not in by_id:
            raise ValueError('GLB element references a missing parent')
    return rows,by_id


def _materials(spec, textures, binary):
    rows = spec.get('materials')
    if not isinstance(rows,list) or len(rows)>256:
        raise ValueError('GLB material list exceeds its bound')
    by_id = {}
    referenced = set()
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or row['id'] in by_id:
            raise ValueError('Invalid or duplicate GLB material ID')
        color = _finite_vector(row.get('color'),4,1)
        metallic,roughness = row.get('metallic'),row.get('roughness')
        if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in (metallic,roughness)):
            raise ValueError('GLB PBR factors must be finite and in 0..1')
        binding = row.get('texture')
        if binding is not None:
            if not isinstance(binding,dict) or not isinstance(binding.get('path'),str):
                raise ValueError('Invalid GLB texture binding')
            if binding.get('filter') not in ('nearest','linear') or type(binding.get('repeat')) is not bool:
                raise ValueError('Invalid GLB texture sampler')
            referenced.add(binding['path'])
        by_id[row['id']] = row
    if not isinstance(textures,dict) or set(textures)!=referenced:
        raise ValueError('GLB requires exactly the referenced PNG texture bytes')
    if len(referenced)>16 or sum(len(value) for value in textures.values() if isinstance(value,bytes))>4*1024*1024:
        raise ValueError('GLB PNG inputs exceed the bounded image budget')
    images, image_ids = [], {}
    for path in sorted(referenced):
        raw = textures[path]
        if not isinstance(raw,bytes): raise ValueError('GLB PNG input must be bytes')
        width,height,rgba = png.decode(raw)
        clean = png.encode(width,height,rgba)
        image_ids[path] = len(images)
        images.append(dict(bufferView=binary.view(clean),mimeType='image/png',name=f'image_{len(images)+1}'))
    sampler_ids, samplers, texture_ids, texture_rows = {}, [], {}, []
    result = []
    for row in rows:
        color = _finite_vector(row['color'],4,1)
        output = dict(name=row.get('name',row['id']),pbrMetallicRoughness=dict(
            baseColorFactor=color,metallicFactor=float(row['metallic']),roughnessFactor=float(row['roughness'])),
            extras={'gamodel_material_id':row['id']})
        if color[3] < 1: output['alphaMode'] = 'BLEND'
        binding = row.get('texture')
        if binding is not None:
            sampler_key = (binding['filter'],binding['repeat'])
            if sampler_key not in sampler_ids:
                sampler_ids[sampler_key] = len(samplers)
                wrap = 10497 if binding['repeat'] else 33071
                filt = 9728 if binding['filter']=='nearest' else 9729
                samplers.append(dict(magFilter=filt,minFilter=filt,wrapS=wrap,wrapT=wrap))
            tex_key = (binding['path'],sampler_ids[sampler_key])
            if tex_key not in texture_ids:
                texture_ids[tex_key] = len(texture_rows)
                texture_rows.append(dict(source=image_ids[binding['path']],sampler=sampler_ids[sampler_key]))
            output['pbrMetallicRoughness']['baseColorTexture'] = dict(index=texture_ids[tex_key],texCoord=0)
        result.append(output)
    return result,{id_:i for i,id_ in enumerate(by_id)},images,samplers,texture_rows


def _mesh(row, materials, binary, vertex_budget):
    source = row.get('mesh')
    if source is None: return None,0
    if not isinstance(source,dict): raise ValueError('Invalid GLB mesh data')
    surfaces = source.get('surfaces')
    if surfaces is None:
        surfaces = [dict(source,material=row.get('material'))]
    if not isinstance(surfaces,list) or not surfaces:
        raise ValueError('GLB mesh must have at least one material surface')
    primitives, triangles = [],0
    for surface in surfaces:
        if not isinstance(surface,dict): raise ValueError('Invalid GLB mesh surface')
        vertices,normals,uvs,indices = (surface.get(k) for k in ('vertices','normals','uvs','indices'))
        if not isinstance(vertices,list) or len(vertices)>MAX_ITEMS or not vertices:
            raise ValueError('GLB vertex list exceeds its bound')
        vertex_budget[0] += len(vertices)
        if vertex_budget[0]>MAX_VERTICES:
            raise ValueError('GLB aggregate render-vertex budget exceeded')
        if not isinstance(normals,list) or len(normals)!=len(vertices) or not isinstance(uvs,list) or len(uvs)!=len(vertices):
            raise ValueError('GLB normals and UVs must match the vertex count')
        position = binary.floats(vertices,'position',3,34962)
        normal = binary.floats(normals,'normal',3,34962)
        uv = binary.floats(uvs,'uv',2,34962)
        index, count = binary.indices(indices,len(vertices))
        triangles += count
        material = surface.get('material')
        if material not in materials: raise ValueError('GLB surface references an unknown material')
        primitives.append(dict(attributes={'POSITION':position,'NORMAL':normal,'TEXCOORD_0':uv},
                               indices=index,material=materials[material],mode=4))
    return dict(primitives=primitives),triangles


def _animation_rows(spec):
    rows = spec.get('animations',[])
    if not isinstance(rows,list) or len(rows)>32: raise ValueError('GLB clip count exceeds its bound')
    return rows


def _animations(rows, node_ids, elements, binary):
    result, clips, track_count, key_count = [], set(), 0, 0
    for clip in rows:
        if not isinstance(clip,dict) or set(clip)!={'id','name','kind','duration_seconds','loop','tracks'}:
            raise ValueError('Invalid GLB animation clip fields')
        if (not isinstance(clip['id'],str) or not clip['id'] or len(clip['id'])>128 or
                not isinstance(clip['name'],str) or not clip['name'] or len(clip['name'])>256 or
                not isinstance(clip['kind'],str) or not clip['kind'] or len(clip['kind'])>64 or
                clip['id'] in clips):
            raise ValueError('Invalid or duplicate GLB clip identity')
        clips.add(clip['id'])
        duration = clip['duration_seconds']
        if type(duration) not in (int,float) or not math.isfinite(duration) or not .01<=duration<=30:
            raise ValueError('Invalid GLB clip duration')
        if type(clip['loop']) is not bool or not isinstance(clip['tracks'],list) or not 1<=len(clip['tracks'])<=100:
            raise ValueError('Invalid GLB clip tracks or loop')
        samplers,channels,targets = [],[],set()
        for track in clip['tracks']:
            if not isinstance(track,dict) or set(track)!={'element_id','keys'}:
                raise ValueError('Invalid GLB animation track fields')
            id_ = track['element_id']
            if id_ not in node_ids or id_ in targets: raise ValueError('Invalid or duplicate GLB animation target')
            targets.add(id_)
            node = elements[id_]
            if node.get('type')=='group': raise ValueError('Groups cannot be GLB animation targets')
            base = _decompose(node.get('basis'))
            if base is None: raise ValueError('GLB animation target must have a rigid local basis')
            base['translation'] = _finite_vector(node.get('position'),3)
            keys = track['keys']
            if not isinstance(keys,list) or not 2<=len(keys)<=100: raise ValueError('Invalid GLB animation key count')
            times, translations, rotations = [], [], []
            previous = -1
            for key in keys:
                if not isinstance(key,dict) or set(key)!={'time','translation_delta','rotation_delta'}:
                    raise ValueError('Invalid GLB animation key fields')
                time = key['time']
                if type(time) not in (int,float) or not math.isfinite(time) or time<=previous or time>duration:
                    raise ValueError('GLB animation times must increase within the clip')
                if not times and time != 0: raise ValueError('GLB animation must begin at time zero')
                previous = time
                delta = _finite_vector(key['translation_delta'],3,2)
                rotation = _quaternion(key['rotation_delta'])
                times.append([float(time)])
                translations.append([base['translation'][i]+delta[i] for i in range(3)])
                output_rotation = _multiply(base['rotation'],rotation)
                magnitude = math.sqrt(sum(v*v for v in output_rotation))
                if not math.isfinite(magnitude) or magnitude < 1e-8:
                    raise ValueError('GLB animation rotation is invalid')
                rotations.append([v/magnitude for v in output_rotation])
            if times[-1][0] != duration: raise ValueError('GLB animation must include its duration endpoint')
            if clip['loop']:
                qdistance = min(sum((a-b)**2 for a,b in zip(rotations[0],rotations[-1])),
                                sum((a+b)**2 for a,b in zip(rotations[0],rotations[-1])))
                if (any(abs(a-b)>1e-6 for a,b in zip(translations[0],translations[-1])) or
                        qdistance>1e-10):
                    raise ValueError('Looping GLB animation must close its endpoints')
            time_accessor = binary.floats(times,'time',1,None)
            for path,values,components in (('translation',translations,3),('rotation',rotations,4)):
                output_accessor = binary.floats(values,path,components,None)
                samplers.append(dict(input=time_accessor,output=output_accessor,interpolation='LINEAR'))
                channels.append(dict(sampler=len(samplers)-1,target=dict(node=node_ids[id_],path=path)))
            track_count += 1
            key_count += len(keys)
            if track_count>256 or key_count>4096: raise ValueError('GLB animation budget exceeded')
        result.append(dict(name=clip['name'],samplers=samplers,channels=channels,
            extras={'gamodel_clip_id':clip['id'],'gamodel_kind':clip['kind'],'gamodel_loop':clip['loop']}))
    return result


def encode(spec, textures, *, max_bytes=4*1024*1024):
    """Encode a validated Modeling export DTO plus its exact referenced PNG bytes."""
    if not isinstance(spec,dict) or spec.get('schema_version') not in (1,2,3,4,5):
        raise ValueError('Unsupported Modeling export DTO version')
    if type(max_bytes) is not int or max_bytes<64: raise ValueError('Invalid GLB byte budget')
    rows,by_id = _elements(spec)
    binary = _Binary()
    materials,material_ids,images,samplers,textures_out = _materials(spec,textures,binary)
    meshes,mesh_ids,triangle_count,vertex_budget = [],{},0,[0]
    for row in rows:
        mesh,count = _mesh(row,material_ids,binary,vertex_budget)
        if mesh is not None:
            mesh_ids[row['id']] = len(meshes)
            meshes.append(mesh)
            triangle_count += count
            if triangle_count>100_000: raise ValueError('GLB triangle budget exceeded')
    nodes,ids,content_ids,roots = [],{}, {}, []
    children = {row['id']:[] for row in rows}
    for row in rows:
        parent = row.get('parent')
        if parent is None: roots.append(row['id'])
        else: children[parent].append(row['id'])
    animations = _animation_rows(spec)
    animated = {track.get('element_id') for clip in animations if isinstance(clip,dict)
                for track in clip.get('tracks',[]) if isinstance(track,dict)}
    for row in rows:
        id_ = row['id']
        transform = _decompose(row.get('basis'))
        pivot = _finite_vector(row.get('pivot'),3)
        position = _finite_vector(row.get('position'),3)
        pivot_node = dict(name=row.get('name',id_),children=[],extras={
            'gamodel_id':id_,'gamodel_type':row.get('type'),'gamodel_locked':row.get('locked'),
            'gamodel_visible':row.get('visible'),'gamodel_pivot':pivot})
        if transform is None:
            if id_ in animated: raise ValueError('Animated GLB target basis cannot contain shear')
            b = _finite_vector(row['basis'],9)
            pivot_node['matrix']=[b[0],b[1],b[2],0,b[3],b[4],b[5],0,b[6],b[7],b[8],0,
                                  position[0],position[1],position[2],1]
        else:
            transform['translation']=position
            pivot_node.update(transform)
        pivot_index=len(nodes); ids[id_]=pivot_index; nodes.append(pivot_node)
        frame = dict(name='_frame',translation=[-v for v in pivot],children=[])
        frame_index=len(nodes); nodes.append(frame); pivot_node['children'].append(frame_index)
        if id_ in mesh_ids: frame['mesh']=mesh_ids[id_]
        if row.get('source_ids') is not None:
            if not isinstance(row['source_ids'],list) or len(row['source_ids'])>1000:
                raise ValueError('Invalid compiled GLB source IDs')
            pivot_node['extras']['gamodel_source_ids']=row['source_ids']
        content_ids[id_]=frame_index
    for row in rows:
        frame=nodes[content_ids[row['id']]]
        frame['children'].extend(ids[id_] for id_ in children[row['id']])
    gltf_animations=_animations(animations,ids,by_id,binary)
    animation_stats = dict(clips=len(animations),
        tracks=sum(len(clip.get('tracks',[])) for clip in animations),
        keys=sum(len(track.get('keys',[])) for clip in animations for track in clip.get('tracks',[])))
    root_ids=[ids[id_] for id_ in roots]
    document=dict(asset={'version':'2.0','generator':'Godot Agent Modeling'},scene=0,
        scenes=[dict(name=spec.get('name','Model'),nodes=root_ids)],nodes=nodes,meshes=meshes,
        materials=materials,accessors=binary.accessors,bufferViews=binary.views,
        buffers=[dict(byteLength=len(binary.data))],extras={'gamodel_model_id':spec.get('model_id'),
        'gamodel_revision':spec.get('revision'),'gamodel_source_sha256':spec.get('source_sha256'),
         'gamodel_export':dict(elements=len(rows),triangles=triangle_count,render_vertices=vertex_budget[0],meshes=len(meshes),
            materials=len(materials),embedded_pngs=len(images),**animation_stats)})
    if images: document['images']=images; document['samplers']=samplers; document['textures']=textures_out
    if gltf_animations: document['animations']=gltf_animations
    json_chunk=json.dumps(document,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    json_chunk+=b' '*(-len(json_chunk)%4)
    binary.data.extend(b'\0'*(-len(binary.data)%4))
    payload=bytes(binary.data)
    if len(payload)>0xFFFFFFFF or len(json_chunk)>0xFFFFFFFF:
        raise ValueError('GLB chunk exceeds the binary format limit')
    total=12+8+len(json_chunk)+8+len(payload)
    if total>max_bytes or total>0xFFFFFFFF: raise ValueError('GLB exceeds the bounded publication size')
    return (struct.pack('<4sII',MAGIC,VERSION,total)+struct.pack('<I4s',len(json_chunk),b'JSON')+
            json_chunk+struct.pack('<I4s',len(payload),b'BIN\0')+payload)
