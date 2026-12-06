"""Pure planar polygon inset construction; caller owns edit policy and authorization."""
from copy import deepcopy
import math
from .indexed_mesh import MAX_UV, triangulate


class InsetError(ValueError):
    pass


def _cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _area(points):
    return math.fsum(points[i][0]*points[(i+1)%len(points)][1]-
                     points[(i+1)%len(points)][0]*points[i][1]
                     for i in range(len(points)))*.5


def _on_segment(a, b, point, epsilon):
    return (min(a[0],b[0])-epsilon <= point[0] <= max(a[0],b[0])+epsilon and
            min(a[1],b[1])-epsilon <= point[1] <= max(a[1],b[1])+epsilon)


def _intersects(a, b, c, d, linear_epsilon, area_epsilon):
    values=(_cross(a,b,c),_cross(a,b,d),_cross(c,d,a),_cross(c,d,b))
    ab_c,ab_d,cd_a,cd_b=values
    if (ab_c*ab_d < -area_epsilon**2 and cd_a*cd_b < -area_epsilon**2):
        return True
    return ((abs(ab_c)<=area_epsilon and _on_segment(a,b,c,linear_epsilon)) or
            (abs(ab_d)<=area_epsilon and _on_segment(a,b,d,linear_epsilon)) or
            (abs(cd_a)<=area_epsilon and _on_segment(c,d,a,linear_epsilon)) or
            (abs(cd_b)<=area_epsilon and _on_segment(c,d,b,linear_epsilon)))


def _location(point, polygon, linear_epsilon, area_epsilon):
    inside=False
    for index, left in enumerate(polygon):
        right=polygon[(index+1)%len(polygon)]
        if (abs(_cross(left,right,point))<=area_epsilon and
                _on_segment(left,right,point,linear_epsilon)):
            return 0
        if (left[1]>point[1]) != (right[1]>point[1]):
            crossing=left[0]+(point[1]-left[1])*(right[0]-left[0])/(right[1]-left[1])
            if point[0]<crossing:
                inside=not inside
    return 1 if inside else -1


def _inset_loop(points, distance):
    extent=max(max(p[0] for p in points)-min(p[0] for p in points),
               max(p[1] for p in points)-min(p[1] for p in points))
    linear_epsilon=max(extent*1e-12,1e-15)
    area_epsilon=max(extent*extent*1e-12,1e-30)
    orientation=1.0 if _area(points)>0 else -1.0
    directions=[]
    for index, point in enumerate(points):
        following=points[(index+1)%len(points)]
        dx,dy=following[0]-point[0],following[1]-point[1]
        length=math.hypot(dx,dy)
        if length<=linear_epsilon:
            raise InsetError('Inset refuses a zero-length source edge.')
        directions.append((dx/length,dy/length))
    inward=[(-direction[1]*orientation,direction[0]*orientation) for direction in directions]
    result=[]
    for index, point in enumerate(points):
        previous=(index-1)%len(points)
        left_start=[points[previous][axis]+inward[previous][axis]*distance for axis in range(2)]
        right_start=[point[axis]+inward[index][axis]*distance for axis in range(2)]
        left_dir,right_dir=directions[previous],directions[index]
        denominator=left_dir[0]*right_dir[1]-left_dir[1]*right_dir[0]
        if abs(denominator)<=1e-12:
            if left_dir[0]*right_dir[0]+left_dir[1]*right_dir[1] <= 0:
                raise InsetError('Inset refuses a reversing or collapsed corner.')
            inner=[point[axis]+inward[previous][axis]*distance for axis in range(2)]
        else:
            delta=[right_start[axis]-left_start[axis] for axis in range(2)]
            along=(delta[0]*right_dir[1]-delta[1]*right_dir[0])/denominator
            inner=[left_start[axis]+left_dir[axis]*along for axis in range(2)]
        if any(not math.isfinite(value) for value in inner):
            raise InsetError('Inset produced a non-finite vertex.')
        if _location(inner,points,linear_epsilon,area_epsilon)!=1:
            raise InsetError('Inset distance collapses or exits the source polygon.')
        result.append(inner)
    if orientation*_area(result)<=area_epsilon:
        raise InsetError('Inset collapses or reverses the source polygon.')
    for index, left in enumerate(result):
        right=result[(index+1)%len(result)]
        middle=[(left[axis]+right[axis])*.5 for axis in range(2)]
        if _location(middle,points,linear_epsilon,area_epsilon)!=1:
            raise InsetError('Inset edge leaves the source polygon.')
        for source_index, source_left in enumerate(points):
            source_right=points[(source_index+1)%len(points)]
            if _intersects(left,right,source_left,source_right,linear_epsilon,area_epsilon):
                raise InsetError('Inset loop intersects the source boundary.')
        for other in range(index+1,len(result)):
            if other in (index,(index+1)%len(result)) or index==(other+1)%len(result):
                continue
            if _intersects(left,right,result[other],result[(other+1)%len(result)],
                           linear_epsilon,area_epsilon):
                raise InsetError('Inset loop is self-intersecting.')
    return result


