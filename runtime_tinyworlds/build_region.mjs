/** Adapt downloaded OSM vectors into original MIT Tinyworlds renderer arrays. */
import fs from "node:fs";
import path from "node:path";
import {makeGeo,makeProjection} from "./upstream/projection.js";
import {sceneFrom} from "./upstream/render/scene.js";
import {ChunkRenderer} from "./upstream/render/chunk.js";
import {binRect} from "./upstream/render/bin.js";
import {makeRelief,groundRelief} from "./relief.mjs";
import {buildPalette,TRANSPARENT} from "./upstream/render/palette.js";
import {PolySink,LineSink} from "./upstream/scene/sinks.js";
import {hashString,rand} from "./upstream/scene/hash.js";
import {chooseStyle,OHIO_RIVER} from "./upstream/scene/styles.js";

const [input,out] = process.argv.slice(2);
const job=JSON.parse(fs.readFileSync(input,"utf8"));
const showcase=job.profile==="jining-showcase";
const regional=job.profile==="regional-art";
const composed=showcase||job.framing==="jining-showcase";
// Exploration mode: a fixed origin and scale, rendered as cached district tiles
// instead of a window framed around one diary route.
const explore=job.framing==="explore";
const W=1440,H=880;
const [west,south,east,north]=job.bounds;
const lon0=(west+east)/2,lat0=(south+north)/2;
const oceans=(job.water??[]).filter(w=>w.ocean && w.area);
const reliefGrid=job.elevation&&Math.max(...job.elevation.meters)-Math.min(...job.elevation.meters)>=8 ? job.elevation : null;
const init=makeProjection(makeGeo(lon0,lat0,0,.5));
const initRelief=reliefGrid&&makeRelief(reliefGrid,init,oceans,{visual:false});
const groundPoint=(p, proj, t)=>{
  const [x,y]=proj.toMap(...p);
  return [x,y-(t?proj.rise(t.point(...p)):0)];
};
const limits=(p,i)=>[Math.min(...p.map(a=>a[i])),Math.max(...p.map(a=>a[i]))];
const routePoints=explore?[]:(job.route??[]);
const raw=routePoints.map(v=>groundPoint(v,init,initRelief));
const [ax,bx]=raw.length?limits(raw,0):[0,0];
const [ay,by]=raw.length?limits(raw,1):[0,0];
// Short strolls on small downloaded packs can use a tighter camera framing.
const coverage=Math.max(.6,(north-south)*111.195/3);
const targetZoom=composed?1.55:Math.max(1,Math.min(1.60,1/coverage));
const zoomFit=Math.min(targetZoom,1220/Math.max(1,bx-ax),675/Math.max(1,by-ay));
const geo=explore
  ? makeGeo(job.geo.lon0,job.geo.lat0,job.geo.betaDeg??0,job.geo.k)
  : makeGeo(lon0,lat0,0,.5*zoomFit);
const proj=makeProjection(geo);
const relief=reliefGrid&&makeRelief(reliefGrid,proj,oceans);
// Frame with physical elevations for repeatable side-by-side camera comparison.
const framingRelief=reliefGrid&&makeRelief(reliefGrid,proj,oceans,{visual:false});
const route=routePoints.map(p=>groundPoint(p,proj,framingRelief));
const [xx0,xx1]=route.length?limits(route,0):[0,0];
const [yy0,yy1]=route.length?limits(route,1):[0,0];
const windows=explore
  ? job.tiles.map(t=>({id:t.id,x0:t.x0,y0:t.y0,w:t.w,h:t.h}))
  : [{id:"frame",x0:Math.round((xx0+xx1-W)/2),y0:Math.round((yy0+yy1-H)/2-14),w:W,h:H}];
const rect={x0:windows[0].x0,y0:windows[0].y0,w:windows[0].w,h:windows[0].h};
if(composed&&!explore){
  // Prefer a frame full of verified scenery, while keeping both endpoints inside.
  const startX=rect.x0,startY=rect.y0;
  let best=-Infinity;
  for(let dx=-240;dx<=240;dx+=20)for(let dy=-145;dy<=160;dy+=15){
    const x0=startX+dx,y0=startY+dy;
    if(xx0<x0+118||xx1>x0+W-118||yy0<y0+120||yy1>y0+H-135)continue;
    let covered=0;
    for(let j=0;j<12;j++)for(let i=0;i<18;i++){
      const [lon,lat]=proj.toLonLat(x0+(i+.5)*W/18,y0+(j+.5)*H/12);
      if(lon>=west&&lon<=east&&lat>=south&&lat<=north) covered++;
    }
    const score=covered-.006*Math.hypot(dx,dy);
    if(score>best){best=score;rect.x0=x0;rect.y0=y0}
  }
  windows[0].x0=rect.x0;windows[0].y0=rect.y0;
}

