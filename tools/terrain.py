"""The mountains of the JD tracker, grown the way real ones are: land is pushed up along the year's closes,
then rivers and rockfall carve it down to a flat shore. setup(data) first, then bake(k, outdir) for k in n, a, v
(Nasdaq in front, the number one stock behind it, the fear index at the back)."""
import math,time,numpy as np,numba as nb
from PIL import Image
from scipy.ndimage import gaussian_filter as gf,map_coordinates as mc,gaussian_filter1d as g1
DX=.9;SUN=np.array([.84,.42,.34]);SUN/=np.linalg.norm(SUN)
ss=lambda t:np.clip(t,0,1)**2*(3-2*np.clip(t,0,1))
rs=np.random.RandomState(4)
def fbm(h,w,cell,oc=5,seed=0,ridge=False):
    r=np.random.RandomState(seed);o=np.zeros((h,w),np.float32);a=1;s=0
    for k in range(oc):
        c=max(1.,cell/2**k);g=r.rand(int(h/c)+4,int(w/c)+4).astype(np.float32);y,x=np.mgrid[0:h,0:w].astype(np.float32)
        v=mc(g,[y/c+1,x/c+1],order=3,mode='nearest') if h*w<4e5 else np.asarray(Image.fromarray(g).resize((int(g.shape[1]*c),int(g.shape[0]*c)),Image.BICUBIC))[:h,:w]
        if ridge:v=1-np.abs(v*2-1)
        o+=v*a;s+=a;a*=.5
    return o/s
def light(H,dx,top,seed,snowlow=9.,forest=True,trees=.55,cut=.47):
    """H rows = z (front is +z), columns = x. returns linear rgb radiance"""
    h,w=H.shape;gy,gx=np.gradient(H,dx);fx,fy=[],[]
    n1=fbm(h,w,64,6,seed);n2=fbm(h,w,14,4,seed+1);n3=fbm(h,w,5,2,seed+2)
    # small rock relief: ribs run down the fall line, ledges run across
    rib=fbm(h,w,22,5,seed+3,True);H2=H+(rib-.5)*.9*ss(H/12)+(n3-.5)*.16
    gy,gx=np.gradient(H2,dx);nl=np.sqrt(gx*gx+gy*gy+1);Nx,Ny,Nz=-gx/nl,1/nl,-gy/nl
    # sky visibility and shadow from horizons
    vis=np.zeros_like(H);sh=np.zeros_like(H);st=[1,2,3,5,8,12,18,27,40,60,88]
    def horizon(az,steps):
        m=np.full(H.shape,-9,np.float32);cx,cz=math.cos(az),math.sin(az)
        for s in steps:
            ox,oz=int(round(cx*s)),int(round(cz*s))
            if not(ox or oz):continue
            P=np.full(H.shape,-3,np.float32);y0,y1=max(0,-oz),min(h,h-oz);x0,x1=max(0,-ox),min(w,w-ox)
            P[y0:y1,x0:x1]=H2[y0+oz:y1+oz,x0+ox:x1+ox];np.maximum(m,(P-H2)/(math.hypot(ox,oz)*dx),out=m)
        return m
    for k in range(12):
        m=horizon(k/12*2*math.pi+.1,st);vis+=1-np.sin(np.arctan(np.maximum(m,0)))
    vis/=12
    az=math.atan2(SUN[2],SUN[0]);el=SUN[1]/math.hypot(SUN[0],SUN[2]);far=[1,2,3,4,6,8,11,15,20,27,36,48,64,85,113,150,200,260]
    for o in(-.09,-.03,.03,.09):sh+=ss((el-horizon(az+o,far))/.16+.5)/4
    slope=Ny;con=np.clip((gf(H,9*.09/dx)-H)*1.1,-1,1);con2=np.clip((gf(H2,3)-H2)*3,-1,1)
    snow=ss((slope-cut+con*.34+con2*.07+(n1-.5)*.34+(n2-.5)*.30)/.16);snow*=ss((H-snowlow*.35+(n1-.5)*11)/(snowlow*.8))
    # strata
    strat=np.sin(H2*5.2+n1*9+n2*2)*.5+.5;strat=strat*.6+.4*(np.sin(H2*13.+n1*17+n3*3)*.5+.5)
    rock=np.stack([.105+.10*n2,.105+.098*n2,.118+.10*n2],-1)*(.55+.6*strat*n3+.35*n1)[...,None]
    warm=ss((n1-.5)*5)[...,None];rock=rock*(1+warm*np.array([.22,.05,-.12]))
    fo=np.zeros_like(H)
    if forest:
        fo=ss((snowlow*1.05-H+(n1-.5)*9)/4)*ss((slope-.42)/.14)
        tr=rs.rand(h,w).astype(np.float32);tr=gf(tr,.75);tr=(tr-tr.min())/(tr.max()-tr.min());lo,hi=np.percentile(tr,[30,70]);fo=fo*ss((tr-lo)/(hi-lo)+.1)*trees
        rock=rock*(1-.4*ss((snowlow-H)/4))[...,None]
        gr=ss((snowlow*.9-H)/3)[...,None];snow=np.maximum(snow,(gr[...,0]*.85*ss((n2-.34)*6)))
    snowc=np.array([.80,.85,.93]);alb=rock*(1-snow[...,None])+snowc*(.93+.12*n2)[...,None]*snow[...,None]
    alb=alb*(1-fo[...,None]*.86)+np.array([.020,.030,.034])*fo[...,None]*.86
    soft=lambda n:n
    dl=np.clip(Nx*SUN[0]+Ny*SUN[1]+Nz*SUN[2],0,1);dl_s=np.clip(gf(Nx,1.6)*SUN[0]+gf(Ny,1.6)*SUN[1]+gf(Nz,1.6)*SUN[2],0,1)
    d_=dl*(1-snow)+(dl_s*.72+dl*.28)*snow
    E=np.array([.86,.93,1.10])*2.9*(d_*sh)[...,None]
    amb=(np.array([.060,.090,.185])*(Ny*.5+.5)[...,None]+np.array([.05,.035,.035])*np.clip(Nz*.5+.1,0,1)[...,None])*(vis**1.35)[...,None]
    lumi=gf((alb.mean(-1)*(d_*sh)),7);bounce=np.array([.75,.86,1.1])*(lumi*(1-vis)*1.5)[...,None]
    L=alb*(E+amb+bounce)
    return L,snow
