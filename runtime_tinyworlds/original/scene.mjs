/** Bridge LifeLog's offline vectors to pinned upstream Tinyworlds unchanged scene rules. */
import fs from "node:fs";
import path from "node:path";
import {registerHooks} from "node:module";
import {fileURLToPath} from "node:url";
import {DuckDBConnection,DuckDBInstance} from "@duckdb/node-api";

const ORIGINAL=new URL("./upstream/",import.meta.url);
const CONFIG=new URL("config.js",ORIGINAL).href;
const REPLACEMENT=new URL("./region_config.mjs",import.meta.url).href;
const STATE=Symbol.for("lifelog.original.region");
const quote=s=>"'"+s.replaceAll("'","''")+"'";
export const UPSTREAM_COMMIT="0d48a72688875b9642dca48ea63405f0704e40de";

const columns="{geo:'VARCHAR',name:'VARCHAR',kind:'VARCHAR',subtype:'VARCHAR',sport:'VARCHAR',id:'VARCHAR',height:'DOUBLE',floors:'DOUBLE',roof_shape:'VARCHAR',roof_height:'DOUBLE',facade_color:'VARCHAR',facade_material:'VARCHAR',roof_color:'VARCHAR',subclass:'VARCHAR',width:'DOUBLE',bridge:'BOOLEAN',is_underground:'BOOLEAN',has_parts:'BOOLEAN',min_height:'DOUBLE',min_floor:'DOUBLE',building_id:'VARCHAR'}";
const facade="roof_shape, roof_height, facade_color, facade_material, roof_color";
const tables={
    building:`id, height, floors AS num_floors, min_height, subtype, kind AS class, ${facade},
        coalesce(is_underground,false) AS is_underground, coalesce(has_parts,false) AS has_parts`,
    building_part:`building_id, height, floors AS num_floors, min_height, min_floor, ${facade},
        coalesce(is_underground,false) AS is_underground`,
    land:"subtype,kind AS class",
    water:"subtype,kind AS class",
    land_use:"subtype,kind AS class,map(['sport'],[sport]) AS source_tags",
    land_cover:"subtype,struct_pack(min_zoom:=10) AS cartography",
    infrastructure:"subtype,kind AS class,height,map(['min_height'],['0']) AS source_tags",
    segment:"subtype,kind AS class,subclass,CASE WHEN bridge THEN [struct_pack(values:=['is_bridge'])] ELSE NULL END AS road_flags,NULL::JSON AS rail_flags,NULL::JSON AS level_rules,[struct_pack(value:=width)] AS width_rules",
};

export function validateJob(job){
    const {bounds,geo,rect,layers}=job??{};
    if(!Array.isArray(bounds)||bounds.length!==4||!bounds.every(Number.isFinite))throw Error("Invalid regional bounds");
    const [w,s,e,n]=bounds;
    if(!(w<e&&s<n&&w>=-180&&e<=180&&s>=-85&&n<=85&&e-w<=.16&&n-s<=.16))
        throw Error("Outside regional rendering limits");
    if(!geo||![geo.lon0,geo.lat0,geo.k,geo.betaDeg].every(Number.isFinite)
       ||geo.lon0<w||geo.lon0>e||geo.lat0<s||geo.lat0>n||geo.k<.025||geo.k>4)
        throw Error("Invalid projection");
    if(!rect||![rect.x0,rect.y0,rect.w,rect.h].every(Number.isSafeInteger)
       ||Math.abs(rect.x0)>32_000||Math.abs(rect.y0)>32_000
       ||rect.w<128||rect.h<128||rect.w>2500||rect.h>2500||rect.w*rect.h>4_500_000)
        throw Error("Invalid render window");
    if(!layers||Object.keys(layers).some(k=>!Object.hasOwn(tables,k))
       ||Object.keys(tables).some(k=>layers[k]!==undefined &&
            (!Array.isArray(layers[k])||layers[k].length>32_000)))
        throw Error("Unexpected regional data layers");
}

