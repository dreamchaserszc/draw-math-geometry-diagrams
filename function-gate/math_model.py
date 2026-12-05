"""Restricted quadratic/linear diagram model. No eval, arbitrary code or SVG input."""
import math

class GateError(ValueError):
    def __init__(self,code,message):
        self.code=code; super().__init__(f'{code}: {message}')

def need(ok,code,msg):
    if not ok: raise GateError(code,msg)

def number(x):
    need(type(x) in (int,float) and math.isfinite(x),'E_NUMBER','finite numeric value required')
    return float(x)

def keys(obj,allowed):
    need(isinstance(obj,dict),'E_SCHEMA','object required')
    need(not(set(obj)-set(allowed)),'E_SCHEMA',f'unsupported fields: {set(obj)-set(allowed)}')

def value(c,x):return (c[0]*x+c[1])*x+c[2]

def roots(c):
    a,b,d=c
    if abs(a)<1e-12:
        need(abs(b)>1e-12,'E_INTERSECTION','coincident or parallel functions have no unique finite root set')
        return [-d/b]
    disc=b*b-4*a*d
    need(disc>=-1e-10,'E_INTERSECTION','no real intersection')
    if abs(disc)<1e-10:return [-b/(2*a)]
    q=-.5*(b+math.copysign(math.sqrt(disc),b))
    return sorted([q/a,d/q])

def fit(points):
    need(len(points)==3,'E_SCHEMA','three points needed to determine quadratic')
    rows=[[number(p[0])**2,number(p[0]),1.,number(p[1])] for p in points]
    for k in range(3):
        j=max(range(k,3),key=lambda i:abs(rows[i][k])); rows[k],rows[j]=rows[j],rows[k]
        need(abs(rows[k][k])>1e-12,'E_CURVE','points do not determine a unique quadratic')
        pivot=rows[k][k];rows[k]=[x/pivot for x in rows[k]]
        for i in range(3):
            if i!=k:
                q=rows[i][k];rows[i]=[x-q*y for x,y in zip(rows[i],rows[k])]
    return [rows[i][3] for i in range(3)]

def in_domain(x,domain,endpoint=False):
    if domain is None:return True
    lo,hi=domain['min'],domain['max'];lc=domain.get('left_closed',True);rc=domain.get('right_closed',True)
    lower=lo is None or (x>=lo-1e-9 if lc or endpoint else x>lo+1e-9)
    upper=hi is None or (x<=hi+1e-9 if rc or endpoint else x<hi-1e-9)
    return lower and upper