def enc(L):# radiance 0..2 stored with a square root curve
    return (np.sqrt(np.clip(L/2.0,0,1))*255+.5).astype('uint8')
def save16(H,f,lo,hi):
    q=np.clip((H-lo)/(hi-lo)*65535,0,65535).astype(np.uint16)
    # delta along rows packs well
    im=np.stack([q>>8,q&255,np.zeros_like(q)],-1).astype('uint8');Image.fromarray(im).save(f,optimize=True)
@nb.njit(cache=True)
def flow(H,base,rec,ln):
    h,w=H.shape
    for i in range(h):
        for j in range(w):
            k=i*w+j;rec[k]=k;ln[k]=1.
            if base[i,j]:continue
            b=0.
            for a in range(-1,2):
                for c in range(-1,2):
                    y=i+a;x=j+c
                    if (a==0 and c==0) or y<0 or x<0 or y>=h or x>=w:continue
                    L=1.41421 if a and c else 1.;s=(H[i,j]-H[y,x])/L
                    if s>b:b=s;rec[k]=y*w+x;ln[k]=L
@nb.njit(cache=True)
def carve(z,rec,ln,order,U,K,m,dt,dx,area):
    n=z.size
    for k in range(n):area[k]=dx*dx
    for q in range(n):
        k=order[q]
        if rec[k]!=k:area[rec[k]]+=area[k]
    for q in range(n-1,-1,-1):
        k=order[q];r=rec[k]
        if r==k:continue
        f=K[k]*dt*area[k]**m/(ln[k]*dx);z[k]=(z[k]+U[k]*dt+f*z[r])/(1+f)
@nb.njit(cache=True)
def slump(H,base,tc,dx,it):
    h,w=H.shape;D=np.zeros_like(H)
    for _ in range(it):
        D[:]=0
        for i in range(1,h-1):
            for j in range(1,w-1):
                for a,c,L in((0,1,1.),(1,0,1.),(1,1,1.41421),(1,-1,1.41421)):
                    y=i+a;x=j+c;d=H[i,j]-H[y,x];lim=tc[i,j]*L*dx
                    if d>lim:q=(d-lim)*.16;D[i,j]-=q;D[y,x]+=q
                    elif -d>lim:q=(-d-lim)*.16;D[i,j]+=q;D[y,x]-=q
        for i in range(h):
            for j in range(w):
                if not base[i,j]:H[i,j]+=D[i,j]