def _dot(left,right):
    return math.fsum(left[index]*right[index] for index in range(3))


def _cross3(left,right):
    return [left[1]*right[2]-left[2]*right[1],
            left[2]*right[0]-left[0]*right[2],
            left[0]*right[1]-left[1]*right[0]]


def prepare(geometry, face_id, distance):
    if (isinstance(distance,bool) or not isinstance(distance,(int,float)) or
            not math.isfinite(distance) or distance<=0 or distance>1e6):
        raise InsetError('Inset distance must be finite and positive.')
    face=next((item for item in geometry['faces'] if item['id']==face_id),None)
    if face is None:
        raise InsetError('Editable mesh face ID not found.')
    corners=face['corners']
    vertex_map={row['id']:row['position'] for row in geometry['vertices']}
    points3=[vertex_map[corner['vertex']] for corner in corners]
    triangles=triangulate({'vertices':geometry['vertices'],'faces':[face]})
    normal=triangles[0]['normal']
    origin=points3[0]
    first=[points3[1][axis]-origin[axis] for axis in range(3)]
    first_length=math.sqrt(_dot(first,first))
    axis_x=[value/first_length for value in first]
    axis_y=_cross3(normal,axis_x)
    y_length=math.sqrt(_dot(axis_y,axis_y))
    axis_y=[value/y_length for value in axis_y]
    def project(point):
        relative=[point[axis]-origin[axis] for axis in range(3)]
        return [_dot(relative,axis_x),_dot(relative,axis_y)]
    projected=[project(point) for point in points3]
    inset2=_inset_loop(projected,float(distance))
    inset3=[[origin[axis]+axis_x[axis]*point[0]+axis_y[axis]*point[1]
             for axis in range(3)] for point in inset2]
    if any(not math.isfinite(value) or abs(value)>1e6 for point in inset3 for value in point):
        raise InsetError('Inset exceeds the finite editable-mesh coordinate budget.')
    inset_uv=[]
    for point in inset2:
        found=None
        for triangle in triangles:
            a,b,c=[project(value) for value in triangle['positions']]
            denominator=_cross(a,b,c)
            if abs(denominator)<=1e-30:
                continue
            weights=[_cross(point,b,c)/denominator,
                     _cross(a,point,c)/denominator,
                     _cross(a,b,point)/denominator]
            if min(weights)>=-1e-9 and max(weights)<=1+1e-9:
                found=[math.fsum(weights[index]*triangle['uvs'][index][axis]
                                 for index in range(3)) for axis in range(2)]
                break
        if found is None or any(not math.isfinite(value) or abs(value)>MAX_UV for value in found):
            raise InsetError('Inset UV interpolation left the authored source face.')
        inset_uv.append(found)
    count=len(corners)
    total_corners=sum(len(row['corners']) for row in geometry['faces'])
    if (len(geometry['vertices'])+count>20000 or len(geometry['faces'])+count>10000 or
            total_corners+count*4>8192):
        raise InsetError('Inset would exceed an editable mesh source budget.')
    return dict(face=face,corners=corners,positions=inset3,uvs=inset_uv,
                island=next(row for row in geometry['uv_islands'] if row['id']==face['uv_island']),
                triangle_delta=count*2)


def apply(geometry, plan, fresh):
    corners,face=plan['corners'],plan['face']
    inner_vertices=[]
    for position in plan['positions']:
        vertex_id=fresh()
        geometry['vertices'].append(dict(id=vertex_id,position=position))
        inner_vertices.append(vertex_id)
    inner_corners=[dict(id=fresh(),vertex=inner_vertices[index],uv=deepcopy(plan['uvs'][index]))
                   for index in range(len(corners))]
    face['corners']=inner_corners
    side_faces=[]
    for index,corner in enumerate(corners):
        following=(index+1)%len(corners)
        side_faces.append(dict(id=fresh(),material=face['material'],uv_island=face['uv_island'],
            corners=[
                dict(id=corner['id'],vertex=corner['vertex'],uv=deepcopy(corner['uv'])),
                dict(id=fresh(),vertex=corners[following]['vertex'],uv=deepcopy(corners[following]['uv'])),
                dict(id=fresh(),vertex=inner_vertices[following],uv=deepcopy(plan['uvs'][following])),
                dict(id=fresh(),vertex=inner_vertices[index],uv=deepcopy(plan['uvs'][index])),
            ]))
    geometry['faces'].extend(side_faces)
    plan['island']['faces'].extend(row['id'] for row in side_faces)
