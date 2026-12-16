"""Small offline score generator. Mix in sample time so cuts do not restart the melody."""
import numpy as np

RATE=24000
# MIDI pitches per bar, seconds per beat, and rhythmic patterns in half beats.
SCORES={
    'tide':(.76,[(41,48,57,60,67),(45,52,60,64,67),(43,50,59,62,69),(40,47,55,59,64)],
            [(2,None,3,4,1,None,3,None),(1,2,None,4,3,None,2,1)]),
    'dusk':(1.04,[(38,45,53,57,64),(34,41,53,57,62),(41,48,57,60,65),(36,43,52,55,62)],
            [(1,None,None,3,None,2,None,None),(2,None,4,None,None,3,None,None)]),
    'drift':(.56,[(33,40,48,52,59),(29,36,45,48,55),(38,45,53,57,60),(40,47,55,59,62)],
             [(1,None,2,None,1,3,2,None),(1,2,None,3,1,None,4,2)])
}

def score(mood,start,size):
    beat,chords,patterns=SCORES[mood]
    half=round(beat*RATE/2)
    samples=np.zeros(size,dtype=np.float32)
    def tone(pos,duration,pitch,volume,pad=False):
        left=max(0,pos-start)
        right=min(size,pos+duration-start)
        if left>=right:return
        t=(np.arange(left,right)+start-pos)/RATE
        hz=440*2**((pitch-69)/12)
        angle=2*np.pi*hz*t
        release=np.minimum(1,(duration/RATE-t)/(.55 if pad else .24))
        if pad:
            envelope=np.minimum(1,t/.5)*release
            signal=.65*np.sin(angle)+.35*np.sin(angle*1.002)
        else:
            envelope=np.minimum(1,t/.012)*release*np.exp(-2*t)
            signal=np.sin(angle)+.21*np.sin(2.002*angle)+.08*np.sin(3*angle)
        samples[left:right]+=volume*signal*envelope
    for bar in range(max(0,start//(half*8)-1),(start+size-1)//(half*8)+1):
        chord=chords[bar%len(chords)]
        offset=bar*8*half
        for pitch,gain in zip(chord,[.049,.026,.018]):
            tone(offset,10*half,pitch,gain,True)
        pattern=patterns[(bar+bar//4)%len(patterns)]
        for k,index in enumerate(pattern):
            if index is not None:
                tone(offset+k*half,5*half,chord[index]+12,.065 if k%2==0 else .044)
    return samples

def mix(voice,bed,start,last):
    n=len(bed)
    t=(np.arange(n)+start)/RATE
    gain=np.minimum(1,t/.55)
    if last: gain*=np.minimum(1,np.arange(n-1,-1,-1)/RATE/1.15)
    if voice is not None:
        # Look ahead briefly and release gradually after speech.
        step=RATE//50
        loud=np.max(np.abs(voice.reshape(-1,step)),axis=1)>.014
        envelope=np.zeros(len(loud))
        for i in np.flatnonzero(loud):
            left=max(0,i-6)
            right=min(len(loud),i+26)
            weights=1-np.abs(np.arange(left,right)-i)/np.where(np.arange(left,right)<i,6,26)
            envelope[left:right]=np.maximum(envelope[left:right],weights)
        gain*=1-.75*np.interp(np.arange(n),np.arange(len(loud))*step,envelope)
    result=bed*gain
    if voice is not None: result+=voice
    return np.clip(result,-.98,.98).astype('float32')