/** Write one rendered window as raw RGBA ground and foreground planes. */
function emitWindow(win,indices,renderer,pal,base){
  const w=win.w,h=win.h;
  const ground=new Uint32Array(w*h),front=new Uint32Array(w*h);
  let visible=0;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const i=y*w+x;
    if(indices[i]===TRANSPARENT)continue;
    visible++;
    ground[i]=pal[indices[i]];
    const map=(win.y0+y-renderer.sy0)*renderer.SW+win.x0+x-renderer.sx0;
    if(renderer.obj[map]>0&&renderer.hb[map]>=3)front[i]=ground[i];
  }
  // A district tile may legitimately cover nothing; only a framed route must
  // prove it drew something.
  if(visible<2000&&!explore)throw Error("No useful Tinyworlds pixels");
  fs.writeFileSync(path.join(out,base+"ground.rgba"),Buffer.from(ground.buffer));
  fs.writeFileSync(path.join(out,base+"front.rgba"),Buffer.from(front.buffer));
  return visible;
}
const tileBase=(win)=>explore?`tile_${win.id}_`:"";

if(job.original_layers){
  await renderOriginal();
}else{
const sink=new PolySink(), vol=new PolySink(), lines=new LineSink(), groundKinds=[];
const bArrays={base:[],top:[],roofH:[],roofShape:[],wall:[],roof:[],glass:[],pattern:[],flags:[],seed:[],ridge:[],center:[],area:[]};
const pt=(p)=>proj.toMap(...p);
const terrainBases=[];
const heightCounts={osm_height:0,osm_levels:0,supplement:0,illustrative:0,default:0,mapped_parts:0};
function addPoly(holder,rings) {
  const valid=rings.filter(p=>Array.isArray(p)&&p.length>=3);
  if(!valid.length)return false;
  holder.begin();
  for(const r of valid) holder.ring(r.flatMap(pt),r.length);
  holder.end();
  return true;
}
const G={land:1,industrial:3,construction:5,crop:7,scrub:10,wetland:11,park:12,cemetery:13,
 forest:14,wood:14,lawn:15,grass:15,grassland:15,meadow:15,garden:16,sand:17,pitch:22,playground:27,
 housing:46,campus:47,shopfront:48,court:24,court_green:25,athletics:26,athletics_infield:49,
 pedestrian:28,plaza:28,parking:29,lake:30,swimming_pool:31,pier:32,path:33,rail:34,service:35,road:36,major:37,highway:38};
const oceanArraySink=new PolySink();
for(const f of oceans) addPoly(oceanArraySink,[f.nodes,...f.holes]);
const oceanArrays=oceanArraySink.arrays("sea");
const knownBox=[[west,south],[east,south],[east,north],[west,north],[west,south]];
addPoly(sink,[knownBox]);groundKinds.push(G.land);
for(const f of job.green) {
  if(addPoly(sink,[f.nodes,...(f.holes??[])])) groundKinds.push(G[f.kind]??G.park);
}
for(const f of job.surfaces??[]) {
  if(G[f.kind]!==undefined && addPoly(sink,[f.nodes,...(f.holes??[])]))
    groundKinds.push(G[f.kind]);
}
for(const f of job.water) {
  if(f.area) {if(addPoly(sink,[f.nodes,...f.holes]))groundKinds.push(G[f.kind]??G.lake);}
  else if(f.nodes.length>=2) lines.add(f.nodes.flatMap(pt),f.nodes.length,G.lake,f.width??4,0);
}
for(const pier of job.piers??[]) {
  if(pier.area) {if(addPoly(sink,[pier.nodes])) groundKinds.push(G.pier);}
  else if(pier.nodes.length>=2) lines.add(pier.nodes.flatMap(pt),pier.nodes.length,G.pier,3.5,0);
}
function street(type) {
  if(type==="rail"||type==="tram")return [G.rail,3.4];
  if(type==="motorway"||type==="trunk")return [G.highway,14];
  if(type==="primary"||type==="secondary")return [G.major,type==="primary"?17:14];
  if(type==="pedestrian")return [G.plaza,7];
  if(type==="service")return [G.service,4.5];
  if(["footway","path","cycleway","track","steps","bridleway"].includes(type))return [G.path,2.6];
  if(["construction","proposed","raceway"].includes(type))return null;
  return [G.road,10];
}
for(const f of job.roads){
  const key=f.kind.replace(/_link$/,"");
  const spec=street(key);
  if(!spec||f.nodes.length<2)continue;
  let [kind,width]=spec;
  if(f.kind.endsWith("_link"))width*=.6;
  if(f.width>2&&f.width<60)width=f.width;
  lines.add(f.nodes.flatMap(pt),f.nodes.length,kind,width,f.bridge?1:0);
}
for(const f of job.buildings) {
  const ps=f.nodes;
  if(ps.length<3)continue;
  const grid=ps.map(p=>proj.toGrid(...p));
  let area=0,cx=0,cy=0,max=0,dx=1,dy=0;
  for(let i=0;i<ps.length;i++){
    const j=(i+1)%ps.length;
    area+=grid[i][0]*grid[j][1]-grid[i][1]*grid[j][0];
    const a=pt(ps[i]),b=pt(ps[j]);cx+=a[0]/ps.length;cy+=a[1]/ps.length;
    const d=Math.hypot(b[0]-a[0],b[1]-a[1]);
    if(d>max){max=d;dx=(b[0]-a[0])/d;dy=(b[1]-a[1])/d;}
  }
  area=Math.abs(area/2);
  if(area<4)continue;
  const seed=hashString(String(f.id??ps[0].join(",")));
  const cls=f.kind&&f.kind!=="yes"?f.kind:null;
  const streetWalls=["#e6e3d9","#e6d6b4","#cbc3b3","#ddd7ca","#cdae8a","#ad5d49","#abc1a2"];
  const streetRoofs=["#64707d","#928f87","#bcc0c2","#80644f","#bc6c4e"];
  const tuned = (showcase || regional) && cls===null;
  const wallIndex=hashString(String(Math.floor(cx/91))+":"+String(Math.floor(cy/47))) % streetWalls.length;
  const h=Math.min(350,f.height || (f.floors ? 3.3*f.floors+1 : area<42 ? 3.0 : 6+rand(seed,9)*5));
  const base=Math.max(0,Math.min(h-0.5,f.base || 0));
  const style=chooseStyle({seed,area,cls,subtype:null,height:h,base,
    roofShape:f.roof_shape??null,roofHeight:f.roof_height??null,
    facadeColor:f.facade_color??(tuned?streetWalls[wallIndex]:null),
    facadeMaterial:f.facade_material??null,
    roofColor:f.roof_color??(tuned?streetRoofs[seed%streetRoofs.length]:null)},OHIO_RIVER);
  if(!addPoly(vol,[ps,...(f.holes??[])]))continue;
  heightCounts[Object.hasOwn(heightCounts,f.height_basis)?f.height_basis:"default"]++;
  if(f.part)heightCounts.mapped_parts++;
  const roofH=Math.max(0,Math.min(style.roofH??0,h-base-.5));
  const terrainBase=relief?relief.point(...proj.toLonLat(cx,cy)):0;
  terrainBases.push(proj.rise(terrainBase));
  bArrays.base.push(proj.rise(base+terrainBase));
  bArrays.top.push(proj.rise(h-roofH+terrainBase));
  bArrays.roofH.push(proj.rise(roofH));
  for(const n of ["roofShape","wall","roof","glass","pattern"]) bArrays[n].push(style[n]);
  bArrays.flags.push(0);bArrays.seed.push(seed);
  bArrays.ridge.push(dx,dy);bArrays.center.push(cx,cy);bArrays.area.push(area);
}
const trees=job.trees.flatMap(pt);
const cell=40,cols=401,rows=401,p0=-8000,q0=-8000;
const fog=new Float32Array(cols*rows);
for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
  const q=q0+(y+.5)*cell,p=p0+(x+.5)*cell;
  const [lon,lat]=proj.toLonLat(...proj.gridToMap(p,q));
  const inside=lon>=west&&lon<=east&&lat>=south&&lat<=north;
  fog[y*cols+x]=inside?0:Math.max(Math.abs(lon-Math.max(west,Math.min(east,lon)))*90000,Math.abs(lat-Math.max(south,Math.min(north,lat)))*111195)+150;
}
const b={};
for(const [key,value] of Object.entries(bArrays)){
  const type=key==="seed"?Uint32Array:["roofShape","wall","roof","glass","pattern","flags"].includes(key)?Uint8Array:Float32Array;
  b["vol."+key]=type.from(value);
}
const scene=sceneFrom({arrays:{...sink.arrays("ground"),"ground.kind":Uint8Array.from(groundKinds),...lines.arrays("lines"),
 ...vol.arrays("vol"),...b,"trees.xy":Float32Array.from(trees),"trees.kind":Uint8Array.from(job.trees.map(p=>hashString(String(p))&255)),
 "cab.start":Uint32Array.of(0),"cab.xyz":new Float32Array(),"cab.kind":new Uint8Array(),"cab.bbox":new Float32Array(),
 "fog.d":fog},meta:{geo,bounds:{minX:rect.x0,minY:rect.y0,maxX:rect.x0+W,maxY:rect.y0+H},flora:"temperate",
 fog:{p0,q0,cell,cols,rows,start:120,end:490}}});
