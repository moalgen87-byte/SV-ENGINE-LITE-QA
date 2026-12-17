"""Conservative explicit single-change adapter, copied from the tested local production gate."""
import argparse, hashlib, json, math, os, tempfile
from pathlib import Path
import ifcopenshell as I, ifcopenshell.geom as G, ifcopenshell.util.shape as S, ifcopenshell.util.unit as U
import numpy as np
TOL=1e-6
CLASSES={'IfcFooting','IfcColumn','IfcWall','IfcBeam','IfcSlab','IfcOpeningElement'}
def require(c,msg):
 if not c:raise ValueError(msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def entries(f):return {e.id():str(e) for e in f}
def snap(f):
 s=G.settings();s.set('use-world-coords',True);b=G.settings();b.set('disable-opening-subtractions',True);out={}
 for e in f.by_type('IfcBuildingElement')+f.by_type('IfcOpeningElement'):
  require(e.GlobalId not in out,'Duplicate GlobalId')
  g=G.create_shape(s,e).geometry;v=S.get_vertices(g);faces=S.get_faces(g);vol=S.get_volume(g);gross=S.get_volume(G.create_shape(b,e).geometry)
  require(math.isfinite(vol) and vol>TOL and np.isfinite(v).all(),'Invalid solid '+e.GlobalId)
  triangles=sorted(tuple(sorted(tuple(round(float(x),8) for x in v[i]) for i in face)) for face in faces)
  out[e.GlobalId]={'mark':e.Name,'class':e.is_a(),'net':vol,'gross':gross,'surface':float(S.get_area(g)), 'bbox':[v.min(0).tolist(),v.max(0).tolist()],'mesh_sha256':hashlib.sha256(repr(triangles).encode()).hexdigest()}
 return out
def exclusive(f,e,parent):require([r.id() for r in f.get_inverse(e)]==[parent.id()],'Shared or externally linked entity: '+e.is_a())
def solid_for(f,e):
 p=e.Representation;require(p and len(p.Representations)==1,'Multiple or absent representations');exclusive(f,p,e)
 r=p.Representations[0];require(r.RepresentationIdentifier=='Body' and len(r.Items)==1,'Ambiguous body');exclusive(f,r,p)
 s=r.Items[0];require(s.is_a('IfcExtrudedAreaSolid'),'Unsupported body');exclusive(f,s,r);return s
def same(x,y):return x['mesh_sha256']==y['mesh_sha256'] and abs(x['net']-y['net'])<=TOL and abs(x['gross']-y['gross'])<=TOL
def overlap(a,b):return all(min(a[1][k],b[1][k])-max(a[0][k],b[0][k])>TOL for k in range(3))
def apply(src,dst,proposal):
 src,dst=Path(src),Path(dst);require(src.resolve()!=dst.resolve() and not dst.exists(),'Output must be a new file');h=sha(src)
 require(set(proposal)=={'source_sha256','global_id','operation','old_m','new_m','expected_net_m3','approval'},'Unexpected proposal fields')
 require(proposal['source_sha256']==h,'Source hash mismatch');require(proposal['approval']=='APPROVED','Explicit approval required')
 old,new=proposal['old_m'],proposal['new_m'];require(all(type(v) in (float,int) and math.isfinite(v) for v in (old,new)) and abs(old-new)>TOL,'Bad dimensions')
 f=I.open(str(src));require(f.schema in ('IFC2X3','IFC4','IFC4X3'),'Schema not supported');scale=U.calculate_unit_scale(f);require(scale>0 and math.isfinite(scale),'Bad unit scale')
 root=[e for e in f.by_type('IfcRoot') if e.GlobalId==proposal['global_id']];require(len(root)==1,'Missing or ambiguous GlobalId');e=root[0];require(e.is_a() in CLASSES,'Class unsupported')
 allowed={'IfcRelContainedInSpatialStructure','IfcRelVoidsElement','IfcRelAssociatesMaterial'}
 affected={e.GlobalId};opening=e.is_a('IfcOpeningElement');host=None
 if opening:
  rels=list(e.VoidsElements);require(len(rels)==1,'Opening host ambiguous');host=rels[0].RelatingBuildingElement;affected.add(host.GlobalId)
 for target in [e]+([host] if host else []):
  require(all(r.is_a() in allowed for r in f.get_inverse(target)),'External links/properties require specialist review')
  for r in f.get_inverse(target):
   if r.is_a('IfcRelAssociatesMaterial'):require(r.RelatingMaterial.is_a('IfcMaterial'),'Layered/profile material requires specialist review')
 before=snap(f);original=entries(f);op=proposal['operation']
 if op=='extrusion_depth':
  require(new>TOL,'Nonpositive depth');s=solid_for(f,e);require(abs(s.Depth*scale-old)<=TOL,'Stale old depth');s.Depth=new/scale;changed=s.id()
 elif op=='local_z':
  require(not opening and not list(e.HasOpenings),'Moving a host or opening requires separate review');p=e.ObjectPlacement;require(p and p.is_a('IfcLocalPlacement'),'Unsupported placement');exclusive(f,p,e);a=p.RelativePlacement;exclusive(f,a,p);q=a.Location;exclusive(f,q,a);xyz=list(q.Coordinates);require(len(xyz)==3 and abs(xyz[2]*scale-old)<=TOL,'Stale local Z');xyz[2]=new/scale;q.Coordinates=tuple(xyz);changed=q.id()
 else:raise ValueError('Operation not supported')
 after=snap(f);require(before.keys()==after.keys(),'Identity set changed');require([i for i,x in entries(f).items() if x!=original[i]]==[changed],'Unexpected IFC entity changes')
 expected=proposal['expected_net_m3'];require(isinstance(expected,dict) and set(expected)==affected,'Expected volume required for every affected element')
 for gid in before:
  if gid not in affected:require(same(before[gid],after[gid]),'Unapproved geometry changed: '+gid)
  else:require(type(expected[gid]) in (float,int) and math.isfinite(expected[gid]) and abs(after[gid]['net']-expected[gid])<=TOL,'Independent expected volume differs: '+gid)
 for gid in affected:
  if after[gid]['class']=='IfcOpeningElement':continue
  for other,row in after.items():
   if other==gid or row['class']=='IfcOpeningElement':continue
   require(not overlap(after[gid]['bbox'],row['bbox']),'Potential construction intersection: '+gid+' / '+other)
 require(sha(src)==h,'Source changed');dst.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(suffix='.ifc',dir=dst.parent);os.close(fd)
 try:
  f.write(tmp);r=I.open(tmp);require(entries(r)==entries(f),'Serialization changed IFC data');again=snap(r);require(all(same(after[g],again[g]) for g in after),'Reopen mismatch');require(sha(src)==h,'Source changed');os.link(tmp,dst)
 finally:Path(tmp).unlink(missing_ok=True)
 return {'status':'PASS','source_sha256':h,'result_sha256':sha(dst),'operation':op,'global_id':e.GlobalId,'mark':e.Name,'old_m':old,'new_m':new,'changed_step_id':changed,'before':{k:before[k] for k in affected},'after':{k:after[k] for k in affected},'unaffected_count':len(before)-len(affected),'source_unchanged':True}
