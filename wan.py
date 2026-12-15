"""Wan 2.2 5B local ComfyUI adapter. The probe only repeats frames."""
import engines as ai
import time,hashlib
from pathlib import Path

WEIGHTS=[
 ('vae','wan2.2_vae.safetensors','e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156'),
 ('text_encoders','umt5_xxl_fp8_e4m3fn_scaled.safetensors','c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68'),
 ('diffusion_models','wan2.2_ti2v_5B_fp16.safetensors','456f901338bd9eadbded3828b819109a9b68e8a525ca5cf8d0049a69fcfeca1e')]
def upload(path):
    data=Path(path).read_bytes()
    name='drama_'+hashlib.sha256(data).hexdigest()[:24]+'.png'
    r=ai.client.post(ai.COMFY+'/upload/image',files={'image':(name,data,'image/png')},timeout=30)
    r.raise_for_status()
    return r.json()['name']

def workflow(image,prompt,seed,prefix,probe=False):
    def node(t,**kw): return {'class_type':t,'inputs':kw}
    w={'56':node('LoadImage',image=image),
       '57':node('CreateVideo',images=['8',0],fps=24.0),
       '58':node('SaveVideo',video=['57',0],filename_prefix=prefix,format='auto',**{'format.codec':'auto'})}
    if probe:
        w['8']=node('RepeatImageBatch',image=['56',0],amount=49)
        return w
    w.update({
        '37':node('UNETLoader',unet_name=WEIGHTS[2][1],weight_dtype='default'),
        '38':node('CLIPLoader',clip_name=WEIGHTS[1][1],type='wan',device='default'),
        '39':node('VAELoader',vae_name=WEIGHTS[0][1]),
        '48':node('ModelSamplingSD3',model=['37',0],shift=5.0),
        '6':node('CLIPTextEncode',clip=['38',0],text=prompt),
        '7':node('CLIPTextEncode',clip=['38',0],text='闪烁，形变，模糊，字幕，低质量，重复画面'),
        '55':node('Wan22ImageToVideoLatent',vae=['39',0],start_image=['56',0],width=480,height=832,length=49,batch_size=1),
        '3':node('KSampler',model=['48',0],positive=['6',0],negative=['7',0],latent_image=['55',0],
                 seed=seed,steps=30,cfg=5.0,sampler_name='uni_pc',scheduler='simple',denoise=1.0),
        '8':node('VAEDecode',samples=['3',0],vae=['39',0])})
    return w

def missing():
    out=[]
    for (folder,name,_),kind,field in zip(WEIGHTS,['VAELoader','CLIPLoader','UNETLoader'],['vae_name','clip_name','unet_name']):
        choices=ai.call(ai.COMFY+'/object_info/'+kind)[kind]['input']['required'][field][0]
        if name not in choices: out.append(name)
    return out

def execute(args,key,external,record,folder,probe=False):
    if not external:
        q=ai.call(ai.COMFY+'/queue')
        if q['queue_running'] or q['queue_pending']: raise RuntimeError('ComfyUI 正忙，请稍后重试')
        if not probe:
            absent=missing()
            if absent: raise RuntimeError('缺少权重，请运行 download_wan.bat 并重启 ComfyUI：'+'，'.join(absent))
        image=upload(folder/args['file'])
        graph=workflow(image,args['prompt'],args['seed'],'DramaStudio/'+key,probe)
        external=ai.call(ai.COMFY+'/prompt',{'prompt':graph},60)['prompt_id']
        record(external)
    for _ in range(1800):
        h=ai.call(ai.COMFY+'/history/'+external).get(external)
        if h:
            outputs=h.get('outputs',{}).get('58',{})
            for files in outputs.values():
                if not isinstance(files,list): continue
                for f in files:
                    if isinstance(f,dict) and f.get('filename','').lower().endswith('.mp4'):
                        r=ai.client.get(ai.COMFY+'/view',params={k:f[k] for k in ('filename','type','subfolder') if k in f},timeout=90)
                        r.raise_for_status()
                        if r.content[4:8]!=b'ftyp': raise RuntimeError('无效的 MP4')
                        dst=folder/(key+'.mp4')
                        tmp=dst.with_suffix('.part')
                        tmp.write_bytes(r.content)
                        tmp.replace(dst)
                        return dst.name
            raise RuntimeError('视频执行失败 '+str(outputs)[:150]+str(h.get('status'))[-300:])
        time.sleep(2)
    raise RuntimeError('等待视频超时，重试将按原编号查询')