def build_model(spec,contract):
    keys(spec,['id','curves','points','segments','layout'])
    need(spec.get('id')==contract['id'],'E_ID','question identity mismatch')
    need(set(spec.get('curves',{}))==set(contract['curves']),'E_CURVE_SET','required curve identities changed')
    curves={}
    for name,obj in spec['curves'].items():
        keys(obj,['coefficients','through','domain'])
        need(('coefficients' in obj)^('through' in obj),'E_SCHEMA','choose coefficients or through')
        c=list(map(number,obj['coefficients'])) if 'coefficients' in obj else fit(obj['through'])
        need(len(c)==3,'E_SCHEMA','coefficients [a,b,c] required')
        rule=contract['curves'][name]
        if 'coefficients' in rule:need(all(abs(a-b)<1e-9 for a,b in zip(c,rule['coefficients'])),'E_FORMULA',name+' differs from original question')
        for x,y in rule.get('through',[]):need(abs(value(c,x)-y)<1e-8,'E_FORMULA',name+' violates given point')
        domain=obj.get('domain')
        if domain is not None:
            keys(domain,['min','max','left_closed','right_closed'])
            for side in ['min','max']:
                if domain.get(side) is not None:number(domain[side])
            need(domain.get('min') is None or domain.get('max') is None or domain['min']<domain['max'],'E_DOMAIN','invalid interval')
        need(domain==rule.get('domain'),'E_DOMAIN',name+' domain/inclusion differs from original question')
        curves[name]={'coefficients':c,'domain':domain,'visible':rule.get('visible',True),'label':rule.get('label')}
    need(set(spec.get('points',{}))==set(contract['points']),'E_POINT_SET','missing or extra point identities')
    pts={}; pending=dict(spec['points'])
    for _ in range(len(pending)+1):
        changed=False
        for name,p in list(pending.items()):
            keys(p,['kind','xy','curve','x','assert_y','curves','branch','exclude','of','onto'])
            kind=p.get('kind');xy=None
            fields={'fixed':['kind','xy'],'on_curve':['kind','curve','x','assert_y'],'intersection':['kind','curves','branch','exclude'],'vertex':['kind','curve'],'projection':['kind','of','onto'],'mirror':['kind','of','curve']}
            need(kind in fields,'E_SCHEMA','unknown point constructor');keys(p,fields[kind])
            if kind=='fixed':
                need(len(p.get('xy',[]))==2,'E_SCHEMA','fixed point requires xy')
                xy=tuple(map(number,p['xy']))
            elif kind=='on_curve':
                need(p.get('curve') in curves,'E_SCHEMA','unknown curve')
                x=number(p['x']);xy=(x,value(curves[p['curve']]['coefficients'],x))
                if 'assert_y' in p:need(abs(number(p['assert_y'])-xy[1])<1e-8,'E_POINT_ASSERT',f'{name}: supplied y={p["assert_y"]}; computed y={xy[1]}')
            elif kind=='intersection':
                need(len(p.get('curves',[]))==2 and all(n in curves for n in p['curves']),'E_SCHEMA','two known curves needed')
                if any(n not in pts for n in p.get('exclude',[])):continue
                f,g=[curves[n] for n in p['curves']]
                rr=roots([a-b for a,b in zip(f['coefficients'],g['coefficients'])])
                cand=[(x,value(f['coefficients'],x)) for x in rr if in_domain(x,f['domain']) and in_domain(x,g['domain'])]
                cand=[v for v in cand if not any(math.dist(v,pts[n])<1e-8 for n in p.get('exclude',[]))]
                need(cand,'E_INTERSECTION',name+' has no allowed intersection')
                branch=p.get('branch','unique')
                need(branch in ['unique','left','right'],'E_SCHEMA','unknown intersection branch')
                if branch=='unique':need(len(cand)==1,'E_BRANCH','choose left/right or exclude a point')
                xy=cand[-1] if branch=='right' else cand[0]
            elif kind=='vertex':
                need(p.get('curve') in curves,'E_SCHEMA','unknown curve')
                c=curves[p['curve']]['coefficients'];need(abs(c[0])>1e-12,'E_CURVE','line has no vertex');x=-c[1]/(2*c[0]);xy=(x,value(c,x))
            elif kind=='projection':
                if p.get('of') not in pts:continue
                x=pts[p['of']][0];onto=p.get('onto')
                need(onto=='x_axis' or onto in curves,'E_SCHEMA','projection target not known')
                xy=(x,0 if onto=='x_axis' else value(curves[onto]['coefficients'],x))
            elif kind=='mirror':
                if p.get('of') not in pts:continue
                need(p.get('curve') in curves,'E_SCHEMA','unknown curve');c=curves[p['curve']]['coefficients'];need(abs(c[0])>1e-12,'E_CURVE','mirror needs quadratic')
                x=-c[1]/c[0]-pts[p['of']][0];xy=(x,value(c,x))
            else:raise GateError('E_SCHEMA','unsupported point constructor '+str(kind))
            pts[name]=xy;del pending[name];changed=True
        if not pending:break
        need(changed,'E_DEPENDENCY','cyclic or unknown point references')
    for name,rule in contract['points'].items():
        xy=pts[name]
        if 'xy' in rule:need(math.dist(xy,rule['xy'])<1e-8,'E_FIXED_POINT',name+' differs from given point')
        for cn in rule.get('on',[]):
            c=curves[cn];res=abs(xy[1]-value(c['coefficients'],xy[0]))
            need(res<1e-8*max(1,abs(xy[1])),'E_INCIDENCE',f'{name} not on {cn}: residual={res:g}')
            need(in_domain(xy[0],c['domain']),'E_DOMAIN',name+' lies outside mathematical domain')
        if rule.get('derived'):need(spec['points'][name]['kind']!='fixed','E_DERIVED_REQUIRED',name+' must be computed from its defining object')
        if 'vertex_of' in rule:
            c=curves[rule['vertex_of']]['coefficients'];vx=-c[1]/(2*c[0])
            need(abs(xy[0]-vx)<1e-8 and abs(xy[1]-value(c,vx))<1e-8,'E_VERTEX',name+' is not the required vertex')
        for axis,lo,hi in rule.get('open_ranges',[]):need(lo<xy[axis]<hi,'E_BRANCH',name+' outside required open range')
    # All relations here come from the frozen question contract, never from the candidate.
    for rel in contract.get('relations',[]):
        k,*names=rel; vv=[pts[n] for n in names if isinstance(n,str) and n in pts]
        if k=='left':ok=vv[0][0]<vv[1][0]-1e-9
        elif k=='different':ok=math.dist(*vv)>1e-8
        elif k=='same':ok=math.dist(*vv)<1e-8
        elif k=='vertical':ok=abs(vv[0][0]-vv[1][0])<1e-8
        elif k=='horizontal':ok=abs(vv[0][1]-vv[1][1])<1e-8
        elif k=='on_axis':ok=abs(vv[0][1])<1e-8
        elif k=='segment':
            p,a,b=vv;ok=abs((p[0]-a[0])*(b[1]-a[1])-(p[1]-a[1])*(b[0]-a[0]))<1e-8 and sum((p[i]-a[i])*(p[i]-b[i]) for i in (0,1))<=1e-8
        elif k=='not_vertical_length':ok=abs(abs(vv[0][1]-vv[1][1])-float(names[-1]))>1e-7
        elif k=='not_optimal_rectangle':
            p,q=pts[names[0]],pts[names[1]];a=curves[names[2]]['coefficients'][0]
            need(a<0,'E_CONTRACT','rectangle optimum rule needs concave quadratic')
            ok=abs((q[0]-p[0])/2+1/a)>1e-7
        else:raise GateError('E_CONTRACT','unknown relation '+k)
        need(ok,'E_RELATION','violated '+str(rel))
    segments=spec.get('segments',[])
    need(all(isinstance(s,list) and len(s)==2 and all(n in pts for n in s) for s in segments),'E_SCHEMA','segment references must name points')
    canon=lambda ss:{tuple(sorted(s)) for s in ss}
    need(canon(segments)==canon(contract.get('segments',[])) and len(canon(segments))==len(segments),'E_SEGMENT_SET','missing, duplicate or unauthorized segment')
    layout=spec.get('layout',{});keys(layout,['bounds','width_mm','height','equal_scale','label_offsets'])
    bounds=list(map(number,layout.get('bounds',[])));need(len(bounds)==4,'E_LAYOUT','bounds [xmin,xmax,ymin,ymax] needed')
    xmin,xmax,ymin,ymax=bounds;need(xmin<0<xmax and ymin<0<ymax,'E_AXES','viewport must contain both sides of origin')
    width=number(layout.get('width_mm',90));need(70<=width<=90,'E_LAYOUT','paper width must be 70..90 mm')
    height=number(layout.get('height',800));need(600<=height<=1200,'E_LAYOUT','canvas height must be 600..1200')
    if contract.get('equal_scale'):need(layout.get('equal_scale',True),'E_SCALE','question requires equal axis scales')
    for name,(x,y) in pts.items():need(xmin<x<xmax and ymin<y<ymax,'E_VISIBILITY',name+' outside viewport or on unsafe boundary')
    for cn,c in curves.items():
        if c['domain'] and c['visible']:
            for x in [c['domain']['min'],c['domain']['max']]:
                if x is not None:need(xmin<x<xmax and ymin<value(c['coefficients'],x)<ymax,'E_VISIBILITY','finite domain endpoint must be inside viewport')
    return {'id':spec['id'],'curves':curves,'points':pts,'segments':segments,'layout':layout,'contract':contract}