const renderer=new ChunkRenderer(scene);
if(relief) {
  relief.rise=proj.rise;relief.lonLat=proj.toLonLat;
  relief.paint=(r,j)=>groundRelief(r,j,relief,{
    xy:oceanArrays["sea.xy"],vertStart:oceanArrays["sea.vertStart"],ringStart:oceanArrays["sea.ringStart"],
    polygons:oceans.length
  });
  relief.at=(x,y)=>Math.round(proj.rise(relief.point(...proj.toLonLat(x,y))));
  relief.buildingBase=terrainBases;
  renderer.relief=relief;
}
const pal=buildPalette().rgba;
const rendered=[];
for(const win of windows){
  const jobRect=relief?{...win,h:win.h+relief.extra}:win;
  const indices=renderer.render(binRect(scene,jobRect));
  rendered.push({id:win.id,x0:win.x0,y0:win.y0,w:win.w,h:win.h,
    visible:emitWindow(win,indices,renderer,pal,tileBase(win))});
}
fs.writeFileSync(path.join(out,"scene.json"),JSON.stringify({geo,rect,windows:rendered,buildings:scene.vol.count,height_counts:heightCounts,terrain:relief?{datum:relief.datum,min:relief.min,max:relief.max,spread:relief.spread,visual_scale:relief.scale,max_extra_m:relief.maxExtraMeters}:null,
 pipeline:"Tinyworlds ChunkRenderer / upstream 0d48a72688875b9642dca48ea63405f0704e40de"}));
}

