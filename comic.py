"""Generate a bounded comic storyboard using a local Ollama model."""
import json, math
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
    queue=ai.call(ai.COMFY+'/queue')
    if queue['queue_running'] or queue['queue_pending']:
        raise RuntimeError('ComfyUI 忙，请稍后重试')
    if p['mode'] in ('full','highlight'):
        import wan
        if wan.missing(): raise RuntimeError('缺少 Wan 权重，可选择快速运镜版')
    import os
    if os.getenv('DRAMA_OWN_COMFY')=='1':
        ai.call(ai.COMFY+'/free',{'unload_models':True,'free_memory':True})
    schema=dict(type='object',additionalProperties=False,required=['anchor',*BEATS],
        properties={'anchor':dict(type='string',minLength=2,maxLength=90),**{b:Panel.model_json_schema() for b in BEATS}})
    prompt=('用简体中文将故事改为四格连续短剧。anchor 写主角或核心物件不变的颜色、外观和服饰。'
        '依次填写开场、发现、转折、结局四镜，每镜推进剧情。scene 为具体地点。picture 写本镜独有的动作与构图，'
        '不要重复。narration 是可直接朗读的中文旁白，每句约十二个字，不加人物标签。motion 描述画面微小动作。'
        '结局必须完整。故事如下：'+p['text'])
    for attempt in range(2):
        payload=dict(model=p['model'],messages=[dict(role='user',content=prompt)],format=schema,
                     options=dict(num_ctx=6144,num_predict=1800,temperature=.45+attempt*.2),stream=False,keep_alive=0)
        answer=ai.call(ai.OLLAMA+'/api/chat',payload,600)['message']['content']
        try:
            data=json.loads(answer)
            panels=[Panel.model_validate(data[b]) for b in BEATS]
            anchor=data['anchor'].strip()
            if not anchor or any(not x.narration.strip() or not x.picture.strip() for x in panels):
                raise ValueError()
            if len({x.picture.strip() for x in panels})==4 and len({x.narration.strip() for x in panels})==4:
                return assemble(p,panels,anchor)
        except (ValueError,KeyError,TypeError,AttributeError):
            pass
        prompt+=' 请重写四个不同的画面和四句不同的中文旁白。'
    raise RuntimeError('编剧模型未给出四组不同画面与旁白，请简化故事或更换模型。')

def assemble(p,panels,anchor):
    shots=[]
    seed=uuid4().int%2000000000
    for i,x in enumerate(panels):
        shots.append(dict(id=uuid4().hex,view=VIEWS[i],scene=x.scene.strip(),cast=[],
            prompt=anchor+'，'+x.picture.strip()+'，竖幅单幅画面，无文字，无水印',
            motion=x.motion.strip(),line=x.narration.strip(),duration=min(15,max(3,math.ceil(len(x.narration)/5))),
            seed=seed,file='',files=[],locked=False))
    return dict(shots=shots,places=[dict(name=n,look='') for n in dict.fromkeys(s['scene'] for s in shots)],
        people=[],script='\n'.join(s['line'] for s in shots),style=STYLES[p['style']])
