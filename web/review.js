// Advisory only. Keep deliberate repetitions and silence editable.
function reviewShots(shots,voice){
 const clean=s=>String(s||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'')
 const pairs=s=>{const a=Array.from(s);return new Set(a.slice(1).map((ch,i)=>a[i]+ch))}
 const previous=[],pictures=new Map()
 let time=0
 return shots.map((s,i)=>{
  const at=time,notes=[],line=clean(s.line),pic=clean(s.prompt),chars=pairs(line)
  time+=Number(s.duration)||0
  if(!pic&&!s.file)notes.push('缺少画面描述')
  if(s.locked&&!s.file)notes.push('已锁定且缺图')
  if(voice&&!line)notes.push('无旁白')
  if(voice&&Array.from(line).length>s.duration*5)notes.push('配音可能延长镜头')
  if(pic&&pictures.has(pic))notes.push('画面描述同第 '+(pictures.get(pic)+1)+' 镜')
  if(pic)pictures.set(pic,i)
  if(line){
   const match=previous.find(x=>x.line===line||
    (Math.min(x.chars.size,chars.size)>=4&&[...chars].filter(c=>x.chars.has(c)).length>=.7*Math.min(chars.size,x.chars.size)))
   if(match)notes.push('旁白与第 '+(match.i+1)+' 镜相似')
   previous.push({i,line,chars})
  }
  return {at,notes}
 })
}
function readBoard(){
 const rows=reviewShots(p.shots,p.voice)
 $('readSummary').textContent=p.shots.length+' 镜 · 预计 '+totalSeconds()+' 秒 · '+rows.filter(r=>r.notes.length).length+' 镜有提示。点击镜头可编辑。时间按设定时长计算，配音可能延长成片。'
 $('readList').innerHTML=rows.map(({at,notes},i)=>{
  const s=p.shots[i]
  return '<button onclick="editFromReview('+i+')"><small>'+num(i)+'　'+Math.floor(at/60)+':'+String(at%60).padStart(2,'0')+'　'+s.duration+' 秒　'+esc(s.scene)+'</small><strong>'+
   esc(s.line||'（无台词）')+'</strong><span>'+esc(s.prompt||'未填画面')+'</span>'+
   (notes.length?'<em>'+esc(notes.join(' · '))+'</em>':'')+'</button>'
 }).join('')
 $('readBox').showModal()
 $('readBox').scrollTop=0
}
function editFromReview(i){
 $('readBox').close()
 tool='edit'
 selectShot(i)
 const input=document.querySelector('[data-path="shots.'+i+'.line"]')
 if(input&&!input.disabled)input.focus()
}