async function renderOriginal(){
  const {prepareScene,UPSTREAM_COMMIT}=await import("./original/scene.mjs");
  const {scene,upstreamPath}=await prepareScene({
    geo,rect,bounds:job.bounds,layers:job.original_layers
  },path.join(out,"original-scene"));
  const {pathToFileURL}=await import("node:url");
  const imported=entry=>import(pathToFileURL(path.join(upstreamPath,entry)));
  // On flat land use the unmodified renderer. On relief use the same
  // registry, geometry, materials, generated vegetation and paint order,
  // with LifeLog's existing elevation-only projection changes.
  const Original=relief?ChunkRenderer:(await imported("render/chunk.js")).ChunkRenderer;
  const bin=relief?binRect:(await imported("render/bin.js")).binRect;
  const palette=relief?buildPalette:(await imported("render/palette.js")).buildPalette;
  const renderer=new Original(scene);
  if(relief){
    const coast=new PolySink();
    for(const f of oceans){
      coast.begin();
      for(const r of [f.nodes,...(f.holes??[])])coast.ring(r.flatMap(p=>proj.toMap(...p)),r.length);
      coast.end();
    }
    const sea=coast.arrays("sea");
    const bases=new Float32Array(scene.vol.count);
    for(let i=0;i<scene.vol.count;i++){
      const x=scene.vol.center[2*i],y=scene.vol.center[2*i+1];
      const rise=proj.rise(relief.point(...proj.toLonLat(x,y)));
      bases[i]=rise;scene.vol.base[i]+=rise;scene.vol.top[i]+=rise;
    }
    // Tree sprites and road paint are attached to the same relief as footsteps.
    relief.rise=proj.rise;relief.lonLat=proj.toLonLat;
    relief.paint=(r,j)=>groundRelief(r,j,relief,{
      xy:sea["sea.xy"],vertStart:sea["sea.vertStart"],ringStart:sea["sea.ringStart"],polygons:oceans.length
    });
    relief.at=(x,y)=>Math.round(proj.rise(relief.point(...proj.toLonLat(x,y))));
    relief.buildingBase=bases;
    renderer.relief=relief;
  }
  const pal=palette().rgba;
  const rendered=[];
  for(const win of windows){
    const indices=renderer.render(bin(scene,relief?{...win,h:win.h+relief.extra}:win));
    rendered.push({id:win.id,x0:win.x0,y0:win.y0,w:win.w,h:win.h,
      visible:emitWindow(win,indices,renderer,pal,tileBase(win))});
  }
  fs.writeFileSync(path.join(out,"scene.json"),JSON.stringify({
    geo,rect,windows:rendered,buildings:scene.vol.count,ground:scene.ground.count,roads:scene.lines.count,trees:scene.trees.count,
    height_counts:job.height_counts,terrain:relief?{datum:relief.datum,min:relief.min,max:relief.max,spread:relief.spread,
      visual_scale:relief.scale,max_extra_m:relief.maxExtraMeters}:null,
    pipeline:"Original Tinyworlds scene + render / "+UPSTREAM_COMMIT
  }));
}
