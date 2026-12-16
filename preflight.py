"""Read the installed model list and smoke-test export without using the GPU."""
import subprocess,sys
from pathlib import Path


def required(graph):
    loaders={'CLIPLoader':'clip_name','VAELoader':'vae_name','UNETLoader':'unet_name'}
    for node in graph.values():
        kind=node['class_type']
        if kind in loaders:
            field=loaders[kind]
            yield kind,field,node['inputs'][field]


def missing(images,motion):
    import engines as ai
    import wan
    graphs=[]
    if images: graphs.append(ai.workflow('',1,432,768,'test'))
    if motion: graphs.append(wan.workflow('test.png','',1,'test'))
    choices={}
    absent=[]
    for graph in graphs:
        for kind,field,name in required(graph):
            if kind not in choices:
                meta=ai.call(ai.COMFY+'/object_info/'+kind)
                choices[kind]=meta[kind]['input']['required'][field][0]
            if name not in choices[kind]: absent.append(name)
    return absent


def check(video,images,motion,export,voice):
    errors=[]
    try:
        absent=missing(images,motion)
        if absent: errors.append('ComfyUI 未识别模型文件，安装并重启后重试。'+'、'.join(absent))
    except Exception:
        errors.append('无法获取 ComfyUI 模型清单，请检查服务和模型加载节点')
    if export:
        try:
            r=subprocess.run([str(video),str(Path(__file__).resolve()),'voice' if voice else 'silent'],
                             capture_output=True,timeout=40,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if r.returncode:
                errors.append('请安装 Windows 简体中文桌面语音，或先看分镜再关闭配音' if b'SAPI' in r.stderr
                              else '视频编码自检失败，请检查 VIDEO_PY 环境中的 PyAV、Pillow、NumPy 及微软雅黑字体')
        except (OSError,subprocess.TimeoutExpired):
            errors.append('视频环境无法启动或检测超时，请检查 VIDEO_PY 路径和本机负载')
    return errors


if __name__=='__main__':
    import av
    import numpy
    from PIL import ImageFont
    ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',36)
    av.Codec('libx264','w')
    av.Codec('aac','w')
    if sys.argv[1]=='voice':
        from narration import narrate
        try:
            samples=next(narrate([dict(line='好')]))
            if not numpy.any(samples): raise ValueError()
        except Exception:
            sys.exit('SAPI')
