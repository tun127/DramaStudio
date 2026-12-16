const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm')
const ctx={}
vm.runInNewContext(fs.readFileSync('web/review.js','utf8'),ctx)
const rows=ctx.reviewShots([
 {line:'雾港，灯亮了',prompt:'远景',duration:3},
 {line:'雾港灯亮了！',prompt:'远景',duration:2},
 {line:'',locked:true,duration:5},
 {line:'雾港灯亮了，渔船回来了',file:'a',duration:1}
],true)
assert.equal(rows[0].notes.length,0)
assert.equal(rows[1].notes.length,2)
assert.equal(rows[2].notes.length,3)
assert.equal(rows[3].at,10)
assert.equal(rows[3].notes.length,2)
assert.equal(ctx.reviewShots([{file:'a',duration:3}],false)[0].notes.length,0)