async function localParquets({raw},layers,loadSpatial){
    const db=await DuckDBInstance.create(":memory:");
    const conn=await db.connect();
    try{
        await conn.run(loadSpatial);
        fs.mkdirSync(raw,{recursive:true});
        for(const [name,select] of Object.entries(tables)){
            const json=path.join(raw,name+".json");
            const parquet=path.join(raw,name+".parquet");
            const supplied=layers[name]??[];
            // DuckDB's GeoParquet loses the geometry logical type on empty tables.
            // A typed sentinel at Null Island, outside every supported regional pack,
            // carries the schema. The upstream importer skips its unused subtype/geometry.
            const rows=supplied.length||name==="building_part"?supplied:[
                {subtype:"unused",kind:"unused",geo:'{"type":"Point","coordinates":[0,0]}'}
            ];
            fs.writeFileSync(json,JSON.stringify(rows));
            await conn.run(`COPY (SELECT ${select}, struct_pack("primary":=name) AS names,
                ST_GeomFromGeoJSON(geo) AS geometry FROM read_json(${quote(json)},
                format='array',columns=${columns})) TO ${quote(parquet)} (FORMAT parquet, COMPRESSION zstd)`);
            fs.unlinkSync(json);
        }
    }finally{
        conn.closeSync();
        db.closeSync();
    }
}

/** The upstream imports freeze one region per process. Supply a fresh subprocess per job. */
export async function prepareScene(job,workDir,options={}){
    validateJob(job);
    if(globalThis[STATE])throw Error("Original Tinyworlds supports one region per process");
    const paths={raw:path.resolve(workDir,"raw"),scene:path.resolve(workDir,"scene"),out:path.resolve(workDir,"unused")};
    const spatial=path.resolve(options.spatial??fileURLToPath(new URL("./extensions/spatial.duckdb_extension",import.meta.url)));
    if(!fs.existsSync(spatial))throw Error("Missing signed Tinyworlds DuckDB spatial extension");
    const loadSpatial="LOAD "+quote(spatial);
    globalThis[STATE]={geo:job.geo,bounds:job.bounds,paths};
    const hook=registerHooks({
        resolve(spec,context,next){
            const r=next(spec,context);
            if(r.url===CONFIG)return {url:REPLACEMENT,shortCircuit:true};
            return r;
        },
    });
    const run=DuckDBConnection.prototype.run;
    // Upstream opens a fresh connection itself. Its unconditional INSTALL is online by
    // design; bind just that bootstrap call to the bundled official signed extension.
    DuckDBConnection.prototype.run=function(sql,...args){
        if(sql==="INSTALL spatial; LOAD spatial;")sql=loadSpatial;
        return run.call(this,sql,...args);
    };
    try{
        await localParquets(paths,job.layers,loadSpatial);
        const {buildScene}=await import(new URL("scene/build.js",ORIGINAL));
        const log=options.log??(()=>{});
        try{
            await buildScene({log});
        }catch(err){
            if(err?.message!=="the city's origin is not in its built-up area")throw err;
            // A hiking trail, island, or rural start can be in a valid pack without
            // a dense connected building cluster. Use the verified pack extent for fog
            // only; no synthetic roads, buildings, or land polygons are inserted.
            const file="lifelog-downloaded-extent.geojson";
            const [w,s,e,n]=job.bounds;
            fs.writeFileSync(path.join(paths.raw,file),JSON.stringify({type:"FeatureCollection",
                features:[{type:"Feature",geometry:{type:"Polygon",
                    coordinates:[[[w,s],[e,s],[e,n],[w,n],[w,s]]]},properties:{}}]}));
            const {CITY}=await import(REPLACEMENT);
            CITY.limits={kind:"geojson",file};
            await buildScene({log});
        }
        const {loadScene}=await import(new URL("render/scene.js",ORIGINAL));
        return {...loadScene(paths.scene),upstreamPath:fileURLToPath(ORIGINAL)};
    }finally{
        DuckDBConnection.prototype.run=run;
        hook.deregister();
    }
}
