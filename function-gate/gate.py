"""Fail-closed batch build. Only accepted runs receive a delivery manifest."""
import argparse,datetime,hashlib,json,os,subprocess,sys,uuid
from pathlib import Path
from math_model import build_model,GateError,need
from svg_engine import render,verify_svg

HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,data):Path(p).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def engine_hashes():return {n:sha(HERE/n) for n in ['math_model.py','svg_engine.py','gate.py','render_check.cjs']}

def build(args):
    specs=json.loads(Path(args.spec).read_text(encoding='utf-8-sig'))
    need(isinstance(specs,list),'E_SCHEMA','batch input must be a list of diagram specifications')
    contracts={p.stem:json.loads(p.read_text(encoding='utf-8')) for p in Path(args.contracts).glob('*.json')}
    need(len(specs)==len(contracts) and {s.get('id') for s in specs}==set(contracts),'E_BATCH','one candidate per contracted question is required')
    out=Path(args.out).resolve();out.mkdir(parents=True,exist_ok=True)
    run=out/('run-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:6]);run.mkdir()
    write(run/'specs.json',specs);write(run/'contracts.json',contracts)
    records=[];env=os.environ.copy()
    if args.node_modules:env['NODE_PATH']=args.node_modules
    for spec in specs:
        key=spec['id'];record={'id':key,'status':'REJECTED'}
        try:
            model=build_model(spec,contracts[key]);svg,scene=render(model)
            (run/(key+'.svg')).write_text(svg,encoding='utf-8')
            write(run/(key+'.scene.json'),scene)
            mathcheck=verify_svg(svg,model,scene);write(run/(key+'.geometry-check.json'),mathcheck)
            proc=subprocess.run([args.node,str(HERE/'render_check.cjs'),str(run/(key+'.svg')),str(run/(key+'.png')),str(run/(key+'.raster-check.json'))],capture_output=True,text=True,encoding='utf-8',env=env)
            need(proc.returncode==0,'E_RASTER' if proc.returncode==2 else 'E_RENDER',proc.stderr.strip() or 'rendered text overlaps geometry or other labels')
            record.update(status='PASS',svg=key+'.svg',png=key+'.png',svg_sha256=sha(run/(key+'.svg')),png_sha256=sha(run/(key+'.png')),max_curve_error_mm=mathcheck['max_curve_error_mm'])
        except (GateError,KeyError,TypeError,ValueError,IndexError,OSError) as e:
            record.update(code=getattr(e,'code','E_INPUT_OR_RUNTIME'),message=str(e))
        records.append(record)
    passed=all(r['status']=='PASS' for r in records)
    receipt={'status':'ACCEPTED' if passed else 'REJECTED','run':str(run),'records':records,'engine_sha256':engine_hashes(),'spec_sha256':sha(run/'specs.json'),'contract_sha256':sha(run/'contracts.json')}
    write(run/'gate-report.json',receipt);write(out/'latest.json',receipt)
    with (out/'attempts.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(receipt,ensure_ascii=False)+'\n')
    if passed:write(run/'delivery.json',receipt)
    print(json.dumps(receipt,ensure_ascii=False,indent=2))
    return 0 if passed else 2

def verify(args):
    run=Path(args.run);receipt=json.loads((run/'delivery.json').read_text(encoding='utf-8'))
    need(receipt['status']=='ACCEPTED','E_RECEIPT','not an accepted delivery')
    need(receipt['engine_sha256']==engine_hashes(),'E_ENGINE_DRIFT','engine differs from accepted version')
    need(receipt['spec_sha256']==sha(run/'specs.json') and receipt['contract_sha256']==sha(run/'contracts.json'),'E_SOURCE_DRIFT','specification or contract changed')
    specs=json.loads((run/'specs.json').read_text(encoding='utf-8'));contracts=json.loads((run/'contracts.json').read_text(encoding='utf-8'))
    for spec,r in zip(specs,receipt['records']):
        need(r['id']==spec['id'],'E_RECEIPT','identity mismatch')
        model=build_model(spec,contracts[spec['id']]);_,scene=render(model)
        verify_svg((run/r['svg']).read_text(encoding='utf-8'),model,scene)
        need(sha(run/r['svg'])==r['svg_sha256'] and sha(run/r['png'])==r['png_sha256'],'E_ARTIFACT_DRIFT','accepted image was changed')
    print('VERIFIED: accepted geometry, restricted structure and artifact hashes unchanged')
    return 0

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
    b=sub.add_parser('build');b.add_argument('--spec',required=True);b.add_argument('--contracts',required=True);b.add_argument('--out',required=True);b.add_argument('--node',default='node');b.add_argument('--node-modules')
    v=sub.add_parser('verify');v.add_argument('--run',required=True)
    args=p.parse_args()
    try:return build(args) if args.cmd=='build' else verify(args)
    except (GateError,ValueError,KeyError,OSError) as e:print(str(e),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
