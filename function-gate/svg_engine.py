"""Deterministic, restricted SVG construction and independent final-file checks."""
import math,json,xml.etree.ElementTree as ET
from math_model import need,GateError,value,roots
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
fmt=lambda v:f'{v:.6f}'

def inside(p,b):return b[0]<=p[0]<=b[2] and b[1]<=p[1]<=b[3]
def crosses(a,b,r):
    if inside(a,r) or inside(b,r):return True
    lo,hi=0.,1.
    for p,q in [(-(b[0]-a[0]),a[0]-r[0]),(b[0]-a[0],r[2]-a[0]),(-(b[1]-a[1]),a[1]-r[1]),(b[1]-a[1],r[3]-a[1])]:
        if abs(p)<1e-12:
            if q<0:return False
        elif p<0:lo=max(lo,q/p)
        else:hi=min(hi,q/p)
    return lo<=hi

def overlaps(a,b):return not(a[2]<b[0] or b[2]<a[0] or a[3]<b[1] or b[3]<a[1])

def intervals(c,domain,bounds):
    xmin,xmax,ymin,ymax=bounds
    if domain:
        xmin=max(xmin,domain['min']) if domain['min'] is not None else xmin
        xmax=min(xmax,domain['max']) if domain['max'] is not None else xmax
    if xmin>=xmax:return []
    cuts=[xmin,xmax]
    for y in [ymin,ymax]:
        try: rr=roots([c[0],c[1],c[2]-y])
        except GateError:rr=[]
        cuts += [x for x in rr if xmin<x<xmax]
    cuts=sorted(set(cuts))
    return [(a,b) for a,b in zip(cuts,cuts[1:]) if ymin-1e-9<=value(c,(a+b)/2)<=ymax+1e-9]

