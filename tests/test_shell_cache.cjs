const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
 const handlers={},reads=[],cached={body:'installed shell'};
 const context={URL,Promise,caches:{open:async()=>({match:async req=>req.url.endsWith('/app.js')?cached:undefined})},fetch:async req=>{reads.push(req.url);return {body:'network'}},self:{location:{origin:'https://sunday.test'},addEventListener:(name,fn)=>handlers[name]=fn}};
 vm.runInNewContext(fs.readFileSync('web/sw.js','utf8'),context);
 let response;handlers.fetch({request:{method:'GET',url:'https://sunday.test/app.js'},respondWith:p=>response=p});assert.equal(await response,cached);assert.equal(reads.length,0);
 handlers.fetch({request:{method:'GET',url:'https://sunday.test/style.css'},respondWith:p=>response=p});assert.equal((await response).body,'network');
 for(const path of ['/api/state','/api/chat']){let intercepted=false;handlers.fetch({request:{method:'GET',url:'https://sunday.test'+path},respondWith:()=>intercepted=true});assert.equal(intercepted,false)}
 console.log('Shell cache: immediate cached assets, missing-asset fallback, account APIs never cached');
})().catch(e=>{console.error(e);process.exit(1)});
