// Narrow compatibility shim for Pascal 1.1.6's extensionless relative ESM imports.
// Does not modify node_modules, relax package exports, or resolve missing files.
import { registerHooks } from 'node:module';
import { existsSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
registerHooks({
 resolve(specifier, context, nextResolve) {
  try { return nextResolve(specifier, context); }
  catch (error) {
   const parent=context.parentURL??'';
   if(error.code!=='ERR_MODULE_NOT_FOUND' && error.code!=='ERR_UNSUPPORTED_DIR_IMPORT') throw error;
   if(!/^\.\.?\//.test(specifier) || /\.(?:[cm]?js|json|node|wasm)$/.test(specifier)) throw error;
   const scope=parent.match(/^(file:.*\/node_modules\/@pascal-app\/[^/]+\/dist\/)/)?.[1];
   if(!scope) throw error;
   const base=new URL(specifier,parent);
   if(!base.href.startsWith(scope)) throw error;
   for(const candidate of [base.href+'.js',base.href.replace(/\/$/,'')+'/index.js']){
    const file=fileURLToPath(candidate);
    if(existsSync(file)&&statSync(file).isFile()){
     console.error('[pascal-esm-compat]',specifier,'=>',candidate);
     return nextResolve(candidate,context);
    }
   }
   throw error;
  }
 }
});
