/** Relief sampler and depth-resolved projection of Tinyworlds classified ground. */
import { fillPolygon } from "./upstream/render/raster.js";

// Render high-relief landscapes more legibly without changing the measured DEM.
// Suppress texture-scale exaggeration on flatland and cap extra rise on very high ranges.
export const MAX_EXTRA_METERS=75;
export function visualScale(spread) {
  return 1 + .45*Math.max(0,Math.min(1,(spread-14)/84));
}
export function makeRelief(grid, proj, oceans=[], {visual=true}={}) {
  const { bbox:[w,s,e,n],cols,rows,meters:h }=grid;
  const min=Math.min(...h),max=Math.max(...h);
  const datum=oceans.length?0:min;
  const spread=max-min, scale=visual?visualScale(spread):1;
  const lift=z=>z+Math.min(MAX_EXTRA_METERS,z*(scale-1));
  const insideRing=(x,y,r)=>{
    let inside=false;
    for(let i=0,k=r.length-1;i<r.length;k=i++){
      const [a,b]=r[i],[c,d]=r[k];
      if((b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a) inside=!inside;
    }
    return inside;
  };
  const realHeight=(lon,lat)=>{
    const u=Math.max(0,Math.min(cols-1,(lon-w)/(e-w)*(cols-1)));
    const v=Math.max(0,Math.min(rows-1,(n-lat)/(n-s)*(rows-1)));
    const x=Math.min(cols-2,Math.floor(u)), y=Math.min(rows-2,Math.floor(v));
    const i=y*cols+x,a=u-x,b=v-y;
    const z=(h[i]*(1-a)+h[i+1]*a)*(1-b)+(h[i+cols]*(1-a)+h[i+cols+1]*a)*b;
    return Math.max(0,z-datum);
  };
  const height=(lon,lat)=>lift(realHeight(lon,lat));
  const point=(lon,lat)=>oceans.some(p=>insideRing(lon,lat,p.nodes)&&!p.holes.some(r=>insideRing(lon,lat,r)))?0:height(lon,lat);
  const matches=(lon,lat)=>lon>=w&&lon<=e&&lat>=s&&lat<=n;
  // Project a fixed ~24 m slope probe toward the light at every camera zoom.
  const sunDX=proj.geo.k*25, sunDY=-proj.geo.k*12;
  return {height,point,realHeight,matches,min,max,datum,scale,spread,sunDX,sunDY,
          maxExtraMeters:MAX_EXTRA_METERS,extra:Math.ceil(proj.rise(lift(Math.max(0,max-datum))))+2};
}

export function groundRelief(renderer, job, terrain, oceanArrays) {
  const {gx0,gy0,GW,GH}=renderer;
  const {x0,y0,w,h}=job;
  const ocean=new Uint8Array(GW*GH);
  if(oceanArrays) {
    const {xy,vertStart,ringStart,polygons}=oceanArrays;
    for(let i=0;i<polygons;i++)
      fillPolygon(xy,vertStart,ringStart[i],ringStart[i+1],gx0,gy0,GW,GH,
        (y,a,b)=>ocean.fill(1,y*GW+a,y*GW+b));
  }
  const lookup=new Int32Array(w*h).fill(-1);
  const lighting=new Int8Array(w*h);
  const idx=(x,y)=>(y-gy0)*GW+x-gx0;
  const mapToLonLat=terrain.lonLat;
  for(let x=x0;x<x0+w;x++){
    let prevY=0,wasInside=false;
    const sourceEnd=Math.min(gy0+GH,y0+h+terrain.extra+1);
    for(let y=y0;y<sourceEnd;y++){
      const [lon,lat]=mapToLonLat(x,y);
      const i=idx(x,y);
      if(!terrain.matches(lon,lat)){wasInside=false;continue}
      const z=ocean[i]?0:terrain.height(lon,lat);
      const dst=Math.round(y-terrain.rise(z));
      // Fill pixels between consecutive samples as the downhill face expands.
      // Nearer source rows are visited last and hide far terrain on steep slopes.
      const a=Math.max(y0,wasInside&&dst>prevY?Math.min(prevY+1,dst):dst);
      const b=Math.min(y0+h-1,dst);
      if(a<=b){
        // Opposing slopes receive graded shade even where surface covers are uniform.
        // Use actual slope; the illustrative vertical scale does not change the lighting data.
        const [ox,oy]=mapToLonLat(x+terrain.sunDX,y+terrain.sunDY);
        const directional=ocean[i]?0:terrain.realHeight(lon,lat)-terrain.realHeight(ox,oy);
        const strength=terrain.spread<18?0:Math.abs(directional)>=5?2:Math.abs(directional)>=1.7?1:0;
        const tone=directional>0?-strength:strength;
        for(let yy=a;yy<=b;yy++){
          const j=(yy-y0)*w+x-x0;
          lookup[j]=i;lighting[j]=tone;
        }
      }
      prevY=dst;wasInside=true;
    }
  }
  return {lookup,lighting};
}
