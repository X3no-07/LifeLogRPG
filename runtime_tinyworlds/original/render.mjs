import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {prepareScene,UPSTREAM_COMMIT} from "./scene.mjs";

export async function render(job,out,options={}){
    const work=fs.mkdtempSync(path.join(os.tmpdir(),"lifelog-upstream-"));
    try{
        const {scene,upstreamPath}=await prepareScene(job,work,options);
        const load=(rel)=>import(pathToFileURL(path.join(upstreamPath,rel)));
        const {ChunkRenderer}=await load("render/chunk.js");
        const {binRect}=await load("render/bin.js");
        const {buildPalette,TRANSPARENT}=await load("render/palette.js");
        const rect=job.rect;
        const renderer=new ChunkRenderer(scene);
        const indices=renderer.render(binRect(scene,rect));
        const colors=buildPalette().rgba;
        const ground=new Uint32Array(indices.length),front=new Uint32Array(indices.length);
        for(let y=0;y<rect.h;y++)for(let x=0;x<rect.w;x++){
            const i=y*rect.w+x,v=indices[i];
            if(v===TRANSPARENT)continue;
            ground[i]=colors[v];
            const pixel=(rect.y0+y-renderer.sy0)*renderer.SW+rect.x0+x-renderer.sx0;
            if(renderer.obj[pixel]>0&&renderer.hb[pixel]>=3)front[i]=colors[v];
        }
        const meta={geo:scene.geo,rect,buildings:scene.vol.count,ground:scene.ground.count,
                    roads:scene.lines.count,trees:scene.trees.count,upstream:UPSTREAM_COMMIT};
        fs.mkdirSync(out,{recursive:true});
        fs.writeFileSync(path.join(out,"ground.rgba"),Buffer.from(ground.buffer));
        fs.writeFileSync(path.join(out,"front.rgba"),Buffer.from(front.buffer));
        fs.writeFileSync(path.join(out,"scene.json"),JSON.stringify(meta));
        return meta;
    }finally{fs.rmSync(work,{recursive:true,force:true})}
}
if(process.argv[1] && path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
    const [file,out]=process.argv.slice(2);
    if(!file||!out)throw Error("Usage: render.mjs <job.json> <output-directory>");
    await render(JSON.parse(fs.readFileSync(file,"utf8")),out);
}