@nb.njit(cache=True)
def fill(H,base,eps):
    h,w=H.shape
    for _ in range(3):
        for s in range(2):
            for i in range(1,h-1):
                for j in range(1,w-1):
                    if s:ii=h-1-i;jj=w-1-j
                    else:ii=i;jj=j
                    if base[ii,jj]:continue
                    m=1e9
                    for a in range(-1,2):
                        for c in range(-1,2):
                            if a or c:m=min(m,H[ii+a,jj+c])
                    if H[ii,jj]<m:H[ii,jj]=m+eps
def smooth_days(a,s):
    a=np.pad(a,12,mode='edge');return g1(a.astype(float),s)[12:-12]
def crestf(v,lo,hi,s):
    q=smooth_days((v-v.min())/(v.max()-v.min()),s);q=(q-q.min())/(q.max()-q.min());h=lo+(hi-lo)*q
    return lambda x:np.interp(x/DX+(N-1)/2,np.arange(N),h)
def setup(data):
    global C,A,V,N,XE,J
    C=np.array([r[1] for r in data["ix"]],float);A=np.array(data["ap"],float);V=np.array(data["vx"],float);N=len(C);XE=(N-1)/2*DX
    J={'n':dict(f=crestf(C,9,37,1.7),pad=30,back=-34,dep=66,w=3200,gw=620,gh=150,top=37,low=7.0,seed=5,shore=60),
        'a':dict(f=crestf(A,17,47,3.6),pad=56,back=-34,dep=66,w=1536,gw=300,gh=64,top=47,low=10,seed=9,shore=60),
        'v':dict(f=crestf(V,24,60,6.5),pad=70,back=-40,dep=84,w=1280,gw=280,gh=60,top=60,low=13,seed=14,shore=78)}
def shoreline(k,x,o):
    r=np.random.RandomState(o['seed']);p=sum(a*np.sin(x/l+r.rand()*6.28) for a,l in((3.0,27),(2.0,12.5),(1.0,6.1),(.45,2.9)));s=o['shore']+p
    if k=='n':# the bay in front of the lighthouse keeps its water
        s=s-16.5*ss((x-(XE-26))/20);s=s-30*ss((x-(XE+13))/20)**1.2
        s=s-14*ss((-x-(XE-6))/30)
    return s
def grow(k):
    o=J[k];xe=XE+o['pad']*DX;dx=.30 if k=='n' else .36;w=int(2*xe/dx)+1;z=np.arange(o['back'],o['dep']+dx,dx);h=len(z);x=np.linspace(-xe,xe,w);r=np.random.RandomState(o['seed'])
    end=ss(1-np.maximum(0,np.abs(x)-XE)/(o['pad']*DX));crest=o['f'](x)*(.0+1.*end)
    sh=shoreline(k,x,o);bk=o['back']+4+3*np.sin(x/19+2);Z=np.repeat(z[:,None],w,1);SHr=np.repeat(sh[None],h,0)
    # the divide wanders a little; spurs come down to the shore between valleys
    n1=fbm(h,w,60,4,o['seed']);n2=fbm(h,w,20,4,o['seed']+1);zc=2.6*np.sin(x/21.+1)+2.0*np.sin(x/9.3)+.9*np.sin(x/4.1)
    d=Z-zc[None];front=np.clip(d/np.maximum(sh[None]-zc[None]-13,8),0,1.4);backp=np.clip(-d/np.maximum(zc[None]-bk[None],8),0,1.4)
    t=np.where(d>0,front,backp);U=crest[None]/30*np.clip(1-t,0,1)**.55*(.55+.9*n1)+.004;U=U*(1+1.5*np.exp(-(d/2.2)**2))
    base=(Z>=SHr-11.5)|(Z<=bk[None])|(crest[None]<.35);base[0]=base[-1]=True;base[:,0]=base[:,-1]=True
    H=(crest[None]*np.clip(1-t,0,1)*(.7+.6*n2)+r.rand(h,w)*.4);H[base]=0
    K=(.052*(.55+.9*fbm(h,w,34,3,o['seed']+4))).ravel();rec=np.zeros(h*w,np.int64);ln=np.zeros(h*w);ar=np.zeros(h*w);tc=np.full((h,w),1.02)
    for it in range(230):
        if it%5==0:fill(H,base,1e-3)
        flow(H,base,rec,ln);zz=H.ravel();od=np.argsort(-zz,kind='stable');carve(zz,rec,ln,od,np.where(base.ravel(),0,U.ravel()),K,.46,1.3,dx,ar);H=zz.reshape(h,w)
        if it%4==0:slump(H,base,tc,dx,3)
    # crest height follows the data, blended smoothly down the flanks
    cr=np.max(np.where(np.abs(d)<9,H,0),0);ra=crest/np.maximum(cr,1);ra=g1(ra,1.1/dx);H=H*ra[None]
    tc=.62+.62*ss((H-o['low']*1.1)/(o['top']*.45))+.35*(n2-.5);slump(H,base,tc,dx,70)
    # shore: a low snowy plain that ends in a beach
    ds=SHr-Z;tilt=np.clip(ds,-20,16);pl=np.where(ds>0,.10+.125*np.minimum(ds,9)+.05*np.maximum(ds-9,0)+(n2-.5)*.9*ss(ds/7)+(n1-.5)*.9*ss(ds/9),ds*.34);pl=pl*np.where(ds>0,ss(end*3.2)[None],1)-3.2*(1-ss(end*7))[None]*(ds>-1)
    a=ss((ds-8.5)/11);H=np.where(ds>0,np.maximum(H*a+pl*(1-a),pl*(1-a*.8)),pl);H=np.maximum(H,-3.0);H=np.where(Z<bk[None]+1,np.minimum(H,-1+.5*(Z-bk[None])),H)
    H=gf(H,.55);return H.astype(np.float32),x,z,zc,o,xe