def render(model):
    lay=model['layout'];bounds=lay['bounds'];xmin,xmax,ymin,ymax=bounds
    W=1000.;H=float(lay.get('height',800));paper=float(lay.get('width_mm',90));font=12*W*25.4/(paper*72)
    sx=(W-180)/(xmax-xmin);sy=(H-180)/(ymax-ymin)
    if lay.get('equal_scale',True):sx=sy=min(sx,sy)
    ox=(W-(xmax+xmin)*sx)/2;oy=(H+(ymax+ymin)*sy)/2
    T=lambda p:(round(ox+p[0]*sx,6),round(oy-p[1]*sy,6))
    root=ET.Element('{'+NS+'}svg',{'width':fmt(W),'height':fmt(H),'viewBox':f'0 0 {fmt(W)} {fmt(H)}','data-paper-width-mm':str(paper)})
    def el(t,**a):return ET.SubElement(root,'{'+NS+'}'+t,{k.replace('_','-'):str(v) for k,v in a.items()})
    el('rect',id='background',x='0',y='0',width=fmt(W),height=fmt(H),fill='white')
    obstacles=[];paths={};labels=[]
    def path(id,pts,dash=None):
        a={'id':id,'d':'M '+' L '.join(fmt(x)+' '+fmt(y) for x,y in pts),'fill':'none','stroke':'#111111','stroke_width':'2.4','stroke_linejoin':'round','stroke_linecap':'round'}
        if dash:a['stroke_dasharray']='10 8'
        el('path',**a);obstacles.extend(zip(pts,pts[1:]));paths[id]=pts
    ax=[T((xmin,0)),T((xmax,0))];ay=[T((0,ymin)),T((0,ymax))]
    path('axis-x',ax);path('axis-y',ay)
    for id,pts in [('arrow-x',[(ax[1][0]-12,ax[1][1]-6),ax[1],(ax[1][0]-12,ax[1][1]+6)]),('arrow-y',[(ay[1][0]-6,ay[1][1]+12),ay[1],(ay[1][0]+6,ay[1][1]+12)])]:path(id,pts)
    # The exact same serialized key point is inserted into every required curve.
    pixel_points={n:T(p) for n,p in model['points'].items()}
    curve_info={}
    for ci,(name,obj) in enumerate(model['curves'].items()):
        if not obj['visible']:continue
        c=obj['coefficients'];parts=[]
        for j,(a,b) in enumerate(intervals(c,obj['domain'],bounds)):
            step=math.sqrt(4*(.025*W/paper)/(abs(c[0])*sy)) if c[0] else b-a
            count=max(1,math.ceil((b-a)/step))
            need(count<=20000,'E_COMPLEXITY','too many curve nodes')
            xx=[a+(b-a)*i/count for i in range(count+1)]
            for n,p in model['points'].items():
                if name in model['contract']['points'][n].get('on',[]) and a-1e-10<=p[0]<=b+1e-10:xx.append(p[0])
            xx=sorted(set(xx));pp=[T((x,value(c,x))) for x in xx]
            # Mathematical residuals were checked already; share the literal pair for critical nodes.
            for i,x in enumerate(xx):
                for n,p in model['points'].items():
                    if name in model['contract']['points'][n].get('on',[]) and x==p[0]:pp[i]=pixel_points[n]
            ident=f'curve-{name}-{j}';path(ident,pp);parts.append(ident)
        need(parts,'E_VISIBILITY','no visible part of '+name);curve_info[name]=parts
    for i,(a,b) in enumerate(model['segments']):path(f'segment-{a}-{b}',[pixel_points[a],pixel_points[b]])
    # Common geometric positions receive one visible marker and a combined label.
    groups={}
    for n,p in pixel_points.items():
        found=next((k for k in groups if math.dist(k,p)<1e-5),None)
        groups.setdefault(p if found is None else found,[]).append(n)
    op=T((0,0));found=next((k for k in groups if math.dist(k,op)<1e-5),None)
    if found is None:labels.append(('origin','O',op))
    elif 'O' not in groups[found]:groups[found].append('O')
    for p,names in groups.items():
        # Each point identity still has an explicit circle for final-file incidence validation.
        for n in names:
            if n in model['points']:el('circle',id='point-'+n,cx=fmt(p[0]),cy=fmt(p[1]),r='4.0',fill='#111111')
        disp=[{'V1':'V₁','V2':'V₂'}.get(n,n) for n in names]
        text=disp[0] if len(disp)==1 else disp[0]+'('+','.join(disp[1:])+')'
        labels.append(('|'.join(names),text,p))
    for cn,obj in model['curves'].items():
        dom=obj['domain']
        if not dom or not obj['visible']:continue
        for side in ['left','right']:
            x=dom['min' if side=='left' else 'max']
            if x is None:continue
            p=T((x,value(obj['coefficients'],x)));closed=dom.get(side+'_closed',True)
            el('circle',id='endpoint-'+cn+'-'+side,cx=fmt(p[0]),cy=fmt(p[1]),r='6',fill='#111111' if closed else 'white',stroke='#111111',stroke_width='2.4')
    # All arbitrary labels are excluded: this list comes from point IDs and trusted curve labels.
    for cn,obj in model['curves'].items():
        if not obj['visible'] or not obj['label']:continue
        pp=[p for name in curve_info[cn] for p in paths[name]]
        choices=[pp[int((len(pp)-1)*r)] for r in [.72,.28,.6,.4,.85,.15]]
        labels.append(('curve-'+cn,obj['label'],choices))
    labels += [('axis-label-x','x',ax[1]),('axis-label-y','y',ay[1])]
    occupied=[];placement=[];overrides=lay.get('label_offsets',{})
    need(isinstance(overrides,dict),'E_SCHEMA','label_offsets must be an object')
    allowedkeys={v[0] for v in labels};need(set(overrides)<=allowedkeys,'E_LABEL','unknown label override identity')
    # Fit the full text envelope, not only a baseline anchor.
    for ident,text,anchor in sorted(labels,key=lambda z:(-len(z[1]),z[0])):
        anchors=anchor if isinstance(anchor,list) else [anchor]
        tw=max(.7*font,len(text)*.70*font)+10;th=font*1.15
        candidates=[]
        for p in anchors:
            if ident in overrides:
                delta=overrides[ident];need(len(delta)==2,'E_LABEL','offset needs dx,dy');candidates.append((p[0]+float(delta[0]),p[1]+float(delta[1]),p))
            else:
                for radius in [font*.9,font*1.25,font*1.65,font*2.1,font*2.7,font*3.2]:
                    for a in [-45,-135,45,135,-90,90,0,180,-25,-155,25,155,-65,-115,65,115]:
                        r=math.radians(a);candidates.append((p[0]+radius*math.cos(r),p[1]+radius*math.sin(r),p))
        chosen=None
        for x,y,p in candidates:
            box=(x-tw/2,y-th/2,x+tw/2,y+th/2);safe=(box[0]-4,box[1]-4,box[2]+4,box[3]+4)
            if box[0]<8 or box[1]<8 or box[2]>W-8 or box[3]>H-8:continue
            if any(overlaps(safe,b) for b in occupied):continue
            if any(crosses(a,b,safe) for a,b in obstacles):continue
            if any(inside(q,safe) for q in pixel_points.values()):continue
            chosen=(x,y,p,box);break
        need(chosen is not None,'E_LABEL_COLLISION','cannot place '+text+' without collision; change viewport or generic point')
        x,y,p,box=chosen;occupied.append(box)
        el('text',id='label-'+ident.replace('|','_'),x=fmt(x),y=fmt(y+font*.33),text_anchor='middle',font_family='Times New Roman',font_size=fmt(font),font_style='italic',fill='#111111').text=text
        placement.append({'id':ident,'text':text,'anchor':p,'center':[x,y],'box':box})
    scene={'width':W,'height':H,'paper_width_mm':paper,'font_pt':12,'transform':{'ox':ox,'oy':oy,'sx':sx,'sy':sy},'pixel_points':pixel_points,'curve_paths':curve_info,'labels':placement,'paths':paths}
    return ET.tostring(root,encoding='unicode'),scene

