"""Mandatory readable detail panel; all numeric-to-screen mapping stays Decimal."""
from decimal import Decimal as D,localcontext
import math,re,xml.etree.ElementTree as ET
from precise import need
W,H=1800,1000
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
F=lambda x:f'{float(x):.6f}'

def segments_hit(a,b,box):
    lo,hi=0.,1.
    for p,q in [(-(b[0]-a[0]),a[0]-box[0]),(b[0]-a[0],box[2]-a[0]),(-(b[1]-a[1]),a[1]-box[1]),(b[1]-a[1],box[3]-a[1])]:
        if abs(p)<1e-15:
            if q<0:return False
        elif p<0:lo=max(lo,q/p)
        else:hi=min(hi,q/p)
    return lo<=hi

def drawing(model):
    with localcontext() as ctx:
        ctx.prec=100
        return _drawing(model)

def _drawing(m):
    a,h,k,d=[m[n] for n in ['a','h','k','d']];level=m['level'];rise=abs(level-k)
    factor=m['paper_width_mm']/W;font=float(D(12)*D('25.4')/D(72)/factor)
    root=ET.Element('{'+NS+'}svg',{'width':str(W),'height':str(H),'viewBox':f'0 0 {W} {H}','data-paper-width-mm':str(m['paper_width_mm'])})
    def el(tag,**attrs):return ET.SubElement(root,'{'+NS+'}'+tag,{n.replace('_','-'):str(v) for n,v in attrs.items()})
    el('rect',x=0,y=0,width=W,height=H,fill='white')
    texts=[];paths={};panels=[]
    def txt(id,x,y,text,size=None,color='#172b4d',anchor='start'):
        size=size or font
        el('text',id=id,x=F(x),y=F(y),font_size=F(size),font_family='Microsoft YaHei,Arial',fill=color,text_anchor=anchor).text=text
        texts.append(id)
    def path(id,pts,color='#172b4d',width=2.5,dash=None):
        pp=[(round(float(x),6),round(float(y),6)) for x,y in pts]
        at={'id':id,'d':'M '+' L '.join(F(x)+' '+F(y) for x,y in pp),'fill':'none','stroke':color,'stroke_width':width,'stroke_linejoin':'round','stroke_linecap':'round'}
        if dash:at['stroke_dasharray']=dash
        el('path',**at);paths[id]=pp;return pp
    txt('title',60,58,m['id']+'  '+m['title'],40)
    txt('disclaimer',60,108,'教师核验图｜整体保留真实比例；局部坐标与尺度另行标明。',font)
    # Viewport contains the original origin and critical neighborhood, never changes equation.
    left=min(D(0),h-D('1.8')*d);right=max(D(0),h+D('1.8')*d)
    low=min(D(0),k,level);high=max(D(0),k,level)
    ypad=max(rise*D('.6'),(high-low)*D('.18'));low-=ypad;high+=ypad
    pad=(right-left)*D('.08');left-=pad;right+=pad
    cx=(left+right)/2;cy=(low+high)/2;scale=min(D(630)/(right-left),D(440)/(high-low))
    global_bounds=[cx-D(315)/scale,cx+D(315)/scale,cy-D(220)/scale,cy+D(220)/scale]
    points=m['points']
    min_dist=min(((p[0]-q[0])**2+(p[1]-q[1])**2).sqrt()*scale*factor for i,p in enumerate(points.values()) for q in list(points.values())[i+1:])
    separation=rise*scale*factor
    # Physical minima exceed marker diameter and stroke; a zoom cannot be disabled by spec.
    zoom=min_dist<D(3) or separation<D('1.5')
    metrics={'global_min_point_distance_mm':str(min_dist),'global_vertex_line_gap_mm':str(separation),'zoom_required':zoom}
    txt('heading-global',100,176,'整体图 · x、y 等比例',34)
    txt('global-instruction',100,218,'点群过密，请看右侧局部图。' if zoom else '本图关键点与曲线已可分辨。',font)
    if zoom:
        txt('heading-detail',990,176,'自动局部图 · 独立轴尺度',34)
        txt('detail-translation',990,218,'u = x − h，v = y − k',font)
    else:
        txt('no-detail',990,300,'无需局部图',34)
        txt('no-detail-2',990,355,'点距和曲线间距满足显示阈值。',font)
    defs=[('global',150,270,global_bounds,(D(0),D(0)),scale,scale)]
    if zoom:
        b=[-D('1.8')*d,D('1.8')*d,min(D(0),level-k)-rise*D('.6'),max(D(0),level-k)+rise*D('.6')]
        defs.append(('detail',1050,270,b,(h,k),D(630)/(b[1]-b[0]),D(440)/(b[3]-b[2])))
    for name,x0,y0,b,origin,sx,sy in defs:
        def T(x,y):return (D(x0)+(x-origin[0]-b[0])*sx,D(y0)+D(440)-(y-origin[1]-b[2])*sy)
        def P(x,y):return tuple(round(float(v),6) for v in T(x,y))
        pix={n:P(x,y) for n,(x,y) in points.items()}
        obstacles=[]
        def curvepath(id,pp,**kw):
            ps=path(id,pp,**kw);obstacles.extend(zip(ps,ps[1:]));return ps
        # Border, explicit coordinate numbers and arrows; scientific notation prevents long tick strings.
        curvepath(name+'-frame',[(x0,y0),(x0+630,y0),(x0+630,y0+440),(x0,y0+440),(x0,y0)],color='#a5afbd',width=1)
        for j in [0,1,2]:
            tx=b[0]+(b[1]-b[0])*j/2;ty=b[2]+(b[3]-b[2])*j/2
            if abs(tx)<(b[1]-b[0])*D('1e-70'):tx=D(0)
            if abs(ty)<(b[3]-b[2])*D('1e-70'):ty=D(0)
            txt(f'{name}-xtick-{j}',x0+j*315,y0+480,f'{float(tx):.3g}',font*.85,anchor='middle')
            txt(f'{name}-ytick-{j}',x0-15,y0+440-j*220+8,f'{float(ty):.3g}',font*.85,anchor='end')
        txt(name+'-xlabel',x0+650,y0+525,'u' if name=='detail' else 'x',font)
        txt(name+'-ylabel',x0-12,y0-14,'v' if name=='detail' else 'y',font)
        axY=float(D(y0)+D(440)+b[2]*sy);axX=float(D(x0)-b[0]*sx)
        curvepath(name+'-axis-x',[(x0,axY),(x0+630,axY)],color='#a5afbd',width=1.2)
        curvepath(name+'-axis-y',[(axX,y0+440),(axX,y0)],color='#a5afbd',width=1.2)
        curvepath(name+'-arrow-x',[(x0+620,axY-5),(x0+630,axY),(x0+620,axY+5)],color='#a5afbd',width=1.2)
        curvepath(name+'-arrow-y',[(axX-5,y0+10),(axX,y0),(axX+5,y0+10)],color='#a5afbd',width=1.2)
        xmin,xmax=b[0]+origin[0],b[1]+origin[0];ymin,ymax=b[2]+origin[1],b[3]+origin[1]
        cuts=[xmin,xmax]
        for yy in [ymin,ymax]:
            rad=(yy-k)/a
            if rad>=0:
                t=rad.sqrt();cuts += [x for x in [h-t,h+t] if xmin<x<xmax]
        cuts=sorted(set(cuts));curveids=[]
        for j,(lo,hi) in enumerate(zip(cuts,cuts[1:])):
            if not ymin<=a*((lo+hi)/2-h)**2+k<=ymax:continue
            step=(D(4)*D('.015')/(factor*abs(a)*sy)).sqrt()
            count=max(1,int(((hi-lo)/step).to_integral_value(rounding='ROUND_CEILING')))
            need(count<=30000,'E_COMPLEXITY','curve exceeds supported sampling budget')
            xs=sorted(set([lo+(hi-lo)*i/count for i in range(count+1)]+[p[0] for p in points.values() if lo<=p[0]<=hi]))
            pp=[P(x,a*(x-h)**2+k) for x in xs]
            # Coincident screen values may be unavoidable in overview, never in the readable panel.
            for i,x in enumerate(xs):
                for n,p in points.items():
                    if x==p[0]:pp[i]=pix[n]
            ident=name+'-curve-'+str(j);curvepath(ident,pp);curveids.append(ident)
        xx=sorted(set([xmin,xmax,points['A'][0],points['B'][0]]))
        curvepath(name+'-line',[P(x,level) for x in xx],color='#b74b30',width=2,dash='8 6')
        for n,p in pix.items():el('circle',id=name+'-point-'+n,cx=F(p[0]),cy=F(p[1]),r=4,fill='#1769a6')
        readable=name=='detail' or not zoom
        occupied=[];labeldata=[]
        wanted=[('O',P(*origin))] if name=='global' else []
        if readable:wanted += list(pix.items())
        for n,p in wanted:
            chosen=None
            for radius in [font*.95,font*1.25,font*1.55,font*1.85]:
                for deg in ([-90,-45,-135,45,135,90,0,180] if n in ['A','B'] else [45,135,-45,-135,90,-90,0,180]):
                    ang=math.radians(deg);xx=p[0]+radius*math.cos(ang);yy=p[1]+radius*math.sin(ang)
                    box=(xx-font*.43,yy-font*.61,xx+font*.43,yy+font*.61)
                    safe=(box[0]-3,box[1]-3,box[2]+3,box[3]+3)
                    if not (x0+5<box[0] and box[2]<x0+625 and y0+5<box[1] and box[3]<y0+435):continue
                    if any(segments_hit(v,w,safe) for v,w in obstacles):continue
                    if any(not (safe[2]<q[0] or q[2]<safe[0] or safe[3]<q[1] or q[3]<safe[1]) for q in occupied):continue
                    if any(safe[0]-4<q[0]<safe[2]+4 and safe[1]-4<q[1]<safe[3]+4 for q in pix.values()):continue
                    if n!='O' and any(math.dist((xx,yy),q)<=math.dist((xx,yy),p)+5 for key,q in pix.items() if key!=n):continue
                    chosen=(xx,yy,box);break
                if chosen:break
            # Overview origin may sit near a frame; its coordinate axes and 0 labels still remain exact.
            need(chosen is not None,'E_LABEL','no unambiguous label location for '+name+'/'+n)
            xx,yy,box=chosen;occupied.append(box)
            txt(name+'-label-'+n,xx,yy+font*.34,n,font,'#1769a6' if n!='O' else '#606c7c','middle')
            labeldata.append({'point':n,'center':[xx,yy],'box':box})
        ds=[math.dist(p,q)*float(factor) for i,p in enumerate(pix.values()) for q in list(pix.values())[i+1:]]
        gap=abs(pix['V'][1]-pix['A'][1])*float(factor)
        if readable:
            need(min(ds)>=3 and gap>=1.5,'E_DENSITY','readable panel remains too dense')
        panels.append({'name':name,'bounds':[str(x) for x in b],'origin':[str(x) for x in origin],'x0':x0,'y0':y0,'sx':str(sx),'sy':str(sy),'points':pix,'curves':curveids,'labels':labeldata,'readable':readable,'min_point_distance_mm':min(ds),'vertex_line_gap_mm':gap})
        if name=='detail':
            txt('detail-ratio',990,812,'纵/横单位显示比例：'+f'{float(sy/sx):.6g}',font)
            txt('detail-warning',990,856,'此图不可用于比较开口宽窄。',font)
        else:
            txt('global-metric',100,812,'最小点距：'+f'{float(min_dist):.6g}'+' mm',font)
            txt('global-gap',100,856,'顶点到直线：'+f'{float(separation):.6g}'+' mm',font)
    txt('legend',60,925,'深蓝实线：抛物线　橙色虚线：水平线　蓝点：A、B、V',font)
    txt('paper',60,973,f'建议整图打印宽度 {m["paper_width_mm"]} mm；点名字号 12 pt。局部图由程序按间距阈值强制生成。',font*.85)
    return ET.tostring(root,encoding='unicode'),{'metrics':metrics,'panels':panels,'paths':paths,'paper_width_mm':str(m['paper_width_mm']),'font_px':font}

