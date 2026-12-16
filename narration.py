"""Offline Windows SAPI narration. Input is plain text, never SSML."""
import json, subprocess, tempfile, wave
from pathlib import Path
import numpy as np

RATE=24000
SPEAK=r"""
$ErrorActionPreference='Stop'
$voice=New-Object -ComObject SAPI.SpVoice
$tokens=$voice.GetVoices('Language=804')
if(!$tokens.Count){throw 'No local Simplified Chinese SAPI voice'}
$voice.Voice=$tokens.Item(0)
$voice.Rate=1
$lines=Get-Content -Raw -Encoding UTF8 'lines.json' | ConvertFrom-Json
for($i=0;$i -lt $lines.Count;$i++){
    if(!$lines[$i].text){continue}
    $out=New-Object -ComObject SAPI.SpFileStream
    $out.Format.Type=22
    $out.Open((Join-Path $PWD ($i.ToString()+'.wav')),3,$false)
    try {
        $voice.AudioOutputStream=$out
        [void]$voice.Speak($lines[$i].text,16)
    } finally {$out.Close()}
}
"""

def narrate(shots):
    lines=[{'text':s.get('line','').strip()} for s in shots]
    if not any(x['text'] for x in lines):
        raise ValueError('请先填写台词或旁白，再启用中文配音')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'lines.json').write_text(json.dumps(lines,ensure_ascii=False),encoding='utf8')
        r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',SPEAK],
            cwd=tmp,capture_output=True,timeout=300,creationflags=subprocess.CREATE_NO_WINDOW)
        if r.returncode:
            raise RuntimeError('中文配音失败，请检查 Windows 简体中文桌面语音。'+r.stderr.decode(errors='replace')[:160])
        for i,line in enumerate(lines):
            samples=np.empty(0,dtype=np.float32)
            if line['text']:
                with wave.open(str(root/f'{i}.wav')) as wav:
                    if wav.getsampwidth()!=2 or wav.getnchannels()!=1:
                        raise ValueError('Expected mono PCM16 speech')
                    src=np.frombuffer(wav.readframes(wav.getnframes()),dtype='<i2')
                    if not src.size or not np.any(src): raise ValueError('Empty narration')
                    n=round(src.size*RATE/wav.getframerate())
                    samples=np.interp(np.arange(n)*wav.getframerate()/RATE,np.arange(src.size),src).astype('float32')/32768
            yield samples
