"""One mesh can contain multiple authored overlapping surface layers."""
from copy import deepcopy
import pytest
from python.modules.modeling.shared.surface_conflicts import find
from python.modules.modeling.editor.domain.document import new_document
from python.modules.modeling.editor.domain.operations import apply_batch
from python.modules.modeling.editor.domain.mesh import diagnostics
from python.modules.modeling.editor.domain.query import world_matrices


def layered_part(*,second_z=0,second_x=0,reverse=False,labels=('base','ink')):
    vertices = [[0,0,0],[0,1,0],[1,1,0],[1,0,0],
                [second_x,0,second_z],[second_x,1,second_z],
                [second_x+1,1,second_z],[second_x+1,0,second_z]]
    indices = [0,1,2,0,2,3,4,5,6,4,6,7]
    if reverse: indices[6:] = [4,6,5,4,7,6]
    return dict(id='art',name='Authored layers',faces=[labels[0]]*2+[labels[1]]*2,
                mesh=dict(vertices=vertices,indices=indices))


def test_different_faces_in_one_mesh_return_one_addressed_world_witness_without_repair():
    part=layered_part(); before=deepcopy(part)
    issues=find([part])
    assert len(issues)==1
    row=issues[0]
    assert row['code']=='coplanar_surface_overlap' and row['severity']=='warning'
    assert row['element_id']==row['other_element_id']=='art'
    assert {row['face'],row['other_face']}=={'base','ink'} and row['face_space']=='element'
    assert row['coordinate_space']=='world' and row['normal']==pytest.approx([0,0,1])
    assert row['overlap_area']>0 and row['point'][2]==0 and row['repair_applied'] is False
    assert 'same mesh' in row['hint'] and 'face layers' in row['hint']
    assert part==before


@pytest.mark.parametrize('options',[
    dict(labels=('one','one')),dict(second_z=.0001),dict(second_x=1),
    dict(reverse=True),dict(labels=(None,None))])
def test_triangulation_edge_opposite_separated_and_missing_provenance_are_not_layers(options):
    assert find([layered_part(**options)])==[]


def test_sweep_prunes_provably_disjoint_layers_without_spending_pair_budget():
    assert find([layered_part(second_x=20)],pair_limit=0)==[]


@pytest.mark.parametrize('budget,expected',[(0,'comparison_limit'),(1,'comparison_limit')])
def test_self_scan_exhaustion_is_fail_closed(budget,expected):
    # Four distinct source faces prevent witness deduplication from hiding work.
    part=layered_part();part['faces']=['a','b','c','d']
    rows=find([part],pair_limit=budget)
    assert rows[-1]['code']=='surface_analysis_incomplete' and rows[-1]['severity']=='error'
    assert rows[-1]['reason']==expected and rows[-1]['checked_pairs']==budget


def test_self_findings_share_existing_output_cap_with_cross_part_findings():
    part=layered_part()
    rows=find([part,dict(deepcopy(part),id='other')],issue_limit=1)
    assert len([r for r in rows if r['code']=='coplanar_surface_overlap'])==1
    assert rows[-1]['code']=='surface_analysis_incomplete' and rows[-1]['reason']=='issue_limit'


@pytest.mark.parametrize('basis',[[1,0,0, .25,2,0, 0,0,1],[-1,0,0, .25,2,0, 0,0,1]])
def test_core_diagnostics_preserves_source_face_ids_under_parent_affine_and_reflection(basis):
    geometry=dict(vertices=[dict(id=f'v{i}',position=p) for i,p in enumerate(layered_part(second_x=.25)['mesh']['vertices'])],
        faces=[dict(id=label,material='default',uv_island=label,
            corners=[dict(id=f'{label}{i}',vertex=f'v{index*4+i}',uv=uv)
                     for i,uv in enumerate(([0,1],[0,0],[1,0],[1,1]))])
               for index,label in enumerate(('base','ink'))],
        uv_islands=[dict(id=label,faces=[label]) for label in ('base','ink')])
    doc,_=apply_batch(new_document('m'),[
        dict(op='upgrade_schema',version=5),dict(op='add',id='root',type='group',basis=basis,position=[1e5,2,3]),
        dict(op='add',id='art',type='mesh',parent='root',material=None,geometry=geometry)],'layers')
    before=deepcopy(doc)
    report=diagnostics(doc,world_matrices(doc))
    rows=[r for r in report['issues'] if r['code']=='coplanar_surface_overlap']
    assert report['valid'] and len(rows)==1
    assert {rows[0]['face'],rows[0]['other_face']}=={'base','ink'}
    assert rows[0]['point'][2]==pytest.approx(3)
    assert doc==before
