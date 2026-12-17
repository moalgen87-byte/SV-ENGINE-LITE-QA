"""Synthetic acceptance only. Transfer one explicitly approved Pascal slab edit
into a new copy of the authoritative IFC. No blind replacement of IFC by export."""
import argparse, copy, hashlib, json, math, shutil
from pathlib import Path
import ifcopenshell as I
import ifcopenshell.geom as G
import ifcopenshell.util.unit as U
import ifcopenshell.util.shape as S
GID='3aDa3j6qf43h$lTKIVNdHr'
SOURCE_SHA='311d1e526a9e48ddbf027a5b7190ef80189630e5a6fdb9840652de4eda5c6499'
TOL=1e-6
def require(cond,msg):
 if not cond: raise ValueError(msg)
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
def volume(e):
 settings=G.settings(); settings.set('use-world-coords',True)
 return S.get_volume(G.create_shape(settings,e).geometry)
def validated_change(before,after):
 require(set(before)==set(after),'Node set changed')
 changed=[k for k in before if before[k]!=after[k]]
 require(len(changed)==1,'Exactly one authorized node change required')
 n,m=before[changed[0]],after[changed[0]]
 require(n.get('type')==m.get('type')=='slab','Not a slab')
 require(n.get('metadata',{}).get('globalId')==m.get('metadata',{}).get('globalId')==GID,'Wrong or missing source identity')
 require(sum(v.get('metadata',{}).get('globalId')==GID for v in before.values())==1,'Ambiguous source identity')
 require(all(isinstance(v,(int,float)) and math.isfinite(v) for v in [n.get('thickness'),m.get('thickness'),n.get('elevation'),m.get('elevation')]),'Invalid numeric input')
 require(abs(n['thickness']-.2)<TOL and abs(m['thickness']-.25)<TOL,'Unauthorized thickness')
 require(abs((m['elevation']-n['elevation'])-(m['thickness']-n['thickness']))<TOL,'Slab underside moved')
 x,y=copy.deepcopy(n),copy.deepcopy(m)
 for k in ['thickness','elevation']: x.pop(k,None);y.pop(k,None)
 require(x==y,'Unauthorized target properties changed')
 return changed[0],n['thickness'],m['thickness']
def main():
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('before',type=Path);p.add_argument('after',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
 require(sha(a.source)==SOURCE_SHA,'Source IFC hash mismatch')
 require(a.source.resolve()!=a.out.resolve(),'Source overwrite refused')
 before=json.loads(a.before.read_text());after=json.loads(a.after.read_text())
 node,old,new=validated_change(before,after)
 # Negative tests exercise the exact same gate.
 negatives={}
 for key in ['guid','polygon','extra_node','no_change','elevation']:
  trial=copy.deepcopy(after)
  if key=='guid':trial[node]['metadata']['globalId']='wrong'
  if key=='polygon':trial[node]['polygon']=[]
  if key=='extra_node':trial['unexpected']={}
  if key=='no_change':trial=copy.deepcopy(before)
  if key=='elevation':trial[node]['elevation']+=.1
  try:validated_change(before,trial)
  except ValueError:negatives[key]='PASS_REJECTED'
  else:raise ValueError('Unsafe change accepted: '+key)
 f=I.open(str(a.source)); original={e.id():str(e) for e in f}
 target=f.by_guid(GID);require(target.is_a('IfcSlab') and target.Name=='S-01','Source slab mismatch')
 reps=[r for r in target.Representation.Representations if r.RepresentationIdentifier=='Body']
 require(len(reps)==1 and len(reps[0].Items)==1,'Ambiguous representation')
 solid=reps[0].Items[0];require(solid.is_a('IfcExtrudedAreaSolid'),'Unsupported representation')
 require(len(f.get_inverse(solid))==1,'Shared extrusion; refuse')
 scale=U.calculate_unit_scale(f)
 require(abs(solid.Depth*scale-old)<TOL,'Source thickness mismatch')
 v0=volume(target);require(abs(v0-2.2)<TOL,'Baseline volume mismatch')
 solid.Depth=new/scale
 require(abs(volume(target)-2.75)<TOL,'Modified volume mismatch')
 changed=[e.id() for e in f if str(e)!=original[e.id()]]
 require(changed==[solid.id()],'Unexpected source IFC entity change')
 f.write(str(a.out));reopened=I.open(str(a.out))
 require(abs(volume(reopened.by_guid(GID))-2.75)<TOL,'Reopened volume mismatch')
 require(sha(a.source)==SOURCE_SHA,'Source changed')
 require({e.id():str(e) for e in reopened}=={e.id():str(e) for e in f},'STEP entity changes on save')
 baseline=a.out.with_name('patch_no_edit.ifc')
 require(baseline.resolve()!=a.source.resolve(),'Source overwrite refused')
 shutil.copyfile(a.source,baseline);require(sha(baseline)==SOURCE_SHA,'No-edit copy mismatch')
 sums=lambda m:sum(volume(e) for e in m.by_type('IfcBuildingElement'))
 result={'status':'PASS_SYNTHETIC_PARAMETER_PATCH','source_sha256':SOURCE_SHA,'output_sha256':sha(a.out),'node':node,'global_id':GID,'old_thickness_m':old,'new_thickness_m':new,'old_volume_m3':v0,'new_volume_m3':volume(reopened.by_guid(GID)),'baseline_total_m3':sums(I.open(str(a.source))),'edited_total_m3':sums(reopened),'changed_step_entity_ids':changed,'negative_tests':negatives,'source_unchanged':True,'scope':'One approved upward thickness edit of synthetic S-01 only; not arbitrary IFC edits'}
 require(abs(result['baseline_total_m3']-15.)<TOL and abs(result['edited_total_m3']-15.55)<TOL,'Total volume mismatch')
 print(json.dumps(result,indent=2));a.out.with_name('parameter-patch-report.json').write_text(json.dumps(result,indent=2))
if __name__=='__main__':main()
