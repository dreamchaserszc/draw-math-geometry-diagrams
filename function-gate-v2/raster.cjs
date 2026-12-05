const fs=require('fs'),sharp=require('sharp');
(async()=>{
const [source,png,report]=process.argv.slice(2),svg=fs.readFileSync(source,'utf8');
await sharp(Buffer.from(svg)).png().toFile(png);
const tags=[...svg.matchAll(/<text\b[^>]*>[\s\S]*?<\/text>/g)].map(x=>x[0]);
const base=svg.replace(/<text\b[^>]*>[\s\S]*?<\/text>/g,'');
const blank=svg.replace(/<(path|circle|rect)\b[^>]*\/>/g,'').replace(/<text\b[^>]*>[\s\S]*?<\/text>/g,'');
async function mask(s){const {data,info}=await sharp(Buffer.from(s)).flatten({background:'white'}).removeAlpha().raw().toBuffer({resolveWithObject:true});const out=new Uint8Array(info.width*info.height);for(let i=0;i<out.length;i++)out[i]=(data[i*3]<180||data[i*3+1]<180||data[i*3+2]<180)?1:0;return out;}
const geometry=await mask(base),occupied=new Uint8Array(geometry.length),rows=[];
for(const t of tags){const m=await mask(blank.replace('</svg>',t+'</svg>'));let lines=0,texts=0;for(let i=0;i<m.length;i++){if(m[i]){lines+=geometry[i];texts+=occupied[i];occupied[i]=1;}}rows.push({id:/id="([^"]+)"/.exec(t)?.[1],line_overlap_pixels:lines,text_overlap_pixels:texts});}
const ok=rows.every(x=>x.line_overlap_pixels===0&&x.text_overlap_pixels===0);fs.writeFileSync(report,JSON.stringify({status:ok?'PASS':'REJECTED',labels:rows},null,2));
if(!ok){console.error(JSON.stringify(rows.filter(x=>x.line_overlap_pixels||x.text_overlap_pixels)));process.exitCode=2;}
})().catch(e=>{console.error(e);process.exitCode=3;});
