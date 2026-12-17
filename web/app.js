const $=id=>document.getElementById(id),esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const rand=()=>Math.floor(Math.random()*2e9),id=()=>crypto.randomUUID()
let p,tab=1,pos=0,jobs=[],health={models:[]},timer,dirty=false,saving,toastTimer
function toast(msg){$('toast').textContent=msg;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').textContent='',4500)}
window.onunhandledrejection=e=>toast(e.reason.message||'操作失败')
async function api(path,b){
 const r=await fetch('/api/'+path,b===undefined?{}:{method:'POST',body:b instanceof Blob?b:JSON.stringify(b),headers:b instanceof Blob?{}:{'Content-Type':'application/json'}})
 const v=await r.json().catch(()=>null)
 if(!r.ok)throw Error(v?.detail||'请求失败，请检查服务窗口')
 return v
}
function mark(){dirty=true;$('sync').textContent='有修改';clearTimeout(timer);timer=setTimeout(save,750)}
async function save(){
 if(saving)await saving
 if(!dirty)return
 dirty=false
 saving=api('save',p).then(v=>{p.rev=v.rev;$('sync').textContent=dirty?'有修改':'已保存 · v'+v.rev;if($('projects').selectedOptions[0])$('projects').selectedOptions[0].textContent=v.name})
 .catch(e=>{dirty=true;throw e}).finally(()=>saving=null)
 await saving
 if(dirty)await save()
}
window.onbeforeunload=e=>{if(dirty||saving){e.preventDefault();e.returnValue=''}}
function shot(a={}){return {id:id(),view:'中景 · 固定',duration:3,scene:'',cast:[],line:'',prompt:'',seed:rand(),file:'',files:[],locked:false,...a}}
function ask(title,hint,action,withName=false){
 const box=$('actionBox'), input=$('newName')
 $('actionTitle').textContent=title
 $('actionHint').textContent=hint
 $('nameField').hidden=!withName
 input.value='';input.disabled=!withName
 $('proceed').textContent=action
 $('proceed').disabled=withName
 input.oninput=()=>{$('proceed').disabled=!input.value.trim()}
 $('back').onclick=()=>box.close('cancel')
 $('actionForm').onsubmit=e=>{e.preventDefault();if(!withName||input.value.trim())box.close('ok')}
 return new Promise(resolve=>{
  box.returnValue=''
  box.onclose=()=>resolve(box.returnValue==='ok'?(withName?input.value.trim():true):null)
  box.showModal();(withName?input:$('back')).focus()
 })
}
async function create(demo=false){
 await save()
 const name=demo?'雨夜来信 · 示例':await ask('新建项目','当前项目将保留，可从顶部列表切换。','创建项目',true)
 if(!name?.trim())return
 let q={name,style:'电影感，冷蓝雨夜，暖色灯光，细腻胶片质感',text:'',script:'',people:[],places:[],shots:[shot()],model:health.models.find(m=>m.startsWith('qwen2.5:'))||health.models[0]||''}
 if(demo){
  q.text='一封十二年前寄出的信，在雨夜回到了旧公寓。信封里只有一把黄铜钥匙。'
  q.script='外景 · 雨夜。旧楼只有一扇窗亮着。\n内景 · 书桌。一封未署名的信摆在台灯下。\n特写 · 信封开启，露出一把钥匙。'
  q.places=[{name:'旧公寓',look:'雨夜老楼，蓝色雨幕，一扇橙黄色的窗户'},{name:'书房',look:'旧木桌，暖灯，窗外是蓝色雨夜'}]
  q.shots=await Promise.all(['夜里十一点，整栋楼只剩一盏灯。','那封信，迟到了十二年。','里面只有一把钥匙。'].map(async(line,i)=>{
    const file=await api('upload',await (await fetch('/web/rain'+i+'.png')).blob())
    return shot({line,file,files:[file],scene:i?'书房':'旧公寓',view:['远景 · 仰拍','近景 · 俯拍','特写 · 固定'][i],prompt:['雨夜中的老公寓，湿润的树枝，一扇亮灯的窗','桌面上有一个米白色信封，窗外布满雨滴','旧黄铜钥匙压在打开的象牙色信封上，浅景深'][i]})
  }))
 }
 await openProject((await api('save',q)).id,demo?1:0)
}
async function openProject(key,t=1){
 await save()
 const list=await api('projects')
 if(!list.length)return create(true)
 p=await api('projects/'+(key||list[0].id));pos=0;tool='edit';filter='all';limit=12;jobs=[]
 $('projects').innerHTML=list.map(x=>'<option value="'+x.id+'">'+esc(x.name)+'</option>').join('')
 $('projects').value=p.id;$('sync').textContent='已保存 · v'+p.rev
 $('queue').disabled=false;show(p.comicMode&&!key?3:t);await poll()
}
function button(label,action,cls='',disabled=false){return '<button class="'+cls+'" onclick="'+action+'" '+(disabled?'disabled':'')+'>'+label+'</button>'}
function field(label,path,value,rows=0,disabled=false){
 const tag=rows?'textarea':'input'
 const attrs=path==='visualGuide'?'maxlength="240" ':path.endsWith('.duration')?'type="number" min="1" max="15" step="1" ':''
 return '<label class="field">'+label+'<'+tag+' '+attrs+'data-path="'+path+'" '+(disabled?'disabled ':'')+(rows?'rows="'+rows+'">'+esc(value)+'</textarea>':'value="'+esc(value)+'">')+'</label>'
}
$('main').oninput=e=>{
 const path=e.target.dataset.path
 if(!path)return
 const keys=path.split('.'),key=keys.pop(),obj=keys.reduce((v,k)=>v[k],p)
 obj[key]=key==='cast'?e.target.value.split(/[,，、]/).map(v=>v.trim()).filter(Boolean):['duration','seed'].includes(key)?Number(e.target.value):e.target.value
 mark()
 if(key==='text'&&$('storyLength'))updateLength()
 if(key==='duration'&&$('totalSeconds')){
  $('totalSeconds').textContent=totalSeconds()
  $('duration'+pos).textContent=obj[key]||0
 }
 if(key==='line'&&$('cap'))$('cap').textContent=obj[key]
}
const labels=['剧本创作','分镜工作台','角色与场景','任务与成片']
const paths=[
 'M5 4h9l5 5v11H5z M14 4v5h5 M9 12h6 M9 16h4',
 'M3 5h18v14H3z M8 5v14 M16 5v14 M3 10h5 M3 14h5 M16 10h5 M16 14h5',
 'M4 20v-2a5 5 0 0 1 10 0v2 M9 4a3.5 3.5 0 1 0 .01 7A3.5 3.5 0 0 0 9 4 M16 5a3 3 0 0 1 0 6 M16 14q5 0 5 6',
 'M3 5h18v14H3z M10 9l5 3-5 3z'
]
function icon(d){
 return '<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="'+d+'"/></svg>'
}
function show(t=tab){
 const switched=t!==tab
 tab=t
 $('tabs').innerHTML=labels.map((n,i)=>'<button aria-current="'+(i===tab?'page':'false')+'" onclick="show('+i+')">'+icon(paths[i])+n+'</button>').join('')
 const opened=tab===3?[...document.querySelectorAll('.job details[open]')].map(el=>[el.closest('.job').dataset.id,el.querySelector('summary').textContent,el.querySelector('video')]):[]
 $('main').dataset.tab=tab
 $('main').innerHTML=[story,board,assets,history][tab]()
 for(const [id,title,video] of opened){
  const detail=[...document.querySelectorAll('.job[data-id="'+id+'"] details')].find(el=>el.querySelector('summary').textContent===title)
  if(detail){
   detail.open=true
   if(video){
    const resume=!video.paused
    detail.querySelector('video').replaceWith(video)
    if(resume)video.play().catch(()=>{})
   }
  }
 }
 if(tab===0)describeMode()
 if(tab===3)tickTasks()
 if(switched)window.scrollTo(0,0)
 if(tab===1){
  const strip=document.querySelector('.strip'),thumb=strip.querySelector('.on')
  if(thumb)strip.scrollLeft=thumb.offsetLeft-(strip.clientWidth-thumb.clientWidth)/2
 }
}
let following=null,launching=false
const modes={quick:'快速运镜',highlight:'首镜动态',full:'全镜动态'}
function modeOptions(selected){
 return Object.entries(modes).map(([k,v])=>'<option value="'+k+'" '+(k===selected?'selected':'')+'>'+v+'</option>').join('')
}
function musicChoices(selected){
 const names={off:'无配乐',tide:'远航 · 明亮',dusk:'暮色 · 舒缓',drift:'暗流 · 悬疑'}
 return Object.entries(names).map(([k,v])=>'<option value="'+k+'" '+(selected===k?'selected':'')+'>'+v+'</option>').join('')
}
function comicControls(){
 return '<section class="comic"><div class="comic-head"><h2>一键生成漫剧</h2><small>中文旁白 · 竖屏 MP4</small></div>'+
 '<div class="comic-options"><label>漫画风格<select id="comicStyle"><option value="color">彩色条漫</option><option value="ink">国风水墨</option><option value="anime">日系动画</option></select></label>'+
 '<label>篇幅<select id="panelCount" onchange="describeMode()"><option value="4">4 镜短篇</option><option value="8">8 镜故事</option><option value="12">12 镜长篇</option></select></label>'+
 '<label>制作模式<select id="comicMode" onchange="describeMode()">'+modeOptions('quick')+'</select></label>'+
 '<label>背景配乐<select id="scoreChoice">'+musicChoices('tide')+'</select></label></div>'+
 '<p id="modeHint">4 张漫画图缓慢推拉，无需视频模型。自动创建独立项目。</p>'+
 button(icon(paths[3])+'一键生成漫剧','launchComic()','primary',launching)+
 button('先看分镜','launchComic(true)','',launching)+'<small>先看分镜只生成可编辑草稿，确认后再制作。</small></section>'
}
function describeMode(){
 const count=Number($('panelCount').value)
 $('modeHint').textContent={quick:count+' 张漫画图缓慢推拉，无需视频模型。',highlight:'首镜用 Wan 生成约 2 秒动态画面，自动适配至多约 4 秒，余下 '+(count-1)+' 镜使用推拉运镜。',full:'生成 '+count+' 段 Wan 视频，每镜约 2 秒原片，按时长最多慢放至约 4 秒，余下定格。耗时较长。'}[$('comicMode').value]+'自动创建独立项目。'
 updateLength()
}
function updateLength(){
 const size=Array.from(p.text.trim()).length,max=Number($('panelCount').value)*375
 $('storyLength').textContent=size+' / '+max+' 字'+(size>max?' · 请增加镜头或精简故事':'')
 $('storyLength').classList.toggle('error',size>max)
}
async function checkLocal(images,motion,exportVideo,voice){
 const box=$('checking')
 if(box.open)return false
 box.showModal()
 let report
 try{
  report=await Promise.race([
   api('preflight',{images,motion,export:exportVideo,voice}),
   new Promise(resolve=>box.onclose=()=>resolve(null))
  ])
  if(!report||!box.open)return false
 }finally{box.onclose=null;if(box.open)box.close()}
 if(!report.errors.length)return true
 await ask('制作环境需要处理',report.errors.join('　'),'知道了')
 return false
}
async function launchComic(review=false){
 if(launching)return
 if(!p.text.trim()){document.querySelector('[data-path=text]').focus();return toast('请先填写故事或创意')}
 if(!p.model&&$('writer').value){p.model=$('writer').value;mark()}
 if(!health.models.includes(p.model))return toast('请先选择在线的本机编剧模型')
 if(!review&&(!health.comfy||!health.video))return toast('请启动 ComfyUI 并检查视频编码环境，然后重新检测')
 const panelCount=Number($('panelCount').value),music=$('scoreChoice').value
 if(Array.from(p.text.trim()).length>panelCount*375)return toast('请增加镜头数或精简故事')
 const source=p.id,mode=$('comicMode').value,style=$('comicStyle').value
 launching=true
 try{
  await save()
  if(p.id!==source)return
  const rev=p.rev
  if(!review&&!await checkLocal(true,mode!=='quick',true,true))return
  if(p.id!==source||dirty||saving||p.rev!==rev)return toast('项目已变化，请重新开始')
  const count=await api('jobs/'+source,{rev:p.rev,kind:'comic',review,fitMotion:true,mode,style,count:panelCount,music})
  if(!count)return toast('编剧任务已在队列中')
  following=source
  if(p.id===source){filterJobs('all');await poll()}
 }finally{launching=false}
}
function comicProgress(){
 if(!p.comicMode)return ''
 const batch=jobs.find(j=>j.args?.mode&&j.args.mode!=='batch')?.args.batch
 if(!batch)return ''
 const group=jobs.filter(j=>j.args?.batch===batch)
 const final=group.find(j=>j.kind==='video')
 const running=group.find(j=>j.state==='running')
 const done=group.filter(j=>j.state==='done').length
 const status=final?.result?'漫剧已完成':group.some(j=>j.state==='failed')?'有任务失败，请检查下方记录':running?({image:'正在绘制关键帧',wan:'正在生成动态片段',video:final?.args.voice?'正在配音与合成':'正在合成'})[running.kind]:group.some(j=>j.state==='paused')?'批次已暂停':group.some(j=>j.state==='queued')?'排队中':'批次已停止'
 return '<div class="comic-result"><div><h2>'+status+'</h2><small>'+esc(modes[p.comicMode])+' · '+done+' / '+group.length+' 项已完成</small></div>'+
 (final?.result?'<a class="download" href="/media/'+final.result+'" download="DramaStudio-'+final.id.slice(0,8)+'.mp4">下载漫剧 MP4</a>':'')+
 button('查看分镜','show(1)')+'</div>'
}

function story(){
 const selected=p.model||health.models.find(m=>m.startsWith('qwen2.5:'))||health.models[0]||''
 return '<h1>剧本创作</h1><div class="cols"><section class="panel"><h2>故事与风格</h2>'+field('项目名称','name',p.name)+field('手动创作风格 · 漫剧使用下方预设','style',p.style)+field('故事或创意　<small id="storyLength"></small>','text',p.text,5)+
 '<label class="field">本机编剧模型 · Ollama<select id="writer" onchange="p.model=this.value;mark()"><option value="">选择模型</option>'+health.models.map(m=>'<option '+(selected===m?'selected':'')+'>'+esc(m)+'</option>').join('')+'</select></label>'+
 '<details class="visual-guide" '+(p.visualGuide?'open':'')+'><summary>统一画面设定 · 可选</summary>'+field('全片共用的外观、服饰、环境与光线（最多 240 字）','visualGuide',p.visualGuide||'',3)+'<p>例如：小船只有一面三角红帆，深蓝船身，浓雾夜景，冷色月光。用于漫剧编剧和后续出图，已有素材保持不变。</p></details>'+comicControls()+'</section><section class="panel"><h2>手动创作</h2><p>沿用左侧故事和画面风格，先审稿再制作。</p>'+button('AI 改编并拆镜',"run('script')",'',!health.models.length)+'<p>新稿保存在任务页，确认采用后更新分镜。</p><hr>'+'<h2>分场剧本</h2>'+field('每行一个镜头，单行按句号拆分','script',p.script,15)+button('按行拆镜','splitLines()')+' '+button('查看分镜','show(1)')+'</section></div>'
}
async function replaceShots(shots){
 if(!shots.length||!await ask('替换分镜','现有分镜及选图将被替换。需要保留时请先导出 JSON。','确认替换'))return false
 p.shots=shots;tool='edit';pos=0;mark();show(1);return true
}
function splitLines(){
 const lines=(p.script||p.text).split(/\n/).map(x=>x.trim()).filter(Boolean)
 if(!lines.length)return toast('先填写故事或分场剧本')
 const chunks=lines.length===1?lines[0].split(/(?<=[。！？!?])/u).filter(x=>x.trim()):lines
 replaceShots(chunks.map(prompt=>shot({prompt})))
}
function assets(){
 return '<h1>角色与场景</h1><p>在分镜中填写相同名称，生成时会自动附加外貌和布景描述。文本约束无法锁定人脸。</p><div class="cols">'+['people','places'].map((k,i)=>'<section class="panel"><h2>'+['角色档案','场景档案'][i]+'</h2>'+p[k].map((a,n)=>field('名称',k+'.'+n+'.name',a.name)+field(i?'布景与光线':'外貌与服装',k+'.'+n+'.look',a.look,3)+button('移除',"p."+k+".splice("+n+",1);mark();show()",'mini')+'<hr>').join('')+button('＋ 添加'+(i?'场景':'角色'),"p."+k+".push({name:'',look:''});mark();show()")+'</section>').join('')+'</div>'
}
const num=n=>String(n+1).padStart(2,'0'),current=()=>p.shots[pos]
function totalSeconds(){return p.shots.reduce((v,x)=>v+(Number(x.duration)||0),0)}
let tool='edit'
function setTool(name){
 tool=name
 document.querySelector('.editor').dataset.tool=name
 document.querySelectorAll('.tool-switch button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.name===name)))
}
function selectShot(n){
 if(n<0||n>=p.shots.length)return
 pos=n;show(1)
}
document.addEventListener('keydown',e=>{
 if(tab!==1||!p||e.defaultPrevented||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||
   document.querySelector('dialog[open]')||e.target.closest('input,textarea,select,video,[contenteditable]'))return
 if(['ArrowLeft','ArrowRight'].includes(e.key)){
  e.preventDefault();selectShot(pos+(e.key==='ArrowRight'?1:-1))
 }
})
function stillOnly(s){return ['hold','pan'].includes(s.take)}
function takeOptions(s){
 const items={auto:'跟随整集 · 有片段时复用',wan:'优先 Wan · 缺片时生成',pan:'只用原图 · 缓慢推拉',hold:'只用原图 · 固定画面'}
 return '<label class="field">本镜出片方式<select '+(s.locked?'disabled':'')+' onchange="current().take=this.value;mark();show()">'+
  Object.entries(items).map(([k,label])=>'<option value="'+k+'" '+(s.take===k?'selected':'')+'>'+label+'</option>').join('')+'</select></label>'+
  (stillOnly(s)&&s.clip?'<small>本镜视频已保留，切回跟随整集可恢复。</small>':'')
}
function board(){
 const s=current(),lock=s.locked
 const f=(label,k,n=0)=>field(label,'shots.'+pos+'.'+k,s[k],n,lock)
 const count=p.shots.length
 const stats=p.shots.filter(x=>x.file).length+' / '+count+' 已选图　·　'+p.shots.filter(x=>x.clip&&!stillOnly(x)).length+' 动态　·　<span id="totalSeconds">'+totalSeconds()+'</span> 秒'
 const actions=button('通读分镜','readBoard()')+(p.comicMode?'<select aria-label="整集制作模式" onchange="p.comicMode=this.value;mark()">'+modeOptions(p.comicMode)+'</select>':'')+'<label class="voice"><input type="checkbox" '+(p.voice?'checked':'')+' onchange="p.voice=this.checked;mark()">中文配音</label>'+button('批量补图',"run('image',true)")+button('批量图生视频',"startBatch('batch')")+
   button('导出整集',"run('video')")+button(icon('M5 4l14 8-14 8z')+'一键生成整集',"startBatch('episode')",'primary')
 const strip=p.shots.map((x,i)=>
  '<button class="thumb '+(i===pos?'on':'')+'" aria-pressed="'+(i===pos)+'" aria-label="镜头 '+num(i)+'" title="'+esc(x.prompt||'待填写')+'" onclick="selectShot('+i+')">'+
  (x.file?'<img loading="lazy" alt="" src="/media/'+x.file+'">':'待选图')+
  '<span><b>'+num(i)+'</b><em><i id="duration'+i+'">'+x.duration+'</i>s</em></span>'+
  (x.clip||x.locked||stillOnly(x)?'<small>'+(stillOnly(x)?(x.take==='hold'?'静帧 ':'推拉 '):x.clip?'▶ ':'')+(x.locked?'锁定':'')+'</small>':'')+'</button>').join('')
 const preview=s.clip&&!stillOnly(s)?'<video controls playsinline preload="metadata" poster="/media/'+s.file+'" src="/media/'+s.clip+'"></video>':
   s.file?'<img alt="镜头 '+num(pos)+' 预览" src="/media/'+s.file+'">':'<div class="empty">'+icon('M3 4h18v16H3z M3 17l6-6 4 4 3-3 5 5 M15 8h1')+'<p>等待生成关键帧</p>'+button('导入图片',"$('pic').click()",'',lock)+'</div>'
 const versions=s.files.map((x,n)=>'<button aria-label="使用图片版本 '+(n+1)+'" class="'+(x===s.file?'on':'')+'" onclick="choose('+n+')" '+(lock?'disabled':'')+'><img alt="" src="/media/'+x+'"></button>').join('')
 return '<div class="board-head"><div><h1>'+esc(p.name)+'</h1><small>'+stats+'</small></div><div class="actions">'+actions+'</div></div>'+
 '<details class="soundtrack"><summary>背景配乐 · '+({tide:'远航',dusk:'暮色',drift:'暗流'}[p.music]||'关闭')+'</summary><div class="row">'+
 '<label class="field">乐曲<select onchange="p.music=this.value;mark();this.closest(&quot;details&quot;).querySelector(&quot;summary&quot;).textContent=this.selectedOptions[0].textContent">'+musicChoices(p.music||'off')+'</select></label>'+
 '<label class="field">配乐音量 <output>'+(p.musicLevel??28)+'</output>%<input type="range" min="0" max="100" value="'+(p.musicLevel??28)+'" oninput="p.musicLevel=Number(this.value);this.previousElementSibling.textContent=this.value;mark()"></label></div><p>旁白出现时自动压低配乐。调整后点击「导出整集」即可重新混音。</p></details>'+
 '<label class="voice"><input type="checkbox" '+(p.burnCaptions!==false?'checked':'')+' onchange="p.burnCaptions=this.checked;mark()">字幕烧录到画面 · 关闭后仍导出 SRT</label>'+
 '<label class="voice"><input type="checkbox" '+(p.fitMotion?'checked':'')+' onchange="p.fitMotion=this.checked;mark()">动态镜头自动慢放 · 最低半速，超过约 4 秒定格</label>'+
 '<div class="reel"><div class="strip">'+strip+button('＋ 新镜头','addShot()')+'</div>'+
 '<div class="jump"><label>镜头<select aria-label="跳转镜头" onchange="selectShot(Number(this.value))">'+p.shots.map((x,i)=>'<option value="'+i+'" '+(i===pos?'selected':'')+'>'+num(i)+' / '+count+'</option>').join('')+'</select></label>'+
 button('‹','selectShot(pos-1)','mini',!pos)+button('›','selectShot(pos+1)','mini',pos===count-1)+'</div></div>'+
 '<div class="editor" data-tool="'+tool+'"><section class="panel monitor"><div class="preview">'+preview+'<div class="caption" id="cap">'+esc(s.line)+'</div></div>'+
 '<div class="row"><small>'+(s.clip&&!stillOnly(s)?'动态预览':'关键帧预览')+'　·　9:16</small><span class="grow"></span>'+button('导入图片',"$('pic').click()",'mini',lock)+'</div></section>'+
 '<div class="tool-switch">'+['edit','side'].map((k,i)=>'<button data-name="'+k+'" aria-pressed="'+(tool===k)+'" onclick="setTool(this.dataset.name)">'+['编辑镜头','生成素材'][i]+'</button>').join('')+'</div>'+
 '<section class="panel edit"><div class="row"><h2>镜头 '+num(pos)+'</h2><span class="grow"></span>'+button(lock?'解锁':'锁定','current().locked=!current().locked;mark();show()','mini')+'</div>'+
 '<div class="row">'+f('景别与运镜','view')+f('时长（1–15 秒）','duration')+'</div><div class="row">'+f('场景','scene')+f('角色 · 逗号分隔','cast')+'</div>'+f('画面描述','prompt',3)+f('台词与字幕','line',2)+takeOptions(s)+
 '<div class="row reorder">'+button('前移','move(-1)','mini',!pos)+button('后移','move(1)','mini',pos===count-1)+'<span class="grow"></span>'+button('＋ 插入','addShot()','mini')+button('删除','removeShot()','mini danger',lock||count===1)+'</div></section>'+
 '<section class="panel side"><div class="row"><h2>生成图片</h2><span class="grow"></span><small>Z-Image Turbo</small></div>'+
 '<div class="pair">'+button('生成此镜',"run('image')",'primary',lock)+button('换种子生成',"current().seed=rand();mark();show();run('image')",'',lock)+'</div>'+
 '<input hidden id="pic" type="file" accept="image/*" onchange="upload(this.files[0])">'+
 (versions?'<small>图片版本 · '+s.files.length+'</small><div class="versions">'+versions+'</div>':'')+
 '<hr><div class="row"><h2>生成视频</h2><span class="grow"></span><small>Wan 5B</small></div>'+
 f('动作描述 · 留空使用画面描述','motion',2)+button('图生视频 · 2.04 秒',"run('wan')",'wide',!s.file)+
 (s.clip?button('改回静图','delete current().clip;mark();show()','wide',lock):'')+
 '<p>'+(s.file?'单镜在任务页选用，批量生成自动采用。':'先生成或导入图片，再生成视频。')+'</p>'+
 '<details><summary>高级设置</summary><label class="field">生成尺寸<select onchange="p.hd=this.selectedIndex===1;mark()"><option>432 × 768</option><option '+(p.hd?'selected':'')+'>576 × 1024</option></select></label>'+f('随机种子','seed')+
 button('静帧链路自检',"run('probe')",'',!s.file)+'<p>自检只重复首帧。视频为 49 帧、24 fps，导出时可按时长裁剪、慢放或定格。</p></details></section></div>'
}
function addShot(){tool='edit';p.shots.splice(++pos,0,shot());mark();show()}
function move(d){const s=p.shots.splice(pos,1)[0];pos+=d;p.shots.splice(pos,0,s);mark();show()}
async function removeShot(){if(await ask('删除此镜头？','历史任务仍会保留。','删除')){p.shots.splice(pos,1);pos=Math.min(pos,p.shots.length-1);mark();show()}}
function choose(n){if(!current().locked){if(current().file!==current().files[n])delete current().clip;current().file=current().files[n];mark();show()}}
async function upload(file){
 if(!file)return
 const s=current(),url=await api('upload',file)
 s.files.push(url);if(!s.locked){delete s.clip;s.file=url};mark();show()
}
async function startBatch(mode){
 const episode=mode==='episode'
 const targets=p.shots.filter(x=>!x.locked&&!x.clip&&(episode||x.file))
 const videos=targets.filter(x=>!stillOnly(x)&&(!episode||x.take==='wan'||!['quick','highlight'].includes(p.comicMode)||(p.comicMode==='highlight'&&x===p.shots[0]))).length
 const missing=targets.filter(x=>!x.file).length
 if(!episode&&!videos)return toast('请先选图，锁定、只用原图或已采用片段的镜头会跳过')
 const project=p.id
 const snapshot=()=>JSON.stringify([p.shots,p.comicMode,p.voice,p.music,p.musicLevel,p.fitMotion,p.burnCaptions,p.visualGuide,p.style,p.people,p.places,p.hd])
 const revision=snapshot()
 const hint=episode
  ? '按当前分镜补 '+missing+' 张图、生成 '+videos+' 段视频，自动导出 '+totalSeconds()+' 秒整集。'+(p.voice?'配音长于镜头时自动延长。':p.music&&p.music!=='off'?'仅配乐。':'无声。')+'保留锁定和逐镜设置，按需复用已有片段。'+(videos?(p.fitMotion?'每段约 2 秒，最多慢放至约 4 秒，余下定格。':'每段动态约 2 秒，余下时间定格。'):'')
  : '将串行生成 '+videos+' 个片段，每段约 2 秒。完成后自动采用，跳过已锁定、只用原图、无图和已采用片段的镜头。'
 if(!await ask(episode?'一键生成整集':'批量图生视频',hint+' 多镜头可能耗时较长，可在任务页停止排队。','开始生成'))return
 if(!await checkLocal(missing>0,videos>0,episode,!!p.voice))return
 if(project!==p.id||snapshot()!==revision)return toast('分镜已更新，请重新确认')
 await save()
 if(project!==p.id||snapshot()!==revision)return toast('分镜已更新，请重新确认')
 const n=await api('jobs/'+project,{kind:mode,rev:p.rev})
 toast('已加入 '+n+' 个任务')
 filterJobs('all');await poll()
}
async function stopBatch(batch){
 const project=p.id
 if(await ask('停止这批任务？','正在运行的任务会继续完成，已完成的结果会保留。','取消排队')){
  const n=await api('batches/'+project+'/'+batch+'/cancel',{})
  toast('已取消 '+n+' 个排队任务');await poll()
 }
}
async function controlBatch(batch,action){
 const id=p.id
 if(action==='continue'){
  const group=jobs.filter(j=>j.args?.batch===batch)
  const pending=group.filter(j=>['failed','cancelled'].includes(j.state)).length
  if(!await ask('续做未完成项？','按原批次参数恢复 '+pending+' 项失败或取消的任务，包括主动取消的任务。已完成的素材会复用，后续编辑不参与本次制作。','确认续做')||p.id!==id)return
 }
 const count=await api('batches/'+id+'/'+batch+'/'+action,{})
 if(id!==p.id)return
 const label={pause:'已暂停排队，当前任务将完成',resume:'已恢复排队',retry:'已重新排队失败项',continue:'已恢复未完成项'}
 toast(count?label[action]+' · '+count+' 项':'没有需要处理的任务')
 await poll()
}
function clockText(seconds){
 const n=Math.max(0,Math.floor(seconds))
 const pad=x=>String(x).padStart(2,'0')
 return (n>=3600?Math.floor(n/3600)+':':'')+pad(Math.floor(n%3600/60))+':'+pad(n%60)
}
function estimateBatch(group,all,now){
 if(group.some(j=>j.state==='paused'))return '暂停期间不估时'
 const pending=group.filter(j=>['running','queued'].includes(j.state))
 if(!pending.length)return ''
 let seconds=0
 for(const kind of ['image','wan']){
  const tasks=pending.filter(j=>j.kind===kind)
  if(!tasks.length)continue
  const samples=all.filter(j=>j.kind===kind&&j.state==='done'&&j.started&&j.finished>j.started)
    .slice(0,5).map(j=>j.finished-j.started).sort((a,b)=>a-b)
  if(!samples.length)return '等待本项目首个'+(kind==='wan'?'动态片段':'关键帧')+'完成后估时'
  const median=samples[Math.floor(samples.length/2)]
  for(const j of tasks){
   const elapsed=j.state==='running'&&j.started?Math.max(0,now-j.started):0
   seconds+=Math.max(0,median-elapsed)
  }
 }
 return seconds?'出图与采样预计还需约 '+Math.ceil(seconds/60)+' 分钟 · 不含排队和合成':''
}
function tickTasks(){
 const now=Date.now()/1000
 for(const el of document.querySelectorAll('[data-started]')){
  el.textContent=clockText(now-Number(el.dataset.started))
 }
 const eta=$('eta')
 if(eta)eta.textContent=estimateBatch(jobs.filter(j=>j.args?.batch===eta.dataset.batch),jobs,now)
}
function batchStatus(){
 const latest=jobs.find(j=>j.args?.batch&&['paused','running','queued'].includes(j.state))||jobs.find(j=>j.args?.batch)
 if(!latest)return ''
 const batch=latest.args.batch, items=jobs.filter(j=>j.args?.batch===batch)
 const count=state=>items.filter(j=>j.state===state).length
 const finished=count('done')+count('failed')+count('cancelled')
 const action=(label,key)=>button(label,"controlBatch('"+batch+"','"+key+"')")
 const controls=[
  count('queued')?action('暂停排队','pause'):'',
  count('paused')?action('继续排队','resume'):'',
  count('failed')&&!count('paused')?action('重试失败项','retry'):'',
  count('cancelled')&&finished===items.length?action('续做未完成项','continue'):'',
  count('queued')||count('paused')?button('停止排队',"stopBatch('"+batch+"')"):''
 ].join('')
 const summary=['完成 '+count('done')+' / '+items.length,'运行 '+count('running'),'排队 '+count('queued')]
 for(const [k,name] of [['paused','暂停'],['failed','失败'],['cancelled','取消']]){
  if(count(k))summary.push(name+' '+count(k))
 }
 return '<section class="panel row batch"><strong>'+(latest.args.mode==='batch'?'批量图生视频':'整集生成')+'</strong><span>'+summary.join('　')+'</span><span class="grow"></span>'+controls+'<progress aria-label="已结束任务" max="'+items.length+'" value="'+finished+'"></progress><small id="eta" data-batch="'+batch+'"></small></section>'
}
async function run(kind,batch=false){
 if(kind==='script'&&!p.model&&$('writer')?.value){p.model=$('writer').value;mark()}
 await save()
 const ids=batch?p.shots.filter(s=>!s.locked&&!s.file).map(s=>s.id):[current().id]
 const n=await api('jobs/'+p.id,{kind,rev:p.rev,ids})
 toast(n?'已加入 '+n+' 个任务':'任务已在队列中')
 if(kind!=='image')filterJobs('all')
 await poll()
}
async function useScript(i){
 const r=jobs[i].result
 if(await replaceShots(r.shots.map(shot))){p.script=r.script;p.people=r.people;p.places=r.places;mark();show()}
}
async function useClip(i){
 const j=jobs[i], n=p.shots.findIndex(x=>x.id===j.shot), s=p.shots[n]
 if(!s||s.locked||s.file!==j.args.file)return toast('请先解锁并选回该片段的原图')
 s.clip=j.result;pos=n;mark();await save();show(1);toast('已加入整集，可继续编辑或导出')
}
let filter='all',limit=12
const filters=[
 ['all','全部',()=>true],
 ['active','进行中',j=>['queued','running','paused'].includes(j.state)],
 ['failed','失败',j=>j.state==='failed'],
 ['script','剧本',j=>['script','comic'].includes(j.kind)],
 ['image','图片',j=>j.kind==='image'],
 ['wan','单镜视频',j=>j.kind==='wan'],
 ['video','整集',j=>j.kind==='video']
]
function filterJobs(key){
 filter=key;limit=12;show(3)
}
function history(){
 const test=filters.find(([key])=>key===filter)[2]
 const items=jobs.map((j,i)=>({j,i})).filter(({j})=>test(j))
 const buttons=filters.map(([key,name,predicate])=>
  '<button aria-pressed="'+(key===filter)+'" onclick="filterJobs(this.dataset.filter)" data-filter="'+key+'">'+name+'<small>'+jobs.filter(predicate).length+'</small></button>').join('')
 const more=items.length>limit?button('显示更多 · 还剩 '+(items.length-limit)+' 项','limit+=12;show(3)','more'):''
 return '<div class="row task-title"><h1>任务与成片</h1><small>竖屏 720 × 1280　·　24 fps　·　字幕 / 可选配音</small></div>'+
  comicProgress()+batchStatus()+'<div class="filters" aria-label="任务筛选">'+buttons+'</div>'+
  (items.slice(0,limit).map(({j,i})=>jobCard(j,i)).join('')||'<div class="panel blank">'+(jobs.length?'此分类暂无任务。':'暂无任务，可先在分镜工作台生成图片。')+'</div>')+more
}
function jobCard(j,i){
 const no=p.shots.findIndex(s=>s.id===j.shot),r=j.result
 const title={comic:'漫剧编排',script:'剧本与分镜',image:'关键帧',video:j.args?.batch?'自动合成整集':'整集样片',probe:'静帧自检',wan:'单镜视频 · 2.04 秒'}[j.kind]+(j.args?.voice?' · 中文配音':'')+(j.args?.music&&j.args.music!=='off'?' · 配乐':'')
 const state={done:'已完成',failed:'失败',queued:'等待中',paused:'已暂停',running:'运行中',cancelled:'已取消'}[j.state]
 const timing=j.started&&j.state==='running'?'<small data-started="'+j.started+'"></small>':
  j.started&&j.finished&&['done','failed'].includes(j.state)?'<small>耗时 '+clockText(j.finished-j.started)+'</small>':''
 const preview=r&&j.kind==='image'?'<a class="still" target="_blank" rel="noopener" href="/media/'+r+'"><img loading="lazy" alt="查看原图" src="/media/'+r+'"></a>':''
 const shotLink=no>=0?button('镜头 '+num(no),'selectShot('+no+')','mini link'):j.shot?'<small>历史镜头</small>':''
 let html='<section class="panel job" data-id="'+j.id+'"><div class="row">'+preview+'<h3>'+title+'</h3>'+shotLink+'<span class="badge '+j.state+'">'+state+'</span>'+timing+'<small class="job-id">'+j.id.slice(0,8)+'</small><span class="grow"></span>'
 if(['queued','paused'].includes(j.state))html+=button('取消',"change("+i+",'cancel')")
 if(['failed','cancelled'].includes(j.state))html+=button('重试原任务',"change("+i+",'retry')")
 if(r&&j.kind==='wan'&&no>=0&&j.args){
  const s=p.shots[no],used=s.clip===r
  html+=button(used?'已采用':s.locked?'请解锁镜头':s.file!==j.args.file?'请选回原图':'用于镜头 '+num(no),'useClip('+i+')','primary',used||s.locked||s.file!==j.args.file)
 }
 if(j.kind==='comic'&&r)html+=button(r.review?'审核分镜':'打开漫剧项目',"openProject('"+r.project+"',"+(r.review?1:3)+")",'primary')
 if(r&&j.kind==='script')html+=button('采用此稿与资产','useScript('+i+')')
 const movie=r&&['video','wan','probe'].includes(j.kind)
 if(j.report&&r){
  const q=j.report
  html+='<small>'+q.seconds+' 秒 · '+q.width+' × '+q.height+' · '+q.frames+' 帧 · '+(q.audio?'AAC':'无声')+' · '+q.cues+' 条字幕'+(q.burnCaptions===false?'（仅 SRT）':'')+' · '+(q.size/1048576).toFixed(1)+' MiB</small>'
 }
 if(r&&j.kind==='video')html+='<a href="/api/delivery/'+j.id+'" download title="包含成片、可用字幕与镜头时间表">下载交付包 ZIP</a>'
 if(j.subtitles)html+='<a download="DramaStudio-'+j.id.slice(0,8)+'.srt" href="/media/'+j.id+'.srt">字幕 SRT</a>'
 if(movie)html+='<a download="DramaStudio-'+j.kind+'-'+j.id.slice(0,8)+'.mp4" href="/media/'+r+'">下载 MP4</a>'
 html+='</div>'
 if(j.kind==='comic'&&j.state==='running')html+=j.args?.review?'<p>编写分镜草稿中，完成后可编辑并开始制作。</p>':'<p>本机模型正在编写分镜旁白，完成后将自动出图、配音和导出。</p>'
 if(j.error)html+='<p class="error">'+esc(j.error)+'</p>'
 if(j.args&&j.kind!=='video')html+='<details><summary>生成参数</summary><pre>'+esc(JSON.stringify(j.args,null,2))+'</pre></details>'
 if(r&&j.kind==='script'){
  const warnings=r.warnings||[]
  html+='<details><summary>查看剧本 · '+r.shots.length+' 镜'+(warnings.length?'　·　'+warnings.length+' 项待核对':'')+'</summary>'+
   (warnings.length?'<ul>'+warnings.map(w=>'<li>'+esc(w)+'</li>').join('')+'</ul>':'')+'<pre>'+esc(r.script)+'</pre></details>'
 }
 if(movie)html+='<details><summary>播放视频</summary>'+chapterMenu(j.report?.chapters)+'<video controls playsinline preload="none" src="/media/'+r+'"></video></details>'
 return html+'</section>'
}
function chapterMenu(chapters){
 if(!chapters?.length)return ''
 return '<label class="field">跳到镜头<select onchange="seekShot(this)"><option value="">选择镜头</option>'+
  chapters.map((ch,k)=>'<option value="'+ch.start+'">'+num(k)+'　'+Math.floor(ch.start/60)+':'+String(ch.start%60).padStart(2,'0')+'　'+esc(ch.label)+'</option>').join('')+'</select></label>'
}
function seekShot(control){
 if(control.value==='')return
 const t=Number(control.value),video=control.closest('details').querySelector('video')
 control.value=''
 const jump=()=>{video.currentTime=t;video.play().catch(()=>toast('已定位，请点击播放'))}
 video.onloadedmetadata=null
 if(video.readyState>=1)jump()
 else{
  video.onloadedmetadata=()=>{video.onloadedmetadata=null;jump()}
  video.load()
 }
}
async function change(i,action){await api('change/'+jobs[i].id,{action});await poll()}
// Persist reviewed job IDs so reverting to a still survives the next poll.
function adoptClip(s,j){
 if(!s||j.kind!=='wan'||!j.args?.batch||!j.result||j.state!=='done')return false
 s.reviewedClips??=[]
 if(s.reviewedClips.includes(j.id))return false
 s.reviewedClips.push(j.id)
 const prompt=s.motion?.trim()||s.prompt.trim()
 if(!s.locked&&!s.clip&&s.file===j.args.file&&prompt===j.args.prompt&&Number(s.seed)===j.args.seed){
  s.clip=j.result
  return 'used'
 }
 return 'candidate'
}
let polling=false
async function poll(){
 if(!p||polling||$('versionBox').open)return
 polling=true
 try{
 const key=p.id,list=await api('jobs/'+key)
 if(p.id!==key)return
 if(following===key){
  const task=list.find(j=>j.kind==='comic')
  if(task&&['done','failed','cancelled'].includes(task.state)){
   following=null
   if(task.result&&tab===3&&!dirty&&!saving){
    await openProject(task.result.project,task.result.review?1:3)
    if(task.result.review&&p.id===task.result.project&&tab===1)readBoard()
    setTimeout(poll,0)
    return
   }
  }
 }
 const changed=JSON.stringify(jobs)!==JSON.stringify(list);jobs=list
 let added=false
 for(const j of [...jobs].reverse()){
   if(j.kind!=='image'||!j.result)continue
   const s=p.shots.find(x=>x.id===j.shot)
   if(!s||s.files.includes(j.result))continue
   s.files.push(j.result);if(!s.file&&!s.locked)s.file=j.result;mark();added=true
 }
 let adopted=0
 for(const j of jobs){
   if(j.kind!=='wan')continue
   const action=adoptClip(p.shots.find(x=>x.id===j.shot),j)
   if(action)mark()
   if(action==='used')adopted++
 }
 if(adopted){added=true;toast('已自动采用 '+adopted+' 个动态片段')}
 else if(added)toast('新图片已加入镜头版本')
 if(((changed||added)&&tab===3)||(tab===1&&added&&!document.activeElement.dataset.path))show()
 $('queue').textContent='队列 '+jobs.filter(x=>['queued','running','paused'].includes(x.state)).length+'　失败 '+jobs.filter(x=>x.state==='failed').length
 }finally{polling=false}
}
async function detect(){
 health=await api('status')
 const status=(name,on)=>'<div class="service">'+name+'<span class="'+(on?'online':'offline')+'">'+(on?'在线':'离线')+'</span></div>'
 $('health').innerHTML=status('ComfyUI',health.comfy)+status('Ollama',health.models.length)+'<div>可用显存　'+(health.free?(health.free/1024).toFixed(1)+' GB':'未知')+'</div>'
 if(tab===0&&p&&!document.activeElement.dataset.path){const mode=$('comicMode').value,style=$('comicStyle').value,length=$('panelCount').value,music=$('scoreChoice').value;show();$('scoreChoice').value=music;$('panelCount').value=length;$('comicMode').value=mode;$('comicStyle').value=style;describeMode()}
}
async function listVersions(){
 if(!p)return
 await save()
 const id=p.id,rev=p.rev
 const rows=await api('versions/'+id)
 if(p.id!==id)return
 $('pinVersion').disabled=rows.some(r=>r.rev===rev&&r.label)
 $('versionList').innerHTML=rows.map(r=>'<article><div class="row"><strong>v'+r.rev+'　'+esc(r.label||'自动保存')+'</strong><small>'+new Date(r.saved*1000).toLocaleString('zh-CN')+'</small><span class="grow"></span>'+
  button(r.rev===rev?'当前版本':'恢复此版','restoreVersion('+r.rev+','+rev+')','mini',r.rev===rev)+'</div><p>'+esc(r.name)+'　·　'+r.shots+' 镜　·　'+r.images+' 张图　·　'+r.clips+' 段视频</p><small>'+esc(r.preview)+'</small></article>').join('')||'<p>第一次修改后会在这里留下版本。</p>'
 if(!$('versionBox').open)$('versionBox').showModal()
}
async function restoreVersion(rev,expected){
 const id=p.id
 if(!await ask('恢复到 v'+rev+'？','当前内容将保存为恢复前备份。已生成的媒体与任务记录会保留。','恢复此版'))return
 if(p.id!==id||p.rev!==expected||dirty||saving){await listVersions();return}
 try{
  await api('versions/'+id+'/'+rev+'/restore',{rev:expected})
  $('versionBox').close()
  await openProject(id,1)
  toast('已恢复到 v'+rev+' 的内容')
 }catch(e){$('versionBox').close();throw e}
}
$('backupLibrary').onclick=async()=>{
 if(!await ask('备份全部项目与媒体？','将全部项目、任务、图片、视频和字幕写入本机 backups 文件夹并校验。包含私人内容，请妥善保管。','开始备份'))return
 $('backupLibrary').disabled=true
 $('backupResult').textContent='正在创建数据库快照、复制媒体并校验文件…'
 try{
  const r=await api('library/backup',{})
  $('backupResult').textContent='备份已校验 · '+r.projects+' 个项目 · '+r.media+' 个媒体文件 · '+(r.size/1048576).toFixed(1)+' MiB　'+r.path
 }catch(e){$('backupResult').textContent=e.message}
 finally{$('backupLibrary').disabled=false}
}
$('versions').onclick=listVersions
$('dismissVersions').onclick=()=>$('versionBox').close()
$('pinVersion').onclick=async()=>{
 await save()
 await api('versions/'+p.id,{rev:p.rev})
 await listVersions()
}
$('queue').disabled=true
$('new').onclick=()=>create()
$('save').onclick=async()=>{await save();toast('已保存到本机')}
$('projects').onchange=e=>openProject(e.target.value)
$('refresh').onclick=detect
$('backup').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(p,null,2)],{type:'application/json'}));a.download=p.name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}
setInterval(()=>{if(tab===3)tickTasks()},1000)
;(async()=>{await detect();await openProject();setInterval(()=>poll().catch(()=>{$('queue').textContent='服务连接中断'}),2500);setTimeout(()=>{if(tab!==0)detect()},18000)})()

