"""Exact decimal/safe-expression input and independently converged vertex-form solver."""
import ast
from decimal import Decimal as D, localcontext

class GateError(ValueError):
    def __init__(self,code,message):
        self.code=code
        super().__init__(code+': '+message)

def need(ok,code,message):
    if not ok: raise GateError(code,message)

def expression(source):
    need(isinstance(source,str) and len(source)<300,'E_INPUT','numbers must be exact strings, not binary floats')
    def calc(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            return D(ast.get_source_segment(source,n))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            return -calc(n.operand) if isinstance(n.op,ast.USub) else calc(n.operand)
        if isinstance(n,ast.BinOp) and isinstance(n.op,(ast.Add,ast.Sub,ast.Mult,ast.Div)):
            x,y=calc(n.left),calc(n.right)
            if isinstance(n.op,ast.Add):return x+y
            if isinstance(n.op,ast.Sub):return x-y
            if isinstance(n.op,ast.Mult):return x*y
            need(y!=0,'E_INPUT','division by zero');return x/y
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='sqrt' and len(n.args)==1 and not n.keywords:
            v=calc(n.args[0]);need(v>=0,'E_INPUT','negative square root');return v.sqrt()
        raise GateError('E_INPUT','unsupported numeric expression')
    result=calc(ast.parse(source,mode='eval').body)
    need(result.is_finite() and (not result or abs(result.adjusted())<200),'E_RANGE','unsupported numerical magnitude')
    return result

def solve(contract,precision=100):
    with localcontext() as ctx:
        ctx.prec=precision
        a,h,k,d=[expression(contract[n]) for n in ['a','h','k','d']]
        need(a!=0 and d>0,'E_DEGENERATE','nonzero quadratic and positive line offset parameter required')
        level=k+a*d*d
        # Solve f(x)=level, rather than importing precomputed point coordinates.
        rad=(level-k)/a
        need(rad>0,'E_PRECISION','two distinct intersections must be resolved')
        t=rad.sqrt();points={'A':(h-t,level),'B':(h+t,level),'V':(h,k)}
        need(points['A'][0]<points['B'][0],'E_PRECISION','distinct intersections collapsed')
        for name,(x,y) in points.items():
            need(abs(y-(a*(x-h)**2+k))<=abs(a*d*d)*D('1e-60'),'E_INCIDENCE','point residual exceeds local-scale tolerance: '+name)
        return {'a':a,'h':h,'k':k,'d':d,'level':level,'points':points}

def build(spec,contract):
    need(set(contract)=={'id','title','a','h','k','d'},'E_CONTRACT','unexpected contract fields')
    need(set(spec)<={'id','a','h','k','d','paper_width_mm'},'E_SCHEMA','arbitrary coordinates, labels, SVG and disabling zoom are forbidden')
    need(spec.get('id')==contract['id'],'E_ID','identity mismatch')
    for n in ['a','h','k','d']:need(spec.get(n)==contract[n],'E_FORMULA','frozen expression changed: '+n)
    width=spec.get('paper_width_mm',270)
    need(type(width) in (int,float) and 240<=width<=270,'E_PAPER','two-panel print width must be 240..270 mm')
    lo,hi=solve(contract,100),solve(contract,160)
    with localcontext() as ctx:
        ctx.prec=160
        xs=hi['d'];ys=abs(hi['a']*hi['d']**2)
        for name,p in lo['points'].items():
            for j,scale in enumerate([xs,ys]):
                need(abs(p[j]-hi['points'][name][j])/scale<D('1e-60'),'E_PRECISION','precision escalation did not converge')
    lo.update(id=contract['id'],title=contract['title'],paper_width_mm=D(str(width)))
    return lo
