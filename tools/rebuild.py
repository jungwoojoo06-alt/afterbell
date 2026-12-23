"""Rebuilds the JD tracker page around the newest closes.
  python3 -I rebuild.py /home/user/jd/latest.json /home/user/jd/site/index.html
Reads the checker's output, grows the three mountain ranges from it (about 30 seconds) and fills template.html.
Prints "READY <file> <last close>" when the page is good to update, or "FAILED: <why>" and writes nothing."""
import sys,os,json,re,base64,subprocess,tempfile
HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE);os.environ.setdefault('NUMBA_CACHE_DIR','/tmp/jd-numba')
NAMES={'AAPL':'Apple','NVDA':'Nvidia','MSFT':'Microsoft','GOOGL':'Alphabet','AMZN':'Amazon','META':'Meta','AVGO':'Broadcom','TSLA':'Tesla'}
def deps():
    try:import numba,scipy,PIL
    except ImportError:
        c=[sys.executable,'-m','pip','install','-q','numba','scipy','pillow']
        if subprocess.run(c).returncode:subprocess.run(c+['--break-system-packages'],check=True)
def load(f):
    d=json.load(open(f))
    while 'json' in d and 'date' not in d:d=json.loads(d['json'])
    return d
def scene(d):
    """what the landscape is made of: closes, the other two lines on the same days, the biggest companies, the wait"""
    ix=[list(r[:3]) for r in d['ixic_recent']]
    def on(rows):
        m=dict((r[0],r[1]) for r in rows);last=rows[0][1];o=[]
        for r in ix:last=m.get(r[0],last);o.append(last)
        return o
    px={w['sym']:w['price'] for w in d.get('watch',[])};sh=d.get('shares_b',{});cap={k:px[k]*sh[k]/1000 if px.get(k) and sh.get(k) else v for k,v in d['approx_caps_tn'].items()}
    top=sorted(cap.items(),key=lambda x:-x[1])[:5];ex=d.get('crisis_exit_date');last=[x for x in d.get('neg3_days',[]) if ex and x<ex]
    return dict(ix=ix,ap=on(d['leader_recent']),vx=on(d['vix_recent']),caps=[[k,NAMES.get(k,k),round(v,3)] for k,v in top],exit=ex if last else None,last=max(last) if last else None)
def job(a):
    import terrain;terrain.setup(a[1]);return a[0],terrain.bake(a[0],a[2])
def main(src,out):
    d=load(src);s=scene(d);n=len(s['ix'])
    assert n>=200 and all(r[1]>0 for r in s['ix']) and s['ix'][-1][0]==d['date'],'closes are incomplete'
    assert min(s['ap'])>0 and min(s['vx'])>0 and len(s['caps'])==5,'stock or fear index data is incomplete'
    deps();from concurrent.futures import ProcessPoolExecutor as P
    with tempfile.TemporaryDirectory() as t:
        t+='/'
        with P(3) as p:meta=dict(p.map(job,[(k,s,t) for k in 'nav']))
        assert meta['n']['corr']>.9,'the ridge does not follow the closes'
        b=lambda f,m:'data:image/%s;base64,'%m+base64.b64encode(open(t+f,'rb').read()).decode()
        art={}
        for k in 'nav':art[k]=b(k+'.webp','webp');art[k+'_h']=b(k+'_h.png','png')
    js=lambda x:json.dumps(x,separators=(',',':')).replace('</','<\\/')
    h=open(HERE+'/template.html',encoding='utf-8').read()
    for a,v in(('/*SNAP*/',js(d)),('/*DATA*/',js(s)),('/*META*/',js(meta)),('/*ART*/',js(art))):
        assert h.count(a)==1,'template slot '+a;h=h.replace(a,v)
    os.makedirs(os.path.dirname(os.path.abspath(out)),exist_ok=True);open(out,'w',encoding='utf-8').write(h)
    print('READY',out,d['date'],'%.1f MB'%(len(h)/1e6),'ridge match',meta['n']['corr'])
if __name__=='__main__':
    try:main(*sys.argv[1:3])
    except Exception as e:print('FAILED:',type(e).__name__,e);sys.exit(1)
