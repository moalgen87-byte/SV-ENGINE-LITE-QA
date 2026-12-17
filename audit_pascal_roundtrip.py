"""Fail-closed synthetic IFC round-trip comparator. Does not repair source IDs."""
import argparse, io, json, hashlib
from pathlib import Path
import ifcopenshell as I, ifcopenshell.geom as G, ifcopenshell.util.unit as U, ifcopenshell.util.element as E
from OCP.BRepTools import BRepTools
from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS_Shape
import cadquery as cq
TOL=1e-6
def shap(e):
 s=G.settings();s.set('use-world-coords',True);s.set('iterator-output',I.ifcopenshell_wrapper.SERIALIZED); x=G.create_shape(s,e);raw=TopoDS_Shape();BRepTools.Read_s(raw,io.BytesIO(x.geometry.brep_data.encode()),BRep_Builder());q=cq.Shape.cast(raw)
 if raw.IsNull() or not q.isValid() or not q.Solids():raise ValueError(f'No valid solid: {e.GlobalId}')
 return q
def volume(q):return q.Volume() if q.Solids() else 0.
def diff(a,b):
 v=volume(a.intersect(b));return max(0.,volume(a)-v)+max(0.,volume(b)-v)
def boxv(q):
 b=q.BoundingBox();return [b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax]
def properties(e):
 return {p:{k:v for k,v in x.items() if k!='id'} for p,x in E.get_psets(e).items()}
def main():
 p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('result',type=Path);p.add_argument('--edit-s01',action='store_true');p.add_argument('--out',type=Path);a=p.parse_args();h=lambda f:hashlib.sha256(f.read_bytes()).hexdigest();basehash=h(a.base);f=I.open(str(a.base));r=I.open(str(a.result));fail=[];rows=[]
 if a.edit_s01:
  target=[e for e in f.by_type('IfcSlab') if e.Name=='S-01'];assert len(target)==1
  solid=target[0].Representation.Representations[0].Items[0];assert abs(solid.Depth*U.calculate_unit_scale(f)-.2)<TOL;solid.Depth=.25/U.calculate_unit_scale(f)
  assert abs(volume(shap(target[0]))-2.75)<TOL
 def index(m):
  elems=m.by_type('IfcBuildingElement')+m.by_type('IfcOpeningElement');d={e.GlobalId:e for e in elems}
  if len(d)!=len(elems):fail.append('DUPLICATE_GLOBALID')
  return d
 x=index(f);y=index(r);missing=sorted(x.keys()-y.keys());added=sorted(y.keys()-x.keys())
 if missing or added:fail.append('GLOBALID_OR_ELEMENT_SET_CHANGED')
 for gid in sorted(x.keys()&y.keys()):
  e,q=x[gid],y[gid];err=[]
  if e.is_a()!=q.is_a():err.append('CLASS')
  if e.Name!=q.Name or getattr(e,'Tag',None)!=getattr(q,'Tag',None):err.append('MARK')
  p1,p2=properties(e),properties(q)
  if any(k not in p2 or any(p2[k].get(n)!=v for n,v in d.items()) for k,d in p1.items()):err.append('SOURCE_PROPERTIES')
  try:
   m,n=shap(e),shap(q);dv=abs(volume(m)-volume(n));sd=diff(m,n);bb=max(abs(i-j) for i,j in zip(boxv(m),boxv(n)));da=abs(m.Area()-n.Area())
   if dv>TOL or sd>TOL or bb>TOL or da>TOL:err.append('GEOMETRY')
   rows.append(dict(guid=gid,mark=e.Name,expected_volume_m3=volume(m),result_volume_m3=volume(n),volume_error_m3=dv,symmetric_difference_m3=sd,bbox_error_m=bb,surface_error_m2=da,errors=err))
  except Exception as exc:err.append('GEOMETRY_UNAVAILABLE');rows.append(dict(guid=gid,mark=e.Name,errors=err,detail=str(exc)))
  if err:fail.append(f'{gid}: '+','.join(err))
 def grids(m):
  scale=U.calculate_unit_scale(m);out={}
  for g in m.by_type('IfcGrid'):
   out[g.GlobalId]={'tag':g.Name,'axes':sorted((a.AxisTag,tuple(tuple(round(v*scale,8) for v in pt.Coordinates) for pt in a.AxisCurve.Points)) for a in list(g.UAxes)+list(g.VAxes)+(list(g.WAxes) if g.WAxes else []))}
  return out
 if grids(f)!=grids(r):fail.append('GRID_ID_OR_AXIS_CHANGED')
 links=lambda m: sorted((a.RelatingBuildingElement.GlobalId,a.RelatedOpeningElement.GlobalId) for a in m.by_type('IfcRelVoidsElement'))
 if links(f)!=links(r):fail.append('VOID_LINK_CHANGED')
 if h(a.base)!=basehash:fail.append('SOURCE_CHANGED')
 report=dict(status='FAIL' if fail else 'PASS',source=str(a.base.name),result=str(a.result.name),source_sha256=basehash,result_sha256=h(a.result),edit_s01=a.edit_s01,source_scale=U.calculate_unit_scale(f),result_scale=U.calculate_unit_scale(r),missing=missing,added=added,rows=rows,failures=fail,scope='synthetic fixture only; not a general IFC schema/property/placement certification')
 text=json.dumps(report,ensure_ascii=False,indent=2)
 if a.out:a.out.write_text(text)
 print(text);return 1 if fail else 0
if __name__=='__main__':raise SystemExit(main())
