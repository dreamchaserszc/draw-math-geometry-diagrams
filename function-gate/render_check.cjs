// The SVG producer is restricted; no external images, transforms, CSS or scripts are accepted.
const fs=require('fs'),sharp=require('sharp');
const [svgFile,pngFile,reportFile]=process.argv.slice(2);
async function mask(s){
 const {data,info}=await sharp(Buffer.from(s)).flatten({background:'white'}).removeAlpha().raw().toBuffer({resolveWithObject:true});
 const m=new Uint8Array(info.width*info.height);
 for(let i=0;i<m.length;i++){const j=i*info.channels;if(Math.min(data[j],data[j+1],data[j+2])<120)m[i]=1;}
 return m;
}
(async()=>{
 const svg=fs.readFileSync(svgFile,'utf8');
 const texts=[...svg.matchAll(/<text\b[^>]*>[\s\S]*?<\/text>/g)].map(m=>m[0]);
 const geometry=svg.replace(/<text\b[^>]*>[\s\S]*?<\/text>/g,'');
 const g=await mask(geometry),open=svg.match(/^<svg\b[^>]*>/)[0],labels=[];
 for(const t of texts){
  const m=await mask(open+'<rect width="100%" height="100%" fill="white"/>'+t+'</svg>');
  let overlap=0;for(let i=0;i<m.length;i++)if(m[i]&&g[i])overlap++;
  labels.push({id:t.match(/id="([^"]+)"/)[1],text:t.replace(/<[^>]+>/g,''),line_overlap_pixels:overlap,mask:m});
 }
 const pairs=[];
 for(let i=0;i<labels.length;i++)for(let j=i+1;j<labels.length;j++){
  let count=0;for(let k=0;k<g.length;k++)if(labels[i].mask[k]&&labels[j].mask[k])count++;
  if(count)pairs.push({a:labels[i].id,b:labels[j].id,pixels:count});
 }
 await sharp(Buffer.from(svg)).png().toFile(pngFile);
 const pass=labels.every(l=>l.line_overlap_pixels===0)&&pairs.length===0;
 const report={status:pass?'PASS':'REJECTED',kind:'rendered_dark_pixel_overlap',labels:labels.map(({mask,...x})=>x),text_text:pairs};
 fs.writeFileSync(reportFile,JSON.stringify(report,null,2));
 process.exitCode=pass?0:2;
})().catch(e=>{console.error(e);process.exit(3)});
