// The CI-generated file is a fictional MCP SDK response, not actual account data.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {decodePrivateAccountCatalogResult,decodePrivateAccountCurrentListResult} from '../../plugin/web/apps-sdk-ui/src/reminders-account-contract.ts';
const f=JSON.parse(readFileSync(process.argv[2],'utf8'));
const c=decodePrivateAccountCatalogResult(f.catalog,performance.now());assert(c&&c.lists.length>0);
const alias=f.current._meta.remindersAccountV3.listAlias;assert(c.lists.some(x=>x.key===alias));
const detail=decodePrivateAccountCurrentListResult(f.current,performance.now(),alias);assert(detail&&detail.key===alias&&detail.nodes.length>0);
assert.equal(decodePrivateAccountCatalogResult(f.unavailable,performance.now()),null);
assert.equal(decodePrivateAccountCurrentListResult(f.unavailable,performance.now(),alias),null);
assert.equal(decodePrivateAccountCurrentListResult(f.current,performance.now(),'list-'+'f'.repeat(64)),null);
assert.equal(decodePrivateAccountCatalogResult({...f.catalog,structuredContent:f.catalog._meta.remindersAccountV3},performance.now()),null);
for(const k of ['catalog','current','unavailable']){
 const r=f[k];assert.deepEqual(r.content,[]);assert.deepEqual(Object.keys(r.structuredContent),['status']);assert.equal(r.resultType,'complete');assert.equal(r.isError,false);
}
console.log('PASS actual pinned SDK fictional private result -> UI decoder; public status only.');
