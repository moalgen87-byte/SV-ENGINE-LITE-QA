// Imported beams are topology-backed Pascal blocks. The converter's export API
// expects world-space triangle parts for blocks. Only accept triangles; do not
// fabricate missing topology or apply this adapter to unrelated block types.
import {getLevelElevations} from '@pascal-app/core';
export function beamMeshes(nodes){
 const meshes=new Map(),elevations=getLevelElevations(nodes);
 for(const node of Object.values(nodes)){
  if(node.type!=='block'||!['IFCBEAM','IFCBEAMSTANDARDCASE'].includes(node.metadata?.ifcType))continue;
  const level=nodes[node.parentId];
  if(level?.type!=='level')throw Error('Beam has no level '+node.id);
  const el=elevations.get(level.id);
  if(!el||!Number.isFinite(el.baseY))throw Error('Beam level elevation unavailable '+node.id);
  const building=nodes[el.buildingId??level.parentId];
  if(building?.type!=='building')throw Error('Beam has no building '+node.id);
  const [bx,by,bz]=building.position??[0,0,0],yaw=building.rotation?.[1]??0;
  const [px,py,pz]=node.position,rot=node.rotation??0;
  const c=Math.cos(rot),s=Math.sin(rot),bc=Math.cos(yaw),bs=Math.sin(yaw);
  const positions=[],indices=[],byId=new Map();
  for(const v of node.topology.vertices){
   if(byId.has(v.id))throw Error('Duplicate vertex');
   const [x,y,z]=v.position;
   const lx=c*x+s*z+px, ly=y+py+el.baseY, lz=-s*x+c*z+pz;
   const world=[bc*lx+bs*lz+bx,ly+by,-bs*lx+bc*lz+bz];
   if(!world.every(Number.isFinite))throw Error('Nonfinite beam vertex');
   byId.set(v.id,positions.length/3);positions.push(...world);
  }
  for(const face of node.topology.faces){
   if(face.vertexIds.length!==3)throw Error('Nontriangular imported beam face');
   const ids=face.vertexIds.map(id=>byId.get(id));
   if(ids.some(id=>id===undefined)||new Set(ids).size!==3)throw Error('Bad beam face');
   indices.push(...ids);
  }
  if(!positions.length||!indices.length)throw Error('Empty imported beam topology');
  meshes.set(node.id,[{positions,indices}]);
  console.log('BEAM_MESH',node.id,positions.length/3,indices.length/3);
 }
 return meshes;
}
