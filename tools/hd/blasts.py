"""Fire, smoke, earth and burning oil of the battles, computed as small fluid simulations and kept as pictures in art/hd/fx.

    python tools/hd/blasts.py KIND SEED OUT CELLS      runs one simulation (needs SciPy, minutes): OUT_00.png ...
    python tools/hd/blasts.py --sheets DIR             makes the sheets of art/hd/fx from such frames (SOURCES)

`pictures` reads the sheets and gives fx_<kind><variant>_<frame>; ad_fx.c plays them. A simulation holds speed, heat, fuel, soot and
dust in a box of cells: burning fuel expands and heats, heat rises, eddies are kept alive; the light is that of a glowing black body in
smoke that is lit from the upper left. All of it is computed here, no footage or pictures of others are used.
"""
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2] / "art" / "hd" / "fx"
COLUMNS = 6
# sheet: (frames made by this module, width of the whole picture in the game, where the anchor lies across: its place becomes `ax`)
SOURCES = {"tank0": ("ctank1", 250, .5, .5), "tank1": ("ctank2", 250, .5, .5), "air0": ("cair5", 250, .5, .5), "air1": ("dair9", 250, .5, .5),
           "earth0": ("che3", 240, .5, .5), "earth1": ("dhe8", 240, .5, .5), "bomb0": ("cbomb4", 330, .5, .5), "muzzle0": ("cmuzzle6", 336, .86, .9),
           "flame": ("eflame1", 426, .955, 1)}


