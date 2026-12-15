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
    question='你是中文短剧编剧。改编以下故事为一集可拍摄的中文短剧。script 写分场剧本含动作对白，people 和 places 的 look 写可反复使用的外形和布景，shots 拆成 4 至 12 个镜头。cast 只写角色名称，scene 只写场景名，与资产名称完全一致。view 写景别运镜，prompt 写可直接绘制的单幅画面，line 只写台词或旁白，duration 按秒。画风为'+p['style']+'\n故事：\n'+p['text']
    payload={'model':p['model'],'messages':[{'role':'user','content':question}],'stream':False,
             'format':schema,'keep_alive':0,'options':{'num_ctx':6144,'temperature':0.45}}
    answer=call(OLLAMA+'/api/chat',payload,900)['message']['content']
    obj=Script.model_validate_json(answer)
    names={a.name for a in obj.people}
    places={a.name for a in obj.places}
    for s in obj.shots:
        if set(s.cast)-names or s.scene not in places: raise ValueError('分镜与角色或场景名称不一致，请重新生成')
    return obj.model_dump()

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
    for _ in range(900):
        h=call(COMFY+'/history/'+external).get(external)
        if h:
            if '10' not in h.get('outputs',{}):
                raise RuntimeError('出图失败 '+str(h.get('status',''))[-500:])
            im=h['outputs']['10']['images'][0]
            r=client.get(COMFY+'/view',params=im,timeout=60)
            r.raise_for_status()
            return r.content
        time.sleep(2)
    raise RuntimeError('等待超时，重试将按原任务编号查询')

