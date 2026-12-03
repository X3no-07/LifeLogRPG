import fs from 'node:fs';
import path from 'node:path';
import sharp from 'sharp';
import {DIRS} from './dist/config.js';
import {makeProjection} from './dist/projection.js';
import {binRect} from './dist/render/bin.js';
import {ChunkRenderer} from './dist/render/chunk.js';
import {toRgba,writePng} from './dist/render/encode.js';
import {loadScene} from './dist/render/scene.js';
const [out, routePath] = process.argv.slice(2);
const {scene}=loadScene(DIRS.scene);
const old=JSON.parse(fs.readFileSync(routePath,'utf8'));
const raw=old.waypoints.map(z=>makeProjection(scene.geo).toMap(z.lon,z.lat));
const bounds=i=>[Math.min(...raw.map(p=>p[i])),Math.max(...raw.map(p=>p[i]))];
const [xmin,xmax]=bounds(0), [ymin,ymax]=bounds(1);
const oldRect={x0:Math.round((xmin+xmax-1440)/2),y0:Math.round((ymin+ymax-880)/2-14),w:1440,h:880};
const rect={x0:oldRect.x0-1050,y0:oldRect.y0-550,w:3540,h:1980};
const ren=new ChunkRenderer(scene);
const rgba=toRgba(ren.render(binRect(scene,rect))); if (!rgba) throw Error('no render');
const front=new Uint8Array(rgba);
for(let y=0;y<rect.h;y++)for(let x=0;x<rect.w;x++){
 const i=(rect.y0+y-ren.sy0)*ren.SW+rect.x0+x-ren.sx0;
 if(ren.obj[i]<=0 || ren.hb[i]<3) front[(y*rect.w+x)*4+3]=0;
}
await writePng(path.join(out,'ground.png'),rgba,rect.w,rect.h);
await sharp(front,{raw:{width:rect.w,height:rect.h,channels:4}}).png().toFile(path.join(out,'front.png'));
fs.writeFileSync(path.join(out,'atlas.json'),JSON.stringify({geo:scene.geo,rect,oldRect},null,2)+'\n');
console.log({rect,oldRect,geo:scene.geo});
