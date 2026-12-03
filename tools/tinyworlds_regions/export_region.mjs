/** Adapter: render the projected route's view using the original Tinyworlds rasterizer. */
import fs from "node:fs";
import path from "node:path";
import sharp from "sharp";
import {DIRS, CITY, OVERTURE_RELEASE} from "./dist/config.js";
import {makeProjection} from "./dist/projection.js";
import {binRect} from "./dist/render/bin.js";
import {ChunkRenderer} from "./dist/render/chunk.js";
import {toRgba,writePng} from "./dist/render/encode.js";
import {loadScene} from "./dist/render/scene.js";

const [jobPath,routePath,target] = process.argv.slice(2);
if (!jobPath || !routePath || !target) throw new Error("usage: export_region JOB.json ROUTE.json DEST");
const {id} = JSON.parse(fs.readFileSync(jobPath,"utf8"));
if (id!==CITY.id) throw new Error("Job and active region do not match");
const route=JSON.parse(fs.readFileSync(routePath,"utf8"));
const {scene}=loadScene(DIRS.scene);
const proj=makeProjection(scene.geo);
const raw=route.waypoints.map(x=>proj.toMap(x.lon,x.lat));
const limits=i=>[Math.min(...raw.map(p=>p[i])),Math.max(...raw.map(p=>p[i]))];
const [xmin,xmax]=limits(0), [ymin,ymax]=limits(1);
const w=1440,h=880;
const x0=Math.round((xmin+xmax-w)/2), y0=Math.round((ymin+ymax-h)/2-14);
if(raw.some(([x,y])=>x-x0<90 || x-x0>w-90 || y-y0<70 || y-y0>h-85)) {
    throw new Error("Route is too long for one original-art view; split it into local stages");
}
const bx=350,by=225;
const rect={x0:x0-bx,y0:y0-by,w:w+2*bx,h:h+2*by};
const ren=new ChunkRenderer(scene);
const rgba=toRgba(ren.render(binRect(scene,rect)));
if (!rgba) throw new Error("No renderable background data for this route");
const front=new Uint8Array(rgba);
for(let y=0;y<rect.h;y++)for(let x=0;x<rect.w;x++){
 const i=(rect.y0+y-ren.sy0)*ren.SW+rect.x0+x-ren.sx0;
 if (ren.obj[i]<=0 || ren.hb[i]<3) front[(y*rect.w+x)*4+3]=0;
}
fs.mkdirSync(target,{recursive:true});
await writePng(path.join(target,"ground.png"),rgba,rect.w,rect.h);
await sharp(front,{raw:{width:rect.w,height:rect.h,channels:4}}).png().toFile(path.join(target,"front.png"));
fs.writeFileSync(path.join(target,"atlas.json"),JSON.stringify({
  geo:scene.geo, rect, data_bbox:CITY.bbox, renderer:"Tinyworlds",
  revision:"0d48a72688875b9642dca48ea63405f0704e40de", overture_release:OVERTURE_RELEASE
},null,2)+"\n");
console.log("Made original-style map",id,rect,scene.meta?.counts??"");