def sheet(folder, name):
    """All frames cut to what is ever seen, the anchor at `ax` of the width; standing ones end at the ground, flying ones keep their middle."""
    source, wide, at, ax = SOURCES[name]
    ims = [Image.open(f) for f in sorted(Path(folder).glob(source + "_??.png"))]
    k = wide / ims[0].width
    ims = [i.resize((wide, round(i.height * k)), Image.Resampling.LANCZOS) for i in ims]
    seen = np.max([np.asarray(i)[..., 3] for i in ims], 0) > 5
    h, w = seen.shape
    cols, rows, x = np.nonzero(seen.any(0))[0], np.nonzero(seen.any(1))[0], w * at
    if ax == 1:
        left, right = int(cols[0]), round(x)
    else:                                                          # both sides so wide that the anchor falls on ax
        unit = max((x - cols[0]) / ax, (cols[-1] + 1 - x) / (1 - ax))
        left, right = round(x - unit * ax), round(x + unit * (1 - ax))
    if name.startswith(("tank", "earth", "bomb")):
        top, bottom = int(rows[0]), h
    else:
        mid = h * (.5 if name == "flame" else .55)
        half = max(mid - rows[0], rows[-1] + 1 - mid)
        top, bottom = round(mid - half), round(mid + half)
    cw, ch = right - left, bottom - top
    out = Image.new("RGBA", (cw * COLUMNS, ch * -(-len(ims) // COLUMNS)))
    for n, i in enumerate(ims):
        a = np.asarray(i.crop((left, top, right, bottom))).copy()
        if bottom == h and name.startswith(("tank", "earth", "bomb")):
            e = max(3, ch // 24)
            a[-e:, :, 3] = a[-e:, :, 3] * np.linspace(1, .1, e)[:, None]        # no hard edge on the ground
        if name.startswith("muzzle"):                                          # powder smoke is grey, not lit red by its own flame
            g = a[..., :3] @ np.array((.34, .5, .16))
            warm = max(0, 1 - n / 5)
            a[..., :3] = np.minimum(g[..., None] * (1 + .1 * warm) * np.array((1 + .16 * warm, 1 - .02 * warm, .94 - .4 * warm)), 255)
        if name == "flame":                                                   # oil burns nearly white
            c = a[..., :3].astype(float)
            hot = ((c[..., 0] - c[..., 2] * 1.5 - 40) / 90).clip(0, 1)[..., None]
            c = c + hot * (np.array((255, 214, 120.)) * (.35 + .65 * (c[..., :1] / 255)) - c) * .72
            a[..., :3] = c.clip(0, 255)
            a[..., 3] = np.minimum(a[..., 3] * (1 + .5 * hot[..., 0]), 255)
        a[a[..., 3] < 3] = 0
        out.paste(Image.fromarray(a), (n % COLUMNS * cw, n // COLUMNS * ch))
    return out, len(ims)


def pictures():
    out = {}
    for name in SOURCES:
        im, n = Image.open(ROOT / f"{name}.png").convert("RGBA"), 12 if name == "flame" else 22
        w, h = im.width // COLUMNS, im.height // -(-n // COLUMNS)
        for i in range(n):
            out[f"fx_{name}_{i:02}"] = im.crop((i % COLUMNS * w, i // COLUMNS * h, (i % COLUMNS + 1) * w, (i // COLUMNS + 1) * h))
    return out


# ---- the simulation ----

F = np.float32


def fbm(shape,cell,rng,octaves=4):
    out=np.zeros(shape,F); k=1; tot=0
    for o in range(octaves):
        c=max(1.5,cell/2**o); n=rng.random([int(s/c)+4 for s in shape]).astype(F); z=[s/(int(s/c)+1) for s in shape]
        g=np.meshgrid(*[np.arange(s,dtype=F)/c+rng.random()*1.0 for s in shape],indexing='ij'); out+=k*nd.map_coordinates(n,g,order=1,mode='nearest'); tot+=k; k*=.55
    return out/tot
class Sim:
    """axes: z (depth), y (up), x"""
    def __init__(s,shape,seed,ground=True):
        s.n=shape; s.r=np.random.default_rng(seed); s.v=[np.zeros(shape,F) for _ in range(3)]; s.T=np.zeros(shape,F); s.fuel=np.zeros(shape,F); s.soot=np.zeros(shape,F); s.dust=np.zeros(shape,F); s.ground=ground; s.c0=None
        s.g=np.meshgrid(*[np.arange(k,dtype=F) for k in shape],indexing='ij'); s.pool=ThreadPoolExecutor(8); s.c0=[a.copy() for a in s.g]; nr=np.random.default_rng(seed+99); q=nr.random((64,64,64)).astype(F); s.tex=sum(k*(lambda a:(a-a.mean())/a.std())(nd.gaussian_filter(q,g,mode='wrap')) for g,k in((3.2,1),(1.6,.8),(.8,.55)))/2.35
        k=[2*np.pi*np.fft.fftfreq(a) for a in (shape[0],2*shape[1] if ground else shape[1])]+[2*np.pi*np.fft.rfftfreq(shape[2])]
        s.k=np.meshgrid(*k,indexing='ij'); s.k=[a.astype(F) for a in s.k]; s.k2=sum((2-2*np.cos(a)) for a in s.k).astype(F); s.k2[0,0,0]=1
    def project(s,div):
        g=[np.gradient(v,axis=i) for i,v in enumerate(s.v)]; b=sum(g)-div
        if s.ground: b=np.concatenate([b,b[:,::-1]],1)
        p=fft.irfftn(-fft.rfftn(b,workers=8)/s.k2,s=b.shape,workers=8).astype(F)[:,:s.n[1]]
        for i in range(3): s.v[i]-=np.gradient(p,axis=i)
        if s.ground: s.v[1][:,0]=np.maximum(s.v[1][:,0],0)
    def step(s,dt,buoy=.16,cool=.05,burn=.35,conf=.55,expand=2.3,fade=.022,heavy=.03):
        c=[s.g[i]-dt*s.v[i] for i in range(3)]
        mid=[nd.map_coordinates(v,c,order=1,mode='nearest') for v in s.v]; c=[s.g[i]-dt*.5*(s.v[i]+mid[i]) for i in range(3)]
        fs=s.v+[s.T,s.fuel,s.soot,s.dust]+s.c0; r=list(s.pool.map(lambda f:nd.map_coordinates(f,c,order=1,mode='nearest',prefilter=False),fs)); s.v,(s.T,s.fuel,s.soot,s.dust),s.c0=r[:3],r[3:7],r[7:]
        b=s.fuel*(1-np.exp(-burn*dt))*(s.T>.12); s.fuel-=b; s.T=np.minimum(s.T+b*1.5,2.2); s.soot+=b*.9
        s.T-=dt*cool*(s.T**3*.55+s.T*.55); s.T=np.maximum(s.T,0); s.v[1]+=dt*(buoy*s.T-.012*s.soot-heavy*s.dust); s.soot*=1-fade*dt; s.dust*=1-fade*dt
        w=[np.gradient(s.v[2],axis=1)-np.gradient(s.v[1],axis=2),np.gradient(s.v[0],axis=2)-np.gradient(s.v[2],axis=0),np.gradient(s.v[1],axis=0)-np.gradient(s.v[0],axis=1)]
        m=np.sqrt(sum(a*a for a in w)); N=[np.gradient(m,axis=i) for i in range(3)]; q=np.sqrt(sum(a*a for a in N))+1e-5; N=[a/q for a in N]; e=conf*dt
        s.v[0]+=e*(N[1]*w[2]-N[2]*w[1]); s.v[1]+=e*(N[2]*w[0]-N[0]*w[2]); s.v[2]+=e*(N[0]*w[1]-N[1]*w[0])
        for v in s.v: v*=1-.03*dt
        s.project(b*expand/dt)
GLOW=.55
SM={'tank':(.043,.040,.037),'bomb':(.066,.057,.048),'air':(.046,.044,.043),'he':(.17,.15,.125),'muzzle':(.46,.44,.41),'flame':(.050,.046,.043)}
RAMP=np.array([(0,0,0),(.004,0,0),(.10,.014,.002),(1.5,.30,.012),(5.2,1.75,.09),(9.5,5.0,.75),(13,10.5,4.8)],F)
def fire(T):
    x=(T*4.2).clip(0,5.999); i=x.astype(int); f=(x-i)[...,None]; return RAMP[i]*(1-f)+RAMP[i+1]*f
def render(s,up=2,smoke=(.060,.054,.049),earth=(.21,.155,.10),amb=.55,ks=.55,kd=.40):
    T,so,du=s.T,s.soot,s.dust
    E=fire(T)*(np.minimum(T*3,1)[...,None])
    glow=np.stack([nd.gaussian_filter(E[...,i],6)*1.0+nd.gaussian_filter(E[...,i],14)*2.4 for i in range(3)],-1)
    dens=so*ks+du*kd
    sh=np.zeros_like(dens); acc=dens
    for i in range(1,22): sh+=nd.shift(dens,(i*.35,-i*.9,i*.62),order=0,mode='constant')          # towards the light: upper left, from the front
    sun=np.exp(-sh*.42)[...,None]; high=(.55+.45*np.clip(s.g[1]/s.n[1]*1.6,0,1))[...,None]
    mix=(du*kd/(dens+1e-5))[...,None]; alb=np.array(smoke,F)*(1-mix)+np.array(earth,F)*mix
    col=alb*(sun*np.array((1.75,1.62,1.38),F)+amb*high*np.array((.62,.72,.9),F))+alb*glow*.62*GLOW
    n0=s.n[1]*.72
    h,w=s.n[1]*up,s.n[2]*up; gy,gx=np.meshgrid((np.arange(h)+.5)/up-.5,(np.arange(w)+.5)/up-.5,indexing='ij')
    out=np.zeros((h,w,3),F); tr=np.ones((h,w,1),F); r=np.random.default_rng(3)
    jx,jy=[(nd.gaussian_filter(r.standard_normal((h,w)),1.1)*1.5+nd.gaussian_filter(r.standard_normal((h,w)),2.6)*3.2).astype(F) for _ in range(2)]
    for k in range(s.n[0]-1,-1,-1):                    # from the viewer (large z) away
        d=dens[k]; 
        if d.max()<1e-3 and T[k].max()<.02: continue
        c=[gy+jy*.55,gx+jx*.55]; S=lambda a:nd.map_coordinates(a,c,order=1,mode='constant')
        tx=nd.map_coordinates(s.tex,[S(q[k])*.42*64/n0 for q in s.c0],order=1,mode='grid-wrap'); m=np.clip(1+tx*1.0,0,3.4); a=(1-np.exp(-S(d)*m))[...,None]; C=np.stack([S(col[k,...,i]) for i in range(3)],-1); tt=np.clip(S(T[k])*(1+tx*.30),0,None); L=fire(tt)*np.minimum(tt*3,1)[...,None]
        fa=(1-np.exp(-S(T[k])*.10))[...,None]
        out+=tr*(a*C+L*.052); tr*=(1-a)*(1-fa)
    W=lambda k:np.clip(np.minimum(np.arange(k),np.arange(k)[::-1])/(k*.11),0,1)**1.5
    wx=W(w)[None]; wy=np.clip((h-1-np.arange(h))/(h*.16),0,1)[:,None] if s.ground else W(h)[:,None]; q=(wx*wy).astype(F); return out*q[...,None],(1-tr[...,0])*q
def tone(out,al):
    x=out*1.0; x=x/(1+x*.82); g=(x@np.array((.3,.55,.15),F))[...,None]; x=np.clip(g+(x-g)*1.22,0,1); lum=x.max(-1); a=np.maximum(al,np.clip(lum*1.25,0,1)); rgb=np.where(a[...,None]>1e-3,x/np.maximum(a,1e-3)[...,None],0).clip(0,1)**(1/2.2)
    return Image.fromarray((np.dstack([rgb,a]).clip(0,1)*255).astype('uint8')[::-1].copy(),'RGBA')
def start(kind,seed,n):
    sh={'tank':(int(n*.62),n,n),'air':(int(n*.7),n,n),'he':(int(n*.5),int(n*1.15),int(n*.85)),'bomb':(int(n*.62),int(n*1.1),int(n*1.15)),'muzzle':(int(n*.42),int(n*.55),int(n*1.35)),'flame':(int(n*.36),int(n*.52),int(n*1.9))}[kind]
    s=Sim(sh,seed,kind not in('air','muzzle','flame')); z,y,x=s.g; r=s.r; u=n/138; cz,cx=sh[0]/2,sh[2]/2; nz=fbm(sh,12*u,r); n2=fbm(sh,7*u,r)
    def ball(bx,by,bz,R,f,rough=14): return np.clip((R-np.sqrt((x-bx)**2+(y-by)**2+(z-bz)**2)+(nz-.5)*rough*u)/3,0,1)*f
    def push(by,rad,k,up=0,wide=1.2):
        R=np.sqrt((x-cx)**2+(y-by)**2+(z-cz)**2)+1; q=np.exp(-(R/(rad*u))**2)*np.clip((nz-.5)*8+1.1,0,3.2)
        s.v=[(s.v[0]+(z-cz)/R*q*k*u).astype(F),(s.v[1]+(y-by)/R*q*k*u+q*up*u).astype(F),(s.v[2]+(x-cx)/R*q*k*wide*u).astype(F)]
    def ring(w,h,k): s.dust=np.maximum(s.dust,(np.clip(1.15-np.hypot((x-cx)/(w*u),(z-cz)/(w*.7*u)),0,1)*np.clip(1-y/(h*u),0,1)*k*np.clip(nz*2.4-.5,0,2))).astype(F)
    def cone(jets,spread,high,k,rad):
        for i in range(jets):
            a=r.random()*6.28; t=r.random()**.7*spread; d=np.array((np.sin(t)*np.sin(a)*.7,np.cos(t),np.sin(t)*np.cos(a))); L=r.uniform(.5,1)*high*u; w=r.uniform(1.6,3.6)*u*rad
            q=(z-cz)*d[0]+y*d[1]+(x-cx)*d[2]; e=np.sqrt(np.maximum((z-cz)**2+y**2+(x-cx)**2-q*q,0)); m=np.exp(-(e/(w*(.6+q.clip(0)/L)))**2)*(q>-1)*np.clip(1.2-q/(.35*L),0,1)
            s.dust=np.maximum(s.dust,(m*k*np.clip(n2*2.2-.3,0,2)).astype(F)); 
            for c in range(3): s.v[c]+=(m*d[c]*np.minimum(L,60*u)*.034).astype(F)
    if kind=='tank':
        for i in range(12):
            a=r.random()*6.28; d=r.random()**.5*15*u; f=ball(cx+np.cos(a)*d*1.35,9*u+r.uniform(-2,10)*u,cz+np.sin(a)*d*.8,r.uniform(5.5,10.5)*u,r.uniform(.7,1.25)); s.fuel=np.maximum(s.fuel,f*np.clip(n2*2.2-.2,.15,1.5)); s.T=np.maximum(s.T,f*np.clip(n2*2.4-.2,.2,1.6))
        ring(36,4,2.2); push(8*u,19,3.4,1.0,1.35)
    elif kind=='air':
        for i in range(11):
            a=r.random()*6.28; d=r.random()**.5*13*u; f=ball(cx+np.cos(a)*d*1.4,sh[1]*.45+np.sin(a)*d*.8,cz+r.uniform(-8,8)*u,r.uniform(5,9.5)*u,r.uniform(.7,1.2)); s.fuel=np.maximum(s.fuel,f*np.clip(n2*2.2-.2,.15,1.5)); s.T=np.maximum(s.T,f*np.clip(n2*2.4-.2,.2,1.6))
        push(sh[1]*.45,18,3.4,.2,1.3)
    elif kind=='he':
        f=ball(cx,4*u,cz,8*u,.8); s.fuel=f.astype(F)*.22; s.T=f.astype(F)*.9; ring(26,4,2.2); cone(26,.50,96,3.4,1.0); push(3*u,9,.9,.4)
    elif kind=='bomb':
        for i in range(10):
            a=r.random()*6.28; d=r.random()**.5*13*u; f=ball(cx+np.cos(a)*d*1.3,6*u+r.uniform(-2,8)*u,cz+np.sin(a)*d*.8,r.uniform(5.5,10)*u,r.uniform(.7,1.2)); s.fuel=np.maximum(s.fuel,f*np.clip(n2*2.2-.2,.15,1.5)); s.T=np.maximum(s.T,f*np.clip(n2*2.4-.2,.2,1.6))
        ring(46,6,3.0); cone(20,1.0,80,3.4,1.7); push(5*u,20,3.6,1.8,1.3)
    elif kind=='muzzle':                                                                   # fires to the left, the mouth at 86 % of the width
        mx=sh[2]*.86; my=sh[1]*.45; q=mx-x; e=np.hypot(y-my,z-cz); m=np.exp(-(e/((3.2+q.clip(0)/u*.16)*u))**2)*(q>-2)*np.clip(1.15-q/(48*u),0,1); s.fuel=(m*1.1*np.clip(n2*2.2-.2,.1,1.5)).astype(F); s.T=(m*2.1).astype(F); s.soot=(m*.8).astype(F); s.v[2]-=(m*8.0*u*np.clip(nz*2.2-.1,.2,2)).astype(F); s.v[1]+=(m*(y-my)/(e+1)*1.2*u).astype(F); s.v[0]+=(m*(z-cz)/(e+1)*1.2*u).astype(F)
    return s

if __name__ == "__main__":
    if sys.argv[1] == "--sheets":
        ROOT.mkdir(parents=True, exist_ok=True)
        for name in SOURCES:
            im, n = sheet(sys.argv[2], name)
            im.save(ROOT / f"{name}.png", optimize=True)
            print(name, n, "frames", im.width // COLUMNS, "x", im.height // -(-n // COLUMNS))
        sys.exit()
    import time
    from concurrent.futures import ThreadPoolExecutor
    from scipy import fft, ndimage as nd
    kind,seed,out=sys.argv[1],int(sys.argv[2]),sys.argv[3]; n=int(sys.argv[4]) if len(sys.argv)>4 else 80; t=time.time(); s=start(kind,seed,n); P=[]
    take=[0,1,2,3,4,6,8,10,12,14,17,20,23,26,30,34,38,43,48,54,60,67]
    if kind=='flame': take=list(range(46,46+3*12,3))
    for i in range(max(take)+1):
        if kind=='flame':                                                                   # fed for as long as it lasts; from the right edge to the left
            z,y,x=s.g; my=s.n[1]*.50; cz=s.n[0]/2; q=s.n[2]*.955-x; e=np.hypot(y-my,z-cz); m=(np.exp(-(e/3.1)**2)*(q>-1)*(q<9)).astype(F); wob=(s.r.random(3)-.5); s.v[2]=s.v[2]*(1-m)-m*(9.5+wob[0]*1.6); s.v[1]=s.v[1]*(1-m)+m*(.55+wob[1]*1.1); s.v[0]=s.v[0]*(1-m)+m*wob[2]*.8; s.v[2]-=np.minimum(s.T,1)*.62*np.clip(1-q/(s.n[2]*.80),0,1); s.fuel=np.maximum(s.fuel,m*1.7); s.T=np.maximum(s.T,m*1.25)
        s.step(.9,**({'buoy':.045,'expand':.8,'cool':.075,'fade':.06,'burn':.085,'conf':.6} if kind=='flame' else {'buoy':.03,'expand':1.5,'cool':.16,'fade':.045} if kind=='muzzle' else {'buoy':.02,'cool':.22,'expand':1.2,'heavy':.085,'fade':.034,'conf':.7} if kind=='he' else {'cool':.062} if kind!='bomb' else {'cool':.085,'buoy':.12}))
        if i in take: P.append(tone(*render(s,smoke=SM[kind],ks=.20 if kind=='muzzle' else .42 if kind=='flame' else .55)))
        if i%10==0: print(i,f'{time.time()-t:.0f}s T',round(float(s.T.max()),2),'v',round(float(max(abs(v).max() for v in s.v)),2),'soot',round(float(s.soot.max()),2),flush=True)
    for i,p in enumerate(P): p.save(f'{out}_{i:02}.png')
    w,h=P[0].size; P=(P[::2][:11]+P[-1:] if len(P)>12 else P); o=Image.new('RGB',(w*6,h*2),(104,116,62) if kind!='air' else (96,150,205))
    for i,p in enumerate(P): o.paste(p,(i%6*w,i//6*h),p)
    o.thumbnail((1500,1500)); o.save(out+'.png')