def verify_svg(svg,model,scene):
    root=ET.fromstring(svg);allowed={'svg','rect','path','circle','text'}
    forbidden={'transform','clip-path','mask','filter','style','display','opacity','visibility','href'}
    elements={}
    for e in root.iter():
        need(e.tag.split('}')[-1] in allowed,'E_SVG_STRUCTURE','unsupported SVG element')
        need(not(set(e.attrib)&forbidden),'E_SVG_STRUCTURE','unsupported effective rendering attribute')
        if 'id' in e.attrib:
            need(e.attrib['id'] not in elements,'E_SVG_STRUCTURE','duplicate ID');elements[e.attrib['id']]=e
    t=scene['transform'];factor=scene['paper_width_mm']/scene['width'];tol=.05
    # Parse serialized geometry rather than trusting metadata coordinates.
    def parsepath(e):
        import re
        d=e.attrib['d'];need(set(re.findall('[A-Za-z]',d))<={'M','L'},'E_SVG_STRUCTURE','unsupported path commands')
        n=list(map(float,re.findall(r'-?\d+(?:\.\d+)?',d)));return list(zip(n[::2],n[1::2]))
    actualpaths={id:parsepath(e) for id,e in elements.items() if e.tag.endswith('path')}
    checks=[]
    for n,xy in model['points'].items():
        need('point-'+n in elements,'E_FINAL_POINT','missing marker '+n)
        e=elements['point-'+n];p=(float(e.attrib['cx']),float(e.attrib['cy']))
        expected=(round(t['ox']+xy[0]*t['sx'],6),round(t['oy']-xy[1]*t['sy'],6))
        need(p==expected,'E_FINAL_POINT','marker moved '+n)
        need(e.attrib.get('fill')=='#111111','E_MARKER','existing point must be solid')
        for cn in model['contract']['points'][n].get('on',[]):
            if not model['curves'][cn]['visible']:continue
            verts=[p for key in scene['curve_paths'][cn] for p in actualpaths.get(key,[])]
            need(p in verts,'E_FINAL_INCIDENCE',n+' is not a serialized vertex of '+cn)
        checks.append({'point':n,'position':p,'exact_node':True})
    maxerror=0
    for cn,pathids in scene['curve_paths'].items():
        c=model['curves'][cn]['coefficients']
        for id in pathids:
            need(id in actualpaths,'E_FINAL_CURVE','missing path')
            pp=actualpaths[id]
            for a,b in zip(pp,pp[1:]):
                for w in [0,.5,1]:
                    X=a[0]+(b[0]-a[0])*w;Y=a[1]+(b[1]-a[1])*w;x=(X-t['ox'])/t['sx']
                    error=abs(Y-(t['oy']-value(c,x)*t['sy']))*factor;maxerror=max(maxerror,error)
                    need(error<=.10,'E_FINAL_CURVE','curve no longer matches equation')
    for cn,obj in model['curves'].items():
        if not obj['visible'] or not obj['domain']:continue
        for side in ['left','right']:
            x=obj['domain']['min' if side=='left' else 'max']
            if x is None:continue
            key='endpoint-'+cn+'-'+side;need(key in elements,'E_ENDPOINT','missing domain endpoint')
            fill='#111111' if obj['domain'].get(side+'_closed',True) else 'white'
            need(elements[key].attrib.get('fill')==fill,'E_ENDPOINT','wrong inclusion marker')
    # A complete template comparison closes unhandled attribute/label/axis/overlay mutations.
    rebuilt,_=render(model)
    need(ET.tostring(root)==ET.tostring(ET.fromstring(rebuilt)),'E_FINAL_TAMPER','final SVG differs from controlled reconstruction')
    return {'status':'PASS','exact_key_nodes':checks,'max_curve_error_mm':maxerror,'supported_structure':True}
