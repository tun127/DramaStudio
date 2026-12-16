let shelfRows=[]
$('shelf').onclick=async()=>{
 await save()
 shelfRows=await api('library')
 $('findProject').value=''
 $('shelfFilter').value='all'
 showShelf()
 $('shelfBox').showModal()
 $('findProject').focus()
}
$('findProject').oninput=$('shelfFilter').onchange=showShelf
function showShelf(){
 const q=$('findProject').value.trim().normalize('NFKC').toLowerCase(),mode=$('shelfFilter').value
 const rows=shelfRows.filter(r=>r.name.normalize('NFKC').toLowerCase().includes(q)&&
  (mode==='all'||(mode==='active'?r.active+r.paused:r.video)))
 $('shelfCount').textContent=rows.length?'找到 '+rows.length+' 个项目 · 按修改时间排序':'没有匹配的项目'
 $('shelfItems').replaceChildren()
 for(const r of rows){
  const card=document.createElement('article')
  const desc=[new Date(r.updated*1000).toLocaleDateString('zh-CN'),r.shots+' 镜']
  if(r.id===p?.id)desc.push('当前项目')
  if(r.active)desc.push(r.active+' 项待完成')
  if(r.paused)desc.push(r.paused+' 项暂停')
  card.innerHTML=(r.cover?'<img alt="" loading="lazy" src="/media/'+r.cover+'">':'<div class="no-cover">草稿</div>')+
   '<div><strong>'+esc(r.name)+'</strong><small>'+desc.join(' · ')+'</small><div class="row"><button class="mini">打开</button><button class="mini">查看任务</button>'+
   (r.video?'<a class="mini" download href="/media/'+r.video+'">下载最近成片</a>':'')+'</div></div>'
  card.querySelectorAll('button').forEach((btn,i)=>btn.onclick=async()=>{
   await openProject(r.id,i?3:r.shots?1:0)
   $('shelfBox').close()
  })
  $('shelfItems').append(card)
 }
}
