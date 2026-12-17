// Synthetic-only proposal transport through the actual Pascal scene bridge.
import fs from 'node:fs/promises';
import { createRequire } from 'node:module';
import path from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import { convertIfcToPascalWithReport } from '@pascal-app/ifc-converter';
import { SceneBridge } from '@pascal-app/mcp';
const req=createRequire(import.meta.url);
const [source,planPath,out]=process.argv.slice(2);
const data=await fs.readFile(source),hash=createHash('sha256').update(data).digest('hex');
const plan=JSON.parse(await fs.readFile(planPath,'utf8'));
const {scene}=await convertIfcToPascalWithReport(new Uint8Array(data),undefined,{wasmPath:path.dirname(req.resolve('web-ifc'))+path.sep,simplify:false});
const results=[];
for(const p of plan){
 assert.equal(p.source_sha256,hash);
 const bridge=new SceneBridge();bridge.setScene(structuredClone(scene.nodes),scene.rootNodeIds,{collections:scene.collections});
 const before=structuredClone(bridge.getNodes());
 const targets=Object.values(before).filter(n=>n.metadata?.globalId===p.global_id);
 if(targets.length!==1){results.push({proposal:p,status:'BLOCKED_NO_UNIQUE_PASCAL_NODE',matches:targets.length});continue;}
 const n=targets[0];assert.ok(!Object.hasOwn(n.metadata,'svApprovedProposal'));
 // This is a semantic proposal, not a change to the approximated Pascal visual solid.
 // Approval comes from the fixed QA plan, not from Pascal.
 const metadata={...n.metadata,svApprovedProposal:{source_sha256:p.source_sha256,global_id:p.global_id,operation:p.operation,old_m:p.old_m,new_m:p.new_m}};
 bridge.updateNode(n.id,{metadata});
 const after=structuredClone(bridge.getNodes());
 assert.deepEqual(Object.keys(after).sort(),Object.keys(before).sort());
 for(const id of Object.keys(before)){
  if(id===n.id){let stripped=structuredClone(after[id]);assert.deepEqual(stripped.metadata.svApprovedProposal,metadata.svApprovedProposal);delete stripped.metadata.svApprovedProposal;assert.deepEqual(stripped,before[id]);}
  else assert.deepEqual(after[id],before[id]);
 }
 results.push({status:'PROPOSAL_TRANSPORTED',node_type:n.type,node_id:n.id,payload:after[n.id].metadata.svApprovedProposal,proposal:p});
}
assert.equal(createHash('sha256').update(await fs.readFile(source)).digest('hex'),hash);
await fs.writeFile(out,JSON.stringify(results,null,2));