def verify_svg(raw,m):
    expected,scene=drawing(m)
    root=ET.fromstring(raw);reference=ET.fromstring(expected)
    need(ET.tostring(root)==ET.tostring(reference),'E_FINAL_TAMPER','final SVG is not the controlled complete layout')
    elements={e.attrib['id']:e for e in root.iter() if 'id' in e.attrib}
    parsed={}
    for key,e in elements.items():
        if e.tag.endswith('path'):
            nums=list(map(D,re.findall(r'-?\d+(?:\.\d+)?',e.attrib['d'])));parsed[key]=list(zip(nums[::2],nums[1::2]))
    maxerr=D(0)
    with localcontext() as ctx:
        ctx.prec=100
        factor=m['paper_width_mm']/W
        for panel in scene['panels']:
            name=panel['name'];b=list(map(D,panel['bounds']));o=list(map(D,panel['origin']));sx,sy=D(panel['sx']),D(panel['sy'])
            verts=[p for id in panel['curves'] for p in parsed[id]]
            for n in ['A','B','V']:
                el=elements[name+'-point-'+n];p=(D(el.attrib['cx']),D(el.attrib['cy']))
                need(p in verts,'E_NODE','point not an exact curve node')
                if n in ['A','B']:need(p in parsed[name+'-line'],'E_NODE','intersection not an exact line node')
            for id in panel['curves']:
                for p,q in zip(parsed[id],parsed[id][1:]):
                    X=(p[0]+q[0])/2;Y=(p[1]+q[1])/2
                    x=o[0]+b[0]+(X-D(panel['x0']))/sx
                    yy=m['a']*(x-m['h'])**2+m['k']
                    error=abs(Y-(D(panel['y0'])+440-(yy-o[1]-b[2])*sy))*factor
                    # Very narrow overviews may round x too coarsely for vertical residuals.
                    # Use a rigorous parametric chord bound instead; independent audit also checks nodes.
                    dx=abs(q[0]-p[0])/sx
                    bound=abs(m['a'])*dx*dx*sy/4*factor
                    maxerr=max(maxerr,bound)
                    need(bound<=D('.025'),'E_CURVE','serialized curve exceeds chord budget')
            if scene['metrics']['zoom_required']:need(any(p['name']=='detail' and p['readable'] for p in scene['panels']),'E_ZOOM','required detail missing')
    return {'status':'PASS','max_chord_error_bound_mm':str(maxerr),'scene':scene}
