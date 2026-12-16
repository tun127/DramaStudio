"""Local engines only. No API keys or remote fallback."""
import json, os, time, subprocess, shutil
import httpx
from pydantic import BaseModel, Field

OLLAMA = 'http://127.0.0.1:11434'
COMFY = 'http://127.0.0.1:' + str(int(os.getenv('COMFY_PORT','8188')))
client = httpx.Client(trust_env=False,timeout=5)

def call(url,data=None,timeout=5):
    r=client.request('GET' if data is None else 'POST',url,json=data,timeout=timeout)
    if r.is_error:
        raise RuntimeError(f'{r.status_code} {r.text[:450]}')
    return r.json() if r.content else {}

def status():
    result={'models':[],'comfy':False,'port':COMFY.split(':')[-1]}
    try:
        result['models']=[m['name'] for m in call(OLLAMA+'/api/tags',timeout=1)['models']
                          if not any(k in m['name'].lower() for k in ['embed','bge'])]
    except Exception: pass
    try:
        call(COMFY+'/system_stats',timeout=1)
        result['comfy']=True
    except Exception: pass
    if shutil.which('nvidia-smi'):
        try:
            result['free']=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],timeout=3,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).splitlines()[0])
        except Exception: pass
    return result

class Asset(BaseModel):
    name:str=Field(min_length=1)
    look:str
class Shot(BaseModel):
    scene:str
    cast:list[str]
    view:str
    prompt:str=Field(min_length=1)
    line:str
    duration:int=Field(ge=1,le=15)
class Script(BaseModel):
    script:str=Field(min_length=1)
    people:list[Asset]
    places:list[Asset]
    shots:list[Shot]=Field(min_length=1,max_length=60)

def write_script(p):
    if os.getenv('DRAMA_OWN_COMFY')=='1':
        try:
            q=call(COMFY+'/queue')
            if q.get('queue_running') or q.get('queue_pending'):
                raise RuntimeError('ComfyUI 仍有任务，请稍后重试')
            call(COMFY+'/free',{'unload_models':True,'free_memory':True})
            time.sleep(2)
        except httpx.ConnectError:
            pass
    if not p['text'].strip(): raise ValueError('请填写故事')
    if not p['model']: raise ValueError('请选择 Ollama 模型')
    schema=Script.model_json_schema()
    schema['properties']['shots'].update(minItems=4,maxItems=12)
    question='你是中文短剧编剧。改编以下故事为一集可拍摄的中文短剧。script 写分场剧本含动作对白，people 和 places 的 look 写可反复使用的外形和布景，shots 拆成 4 至 12 个不同的镜头，每镜推进剧情，不要重复输出已有镜头。cast 只写角色名称，scene 只写场景名，与资产名称完全一致。view 写景别运镜，prompt 写可直接绘制的单幅画面，line 只写台词或旁白，duration 按秒。画风为'+p['style']+'\n故事：\n'+p['text']
    payload={'model':p['model'],'messages':[{'role':'user','content':question}],'stream':False,
             'format':schema,'keep_alive':0,'options':{'num_ctx':6144,'temperature':0.45}}
    answer=call(OLLAMA+'/api/chat',payload,900)['message']['content']
    obj=Script.model_validate_json(answer)
    draft=prepare_draft(obj)
    if 4<=len(draft['shots'])<=12:
        return draft
    return rewrite_draft(payload,obj)

def rewrite_draft(payload,obj):
    # Give a looping model explicit beats instead of another open-ended list.
    beats=['开场','发展','转折','收尾']
    fields=Shot.model_json_schema()
    fields['properties']['cast']['maxItems']=6
    schema={'type':'object','required':beats,'additionalProperties':False,
            'properties':{k:fields for k in beats}}
    instruction=('只重写四个分镜，按开场、发展、转折、收尾依次推进剧情。每镜的 prompt 用一句中文描述不同的画面与动作，'
                 'view 写景别，line 写简短台词，duration 为秒数，cast 和 scene 分别使用给定的角色和场景名。')
    context={'剧本':obj.script[:1400],'角色':[a.name for a in obj.people][:20],
             '场景':[a.name for a in obj.places][:20]}
    retry={**payload,'format':schema,'options':{**payload['options'],'temperature':0.7,'num_predict':1600},
           'messages':[{'role':'user','content':instruction+json.dumps(context,ensure_ascii=False)}]}
    try:
        data=json.loads(call(OLLAMA+'/api/chat',retry,900)['message']['content'])
        obj.shots=[Shot.model_validate(data[k]) for k in beats]
    except (ValueError,KeyError,TypeError) as exc:
        raise ValueError('模型未返回完整四镜，请切换编剧模型或使用按行拆镜。') from exc
    draft=prepare_draft(obj)
    if len(draft['shots'])!=4:
        raise ValueError('模型重写后仍不足 4 个不同镜头。请切换编剧模型或使用按行拆镜。')
    draft.setdefault('warnings',[]).append('首次分镜数量异常，已用同一模型重写为四镜。')
    return draft

