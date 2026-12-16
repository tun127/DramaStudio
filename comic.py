"""Generate a bounded comic storyboard using a local Ollama model."""
import json, math, re, unicodedata
from uuid import uuid4
import engines as ai
from pydantic import BaseModel, Field

class Panel(BaseModel):
    scene:str=Field(min_length=1,max_length=60)
    picture:str=Field(min_length=3,max_length=240)
    narration:str=Field(min_length=2,max_length=48)
    motion:str=Field(min_length=1,max_length=90)

BEATS=['开场','发现','转折','结局']
VIEWS=['远景，环境交代','中景，主体清晰','特写，聚焦细节','全景，余韵']
STYLES={'ink':'国风水墨，宣纸肌理，手绘漫画','anime':'日系动画电影，赛璐璐上色，精细背景','color':'彩色条漫，清晰线稿，层次分明，电影光影'}

def storyboard(p):
    try:
        queue=ai.call(ai.COMFY+'/queue')
    except ai.httpx.ConnectError:
        if not p.get('review'): raise
        queue=None
    if queue and (queue['queue_running'] or queue['queue_pending']):
        raise RuntimeError('ComfyUI 忙，请稍后重试')
    if not p.get('review') and p['mode'] in ('full','highlight'):
        import wan
        if wan.missing(): raise RuntimeError('缺少 Wan 权重，可选择快速运镜版')
    import os
    if queue and os.getenv('DRAMA_OWN_COMFY')=='1':
        ai.call(ai.COMFY+'/free',{'unload_models':True,'free_memory':True})
    count=p.get('count',4)
    sections=split_story(p['text'], count//4)
    panels=[]
    anchor=''
    for i,excerpt in enumerate(sections):
        segment,anchor=write_part(p,excerpt,panels,anchor,i,len(sections))
        panels.extend(segment)
    return assemble(p,panels,anchor)

def split_story(text,n):
    """Balance contiguous excerpts while preferring sentence boundaries."""
    if n==1: return [text]
    boundaries=[m.end() for m in re.finditer(r'[。！？!?；;\n]+',text)]
    cuts=[0]
    for i in range(1,n):
        target=round(i*len(text)/n)
        radius=len(text)/(3*n)
        options=[b for b in boundaries if abs(b-target)<=radius]
        cuts.append(min(options,key=lambda b:abs(b-target),default=target))
    cuts.append(len(text))
    return [text[a:b] for a,b in zip(cuts,cuts[1:])]

def signature(text):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',text).casefold())

def write_part(p,excerpt,prior,anchor,index,total):
    last=index+1==total
    beats=BEATS if total==1 else (['承接','行动','转折','结局'] if last else
             ['开场' if not index else '承接','发现','行动','悬念'])
    props={b:Panel.model_json_schema() for b in beats}
    if not anchor:
        props={'anchor':dict(type='string',minLength=2,maxLength=90),**props}
    schema=dict(type='object',additionalProperties=False,required=list(props),properties=props)
    prompt=(f'用简体中文将故事改编为{total*4}镜连续漫画短剧，当前只写第{index+1}/{total}段四镜。'
        '每一镜推进剧情。scene 写具体地点，picture 写独立可画的动作、光线和构图。'
        'narration 是可直接朗读的中文旁白，约十二个字，不加标签。motion 描述微小动作。'
        '四幅画面及四句旁白都必须不同，不得重复前文。'
        +('完成故事的结局。' if last else '末镜留下悬念，不要提前结束故事。')
        +('保持核心主体外观：'+anchor if anchor else 'anchor 用简短词组写主角或核心物件不变的外观、配色和服饰。'))
    if p.get('visualGuide'):
        prompt+='全片画面设定：'+p['visualGuide']+'。每镜都要符合此设定，不得随意改变人物、服饰、天气和光线。'
    if prior:
        prompt+='前文旁白：'+' / '.join(x.narration for x in prior)
    if len(p['text'])<=1500 and total>1:
        prompt+='全篇仅供识别角色和地点，不得提前使用后文事件：'+p['text']
    prompt+='仅按以下当前段落的时间顺序推进，第四镜不得重复开场。段落较短可细分动作，禁止倒叙或添加后文情节。当前段落：'+excerpt
    for attempt in range(2):
        payload=dict(model=p['model'],messages=[dict(role='user',content=prompt)],format=schema,
                     options=dict(num_ctx=6144,num_predict=1800,temperature=.45+attempt*.2),stream=False,keep_alive=0)
        answer=ai.call(ai.OLLAMA+'/api/chat',payload,600)['message']['content']
        try:
            data=json.loads(answer)
            panels=[Panel.model_validate(data[b]) for b in beats]
            candidate=anchor or data['anchor'].strip()
            if not signature(candidate) or len(candidate)>90: raise ValueError()
            for panel in panels:
                if not all(signature(v) for v in panel.model_dump().values()): raise ValueError()
            combined=prior+panels
            if all(len({signature(getattr(x,k)) for x in combined})==len(combined)
                   for k in ('picture','narration')):
                return panels,candidate
        except (ValueError,KeyError,TypeError,AttributeError):
            pass
        prompt+=' 上次返回有空白或重复。请重写本段，严格使用四句不同的旁白和四个不同画面。'
    raise RuntimeError(f'第 {index+1} 段分镜不完整或重复，请调整该段故事或更换模型。')

def assemble(p,panels,anchor):
    shots=[]
    seed=uuid4().int%2000000000
    for i,x in enumerate(panels):
        shots.append(dict(id=uuid4().hex,view=VIEWS[i%4],scene=x.scene.strip(),cast=[],
            prompt=anchor+'，'+x.picture.strip()+'，竖幅单幅画面，无文字，无水印',
            motion=x.motion.strip(),line=x.narration.strip(),duration=min(15,max(3,math.ceil(len(x.narration)/5))),
            seed=seed,file='',files=[],locked=False))
    return dict(shots=shots,places=[dict(name=n,look='') for n in dict.fromkeys(s['scene'] for s in shots)],
        anchor=anchor,visualGuide=p.get('visualGuide',''),people=[],script='\n'.join(s['line'] for s in shots),style=STYLES[p['style']])
