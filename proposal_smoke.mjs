import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { convertIfcToPascalWithReport } from '@pascal-app/ifc-converter';
import { SlabNode } from '@pascal-app/core/schema';
import { SceneBridge, createPascalMcpServer } from '@pascal-app/mcp';
import { Client, InMemoryTransport } from '@modelcontextprotocol/client';
const require=createRequire(import.meta.url);
const fixture=path.resolve('control_IFC4.ifc');
const out=path.resolve('evidence'); await fs.mkdir(out,{recursive:true});
const write=(name,value)=>fs.writeFile(path.join(out,name),JSON.stringify(value,null,2));
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const input=await fs.readFile(fixture); const originalHash=sha(input);
assert.equal(originalHash,'311d1e526a9e48ddbf027a5b7190ef80189630e5a6fdb9840652de4eda5c6499');
const report={status:'BLOCKED',source_sha256:originalHash,node:process.version,stages:{}};
let client,server;
try {
  const wasmPath=path.dirname(require.resolve('web-ifc'))+path.sep;
  const {scene,report:conversion}=await convertIfcToPascalWithReport(new Uint8Array(input),undefined,{wasmPath,simplify:false});
  assert.ok(scene.rootNodeIds.length && Object.keys(scene.nodes).length,'Empty Pascal scene');
  await write('scene-import.json',scene); await write('conversion-report.json',conversion);
  report.stages.import={status:'EXECUTED',node_count:Object.keys(scene.nodes).length,report:conversion};
  const bridge=new SceneBridge();
  bridge.setScene(scene.nodes,scene.rootNodeIds,{collections:scene.collections});
  server=createPascalMcpServer({bridge});
  const [srvT,cliT]=InMemoryTransport.createLinkedPair();
  client=new Client({name:'sv-engine-lite-qa',version:'1.0.0'});
  await Promise.all([server.connect(srvT),client.connect(cliT)]);
  const tools=await client.listTools();assert.ok(tools.tools.some(t=>t.name==='get_scene'));
  const inspect=await client.callTool({name:'get_scene',arguments:{}});assert.ok(!inspect.isError,'MCP get_scene failed');
  await write('mcp-tools.json',tools); await write('mcp-scene.json',inspect);
  report.stages.mcp={status:'EXECUTED',tool_count:tools.tools.length};
  const original=structuredClone(bridge.getNodes());
  await write('scene-before-edit.json',original);
  // Direct IFC export is forbidden in this production contour.
  const gid='3aDa3j6qf43h$lTKIVNdHr';
  assert.ok(input.toString('utf8').includes(gid),'Unexpected synthetic fixture');
  const candidates=Object.values(original).filter(n=>n.metadata?.globalId===gid && n.type==='slab');
  assert.equal(candidates.length,1,'S-01 not exactly one native slab; refuse ambiguous edit');
  const target=candidates[0]; const slab=SlabNode.parse(target);
  assert.ok(Math.abs(slab.thickness-.2)<1e-6,'Initial thickness not 0.2 m');
  assert.ok(Number.isFinite(slab.elevation));
  bridge.updateNode(target.id,{thickness:.25,elevation:slab.elevation+.05});
  const updated=structuredClone(bridge.getNodes());
  const changed=Object.keys({...original,...updated}).filter(id=>JSON.stringify(original[id])!==JSON.stringify(updated[id]));
  assert.ok(changed.includes(target.id),'Pascal edit did not change target');
  await write('scene-edited.json',updated);await write('changed-ids.json',changed);
  report.stages.edit={status:'EXECUTED',target_id:target.id,source_global_id:gid,changed_ids:changed,expected_volume_m3:2.75};
  report.status='PENDING_APPROVED_PARAMETER_GATE';
} catch(e){report.error=String(e?.stack??e);report.status='BLOCKED_OR_FAIL';process.exitCode=1;}
finally {
  report.source_unchanged=sha(await fs.readFile(fixture))===originalHash;
  if(!report.source_unchanged){report.status='FAIL_SOURCE_CHANGED';process.exitCode=1;}
  await write('pascal-smoke.json',report);console.log(JSON.stringify(report,null,2));
  if(client)await client.close(); if(server)await server.close();
}