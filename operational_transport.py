"""Synthetic only. Separate semantic transport from native visual editing."""
import json,subprocess,sys
from pathlib import Path
import ifcopenshell as I
from production_gate import apply,sha
D=Path('evidence');D.mkdir(exist_ok=True)
src=Path('control_IFC4.ifc')
assert sha(src)=='311d1e526a9e48ddbf027a5b7190ef80189630e5a6fdb9840652de4eda5c6499'
cases=[('F-01','extrusion_depth',.5,.6,1.8),('C-01','extrusion_depth',3,3.2,.768),('P-01','extrusion_depth',3,3.1,1.116),('W-01','extrusion_depth',3,3.2,2.8),('B-01','extrusion_depth',.6,.7,1.05),('S-01','extrusion_depth',.2,.25,2.75),('S-02','extrusion_depth',.2,.25,2.625),('S-03','extrusion_depth',.2,.25,2.875),('S-04','extrusion_depth',.2,.25,2),('W-01-O1','extrusion_depth',2,2.2,.88),('C-01','local_z',0,.1,.72)]
def run(source,cases,label):
 f=I.open(str(source));by={e.Name:e for e in f.by_type('IfcBuildingElement')+f.by_type('IfcOpeningElement')}
 plan=[];rows=[]
 for name,op,old,new,expected in cases:
  e=by[name];p={'source_sha256':sha(source),'global_id':e.GlobalId,'operation':op,'old_m':old,'new_m':new,'expected_net_m3':{e.GlobalId:expected},'approval':'APPROVED'}
  if name=='W-01-O1':p['expected_net_m3'][by['W-01'].GlobalId]=2.56
  plan.append(p)
 pp=D/f'{label}-plan.json';out=D/f'{label}-transport.json';pp.write_text(json.dumps(plan))
 subprocess.run(['node','--import','./pascal-esm-compat.mjs','proposal_transport.mjs',str(source),str(pp),str(out)],check=True,timeout=120)
 responses=json.loads(out.read_text());assert len(responses)==len(plan)
 for i,(p,r,case) in enumerate(zip(plan,responses,cases)):
  assert r['proposal']==p
  if r['status']=='BLOCKED_NO_UNIQUE_PASCAL_NODE':
   rows.append({'mark':case[0],'operation':case[1],'status':'BLOCKED','reason':r['status'],'matches':r['matches']});continue
  assert r['status']=='PROPOSAL_TRANSPORTED'
  assert r['payload']=={k:p[k] for k in ['source_sha256','global_id','operation','old_m','new_m']}
  try:
   dest=D/f'{label}-{i}.ifc';res=apply(source,dest,p)
   rows.append({'mark':case[0],'operation':case[1],'status':'PASS','node_type':r['node_type'],'volume':res['after'][p['global_id']]['net'],'expected':case[4],'unaffected_count':res['unaffected_count'],'source_unchanged':res['source_unchanged'],'result_sha256':res['result_sha256'],'output':str(dest)})
  except Exception as e:rows.append({'mark':case[0],'operation':case[1],'status':'FAIL','reason':str(e)})
 return rows
rows=run(src,cases,'initial')
if rows[1]['status']=='PASS':rows+=run(Path(rows[1]['output']),[('C-01','extrusion_depth',3.2,3.3,.792)],'repeat')
report={'scope':'synthetic IFC4, metadata proposal transport through Pascal, not native visual geometry editing; source IFC authority','rows':rows}
(D/'operational-transport-report.json').write_text(json.dumps(report,indent=2))
print('BEGIN_OPERATIONAL_REPORT');print(json.dumps(report,indent=2));print('END_OPERATIONAL_REPORT')
if any(r['status']=='FAIL' for r in rows):sys.exit(1)
