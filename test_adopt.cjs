const assert=require('node:assert/strict')
const vm=require('node:vm')
const code=require('node:fs').readFileSync('web/app.js','utf8')
const adopt=vm.runInNewContext(code.slice(code.indexOf('function adoptClip'),code.indexOf('let polling=false'))+';adoptClip')
const j={kind:'wan',args:{batch:'a',seed:1,prompt:'雨',file:'1.png'},id:'b',result:'1.mp4',state:'done'}
const shot={file:'1.png',seed:1,prompt:'雨'}
const s={...shot}
assert.equal(adopt(s,j),'used')
assert.equal(s.clip,j.result)
delete s.clip
assert.equal(adopt(JSON.parse(JSON.stringify(s)),j),false)
for(const change of [{locked:true},{file:'2.png'},{motion:'雪'},{seed:2},{clip:'chosen.mp4'}]){
 const changed={...shot,...change}
 assert.equal(adopt(changed,j),'candidate')
 assert.equal(changed.clip,change.clip)
}
for(const change of [{kind:'probe'},{state:'failed'},{args:{...j.args,batch:null}}]){
 assert.equal(adopt({...shot},{...j,...change}),false)
}
console.log('PASS adoption, overrides, reload, locks, manual jobs')
