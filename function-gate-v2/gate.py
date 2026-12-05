"""v2 precision + mandatory detail batch gate. Supported: quadratic/horizontal-line diagrams."""
from pathlib import Path
import json,argparse,hashlib,datetime,uuid,subprocess,os,sys
from decimal import Decimal
from precise import build,need,GateError
from render import drawing,verify_svg
HERE=Path(__file__).resolve().parent
FILES=['precise.py','render.py','raster.cjs','gate.py']
def hashes():return {n:sha(HERE/n) for n in FILES}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def batch(args):
    specs=read(args.spec);contracts={p.stem:read(p) for p in Path(args.contracts).glob('*.json')}
    need(isinstance(specs,list) and len(specs)==len(contracts) and {s['id'] for s in specs}==set(contracts),'E_BATCH','exactly one specification per frozen contract required')
    root=Path(args.out).resolve();root.mkdir(parents=True,exist_ok=True)
    run=root/('run-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:6]);run.mkdir()
    write(run/'specs.json',specs);write(run/'contracts.json',contracts)
    rows=[];env=os.environ.copy()
    if args.node_modules:env['NODE_PATH']=args.node_modules
    for s in specs:
        key=s['id'];r={'id':key,'status':'REJECTED'}
        try:
            model=build(s,contracts[key]);raw,scene=drawing(model)
            (run/(key+'.svg')).write_text(raw,encoding='utf-8')
            check=verify_svg(raw,model);write(run/(key+'.geometry.json'),check);write(run/(key+'.math.json'),model)
            p=subprocess.run([args.node,str(HERE/'raster.cjs'),str(run/(key+'.svg')),str(run/(key+'.png')),str(run/(key+'.raster.json'))],capture_output=True,text=True,encoding='utf-8',env=env)
            need(p.returncode==0,'E_RASTER',p.stderr.strip() or 'render validation failed')
            r.update(status='PASS',zoom_required=scene['metrics']['zoom_required'],svg=key+'.svg',png=key+'.png',svg_sha256=sha(run/(key+'.svg')),png_sha256=sha(run/(key+'.png')))
        except (ValueError,KeyError,TypeError,ArithmeticError,OSError,SyntaxError) as e:r.update(code=getattr(e,'code','E_RUNTIME'),message=str(e))
        rows.append(r)
    ok=all(r['status']=='PASS' for r in rows)
    receipt={'status':'ACCEPTED' if ok else 'REJECTED','run':str(run),'records':rows,'engine_sha256':hashes(),'spec_sha256':sha(run/'specs.json'),'contract_sha256':sha(run/'contracts.json')}
    write(run/'gate-report.json',receipt);write(root/'latest.json',receipt)
    with (root/'attempts.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(receipt,ensure_ascii=False)+'\n')
    if ok:write(run/'delivery.json',receipt)
    print(json.dumps(receipt,ensure_ascii=False,indent=2));return 0 if ok else 2
def verify(args):
    run=Path(args.run);r=read(run/'delivery.json');ss=read(run/'specs.json');cc=read(run/'contracts.json')
    need(r['status']=='ACCEPTED','E_RECEIPT','not accepted')
    need(r['engine_sha256']==hashes(),'E_ENGINE','engine changed')
    need(r['spec_sha256']==sha(run/'specs.json') and r['contract_sha256']==sha(run/'contracts.json'),'E_SOURCE','inputs changed')
    need(len(r['records'])==len(ss)==len(cc) and {x['id'] for x in r['records']}==set(cc)=={s['id'] for s in ss},'E_RECEIPT','missing or duplicate receipt records')
    records={x['id']:x for x in r['records']}
    for s in ss:
        row=records[s['id']];need(row['status']=='PASS' and row['svg']==s['id']+'.svg' and row['png']==s['id']+'.png','E_RECEIPT','invalid artifact identity')
        model=build(s,cc[s['id']]);verify_svg((run/row['svg']).read_text(encoding='utf-8'),model)
        need(sha(run/row['svg'])==row['svg_sha256'] and sha(run/row['png'])==row['png_sha256'],'E_ARTIFACT','artifact changed')
    print('VERIFIED: all diagrams, mandatory detail panels, exact inputs and artifact hashes');return 0
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
    b=sub.add_parser('build');b.add_argument('--spec',required=True);b.add_argument('--contracts',required=True);b.add_argument('--out',required=True);b.add_argument('--node',default='node');b.add_argument('--node-modules')
    v=sub.add_parser('verify');v.add_argument('--run',required=True)
    args=p.parse_args()
    try:return batch(args) if args.action=='build' else verify(args)
    except (ValueError,KeyError,TypeError,ArithmeticError,OSError,SyntaxError) as e:print(str(e),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