def bake(k,O):
    t=time.time();H0,x0,zc0,zc,o,xe=grow(k);w=o['w'];dx=2*xe/(w-1);z0,z1=o['back'],o['dep'];h=int((z1-z0)/dx);yy=np.linspace(0,H0.shape[0]-1,h);xx=np.linspace(0,H0.shape[1]-1,w)
    H=np.asarray(Image.fromarray(H0).resize((w,h),Image.BICUBIC)).astype(np.float32);low=ss((H-1.5)/6);sl=np.hypot(*np.gradient(gf(H,3),dx))
    # broken rock where it is steep
    f1=fbm(h,w,30,5,o['seed']+20,True);f2=fbm(h,w,9,3,o['seed']+21);H+=((f1-.5)*1.3+(f2-.5)*.16)*low*ss((sl-.55)/.6)
    L,s=light(H,dx,o['top'],{'n':11,'a':31,'v':51}[k],o['low'],trees=.0,cut=.56)
    L=np.clip(L+(L-gf(L,(1.3,1.3,0)))*.40,0,2.2);im=Image.fromarray(enc(L));im.save(O+k+'.webp',quality=68 if k=='n' else 74,method=5)
    j0=int(round(o['gh']*.20));gh=o['gh'];zz=np.concatenate([z0*(1-np.arange(j0)/j0)**1.15,z1*(np.arange(gh-j0)/(gh-j0-1))**1.10]);zz[j0]=0
    xi=np.linspace(0,w-1,o['gw']);M=mc(gf(H,(.8,.8)),[np.repeat(((zz-z0)/(z1-z0)*(h-1))[:,None],o['gw'],1),np.repeat(xi[None],gh,0)],order=1);save16(M,O+k+'_h.png',-4,100)
    me=dict(xe=xe,z0=z0,z1=float(z1),gw=o['gw'],gh=gh,zz=[round(float(q),3) for q in zz])
    if k=='n':# where the crest is on each day, read off the finished mesh
        cx=[(i-(N-1)/2)*DX for i in range(N)];ch=[];cz=[]
        for q in cx:
            u=(q+xe)/(2*xe)*(o['gw']-1);a=int(u);col=M[:,a]*(1-(u-a))+M[:,a+1]*(u-a);col=np.where(np.abs(zz)<11,col,-9);j=int(col.argmax());ch.append(float(col[j]));cz.append(float(zz[j]))
        me['ch']=[round(q,2) for q in ch];me['cz']=[round(float(q),2) for q in g1(np.array(cz),1.0)];me['corr']=round(float(np.corrcoef(ch,C)[0,1]),3)
    print(k,h,w,'snow',round(float(s[H>9].mean()),2),round(time.time()-t,1),'s');return me
