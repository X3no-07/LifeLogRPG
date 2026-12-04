// The regional scene has a new coordinate frame, but uses the exact Philadelphia
// palette, building defaults, trees and other generic art rules from upstream.
import { tinyphl } from "./upstream/cities/tinyphl.js";

const state=globalThis[Symbol.for("lifelog.original.region")];
if(!state)throw Error("Tinyworlds regional configuration was not supplied");
const {geo,bounds,paths}=state;
const [west,south,east,north]=bounds;
export const CITY={...tinyphl,
    id:"lifelog-region",title:"LifeLog regional map",origin:{lon:geo.lon0,lat:geo.lat0},
    k:geo.k,gridDeg:geo.betaDeg,bbox:{west,south,east,north},limits:{kind:"built-up"},
    // These are city-specific real features, not street-art algorithms.
    heightFixes:{},heightCaps:[],landmarks:{},statues:[],curated:[],sights:undefined,
    suspensions:[],bridgeStyles:{},riverBridges:false,
    trees:{...tinyphl.trees,street:undefined,census:undefined},
    areas:()=>({districts:[],hoods:[]}),sources:[],walk:false,
};
export const DIRS=paths;
export const VIEW_DEG=geo.betaDeg;