def prepare_draft(obj):
    # Compare all shot fields so a new line or a different duration survives.
    unique={}
    for shot in obj.shots:
        unique.setdefault(shot.model_dump_json(),shot)
    removed=len(obj.shots)-len(unique)
    obj.shots=list(unique.values())
    result=reconcile_assets(obj)
    if removed:
        result.setdefault('warnings',[]).append(f'已合并 {removed} 个完全重复的镜头，保留 {len(obj.shots)} 镜，请核对节奏。')
    return result

def reconcile_assets(obj):
    """Keep unmatched references visible without guessing who or where they mean."""
    warnings=[]
    def resolver(assets,label):
        names={}
        for asset in assets:
            asset.name=asset.name.strip()
            if asset.name:
                names.setdefault(asset.name.casefold(),set()).add(asset.name)
        def resolve(raw):
            name=raw.strip()
            if not name: return ''
            matches=names.get(name.casefold(),set())
            if name in matches: return name
            if len(matches)==1: return next(iter(matches))
            assets.append(Asset(name=name,look=''))
            names.setdefault(name.casefold(),set()).add(name)
            warnings.append(f'已补建{label}「{name}」，请在角色与场景页核对并填写描述。')
            return name
        return resolve
    person=resolver(obj.people,'角色')
    place=resolver(obj.places,'场景')
    for i,shot in enumerate(obj.shots,1):
        shot.cast=list(dict.fromkeys(person(n) for n in shot.cast if n.strip()))
        shot.scene=place(shot.scene)
        if not shot.scene:
            warnings.append(f'镜头 {i} 未指定场景，请在分镜工作台补充。')
    result=obj.model_dump()
    if warnings: result['warnings']=warnings
    return result

def workflow(prompt,seed,width,height,prefix):
    def node(t,**inputs): return dict(class_type=t,inputs=inputs)
    return {
      '1':node('CLIPLoader',clip_name='qwen_3_4b_fp8_mixed.safetensors',type='lumina2',device='default'),
      '2':node('UNETLoader',unet_name='z_image_turbo_int8_convrot.safetensors',weight_dtype='default'),
      '3':node('VAELoader',vae_name='ae.safetensors'),
      '4':node('CLIPTextEncode',clip=['1',0],text=prompt),
      '5':node('ConditioningZeroOut',conditioning=['4',0]),
      '6':node('EmptySD3LatentImage',width=width,height=height,batch_size=1),
      '7':node('ModelSamplingAuraFlow',model=['2',0],shift=3.0),
      '8':node('KSampler',model=['7',0],positive=['4',0],negative=['5',0],latent_image=['6',0],
               seed=seed,steps=8,cfg=1.0,sampler_name='res_multistep',scheduler='simple',denoise=1.0),
      '9':node('VAEDecode',samples=['8',0],vae=['3',0]),
      '10':node('SaveImage',images=['9',0],filename_prefix=prefix)}

def draw(args,jid,external,record):
    if not external:
        q=call(COMFY+'/queue')
        if q.get('queue_running') or q.get('queue_pending'): raise RuntimeError('ComfyUI 忙，请稍后重试')
        wf=workflow(args['prompt'],args['seed'],*args['size'],'DramaStudio/'+jid)
        external=call(COMFY+'/prompt',{'prompt':wf},60)['prompt_id']
        record(external)
    h=wait_history(external,1800)
    if '10' not in h.get('outputs',{}):
        raise RuntimeError('出图失败 '+str(h.get('status',''))[-500:])
    im=h['outputs']['10']['images'][0]
    r=client.get(COMFY+'/view',params=im,timeout=60)
    r.raise_for_status()
    return r.content


class LostPrompt(RuntimeError):
    """ComfyUI no longer has this ID. Never re-submit automatically."""

def wait_history(external,timeout):
    deadline=time.monotonic()+timeout
    absent=0
    retry_after=0
    while time.monotonic()<deadline:
        try:
            record=call(COMFY+'/history/'+external).get(external)
            if record: return record
            if time.monotonic()>=retry_after:
                q=call(COMFY+'/queue')
                active=q['queue_pending']+q['queue_running']
                found=any(len(item)>1 and item[1]==external for item in active)
                absent=0 if found else absent+1
                retry_after=time.monotonic()+(15 if found else 4)
                if absent>=3:
                    # A task can finish between reading history and the queue.
                    record=call(COMFY+'/history/'+external).get(external)
                    if record: return record
                    raise LostPrompt('ComfyUI 已无此编号，核对已有结果后重试将重新生成')
        except httpx.TransportError as exc:
            # A disconnected service is not evidence of a missing prompt.
            absent=0
            if not wait_for_service(deadline):
                raise RuntimeError('ComfyUI 暂时无法连接，重试将查询原编号') from exc
        time.sleep(2)
    raise RuntimeError('等待超时，重试将按原任务编号查询')

def wait_for_service(deadline):
    stop=min(deadline,time.monotonic()+30)
    while time.monotonic()<stop:
        time.sleep(2)
        try:
            call(COMFY+'/queue')
            return True
        except httpx.TransportError:
            pass
    return False
