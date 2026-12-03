import fs from 'node:fs';
import path from 'node:path';
import {DuckDBInstance} from '@duckdb/node-api';
import {DIRS} from './dist/config.js';

const input=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const conn=await (await DuckDBInstance.create(':memory:')).connect();
await conn.run("LOAD spatial");
const folder=path.join(DIRS.raw,'local');
fs.mkdirSync(folder,{recursive:true});
const q=x=>"'"+x.replaceAll("'","''")+"'";
const columns="geo:'VARCHAR',name:'VARCHAR',kind:'VARCHAR',subtype:'VARCHAR',sport:'VARCHAR',id:'VARCHAR',height:'DOUBLE',floors:'DOUBLE',roof_shape:'VARCHAR',roof_height:'DOUBLE',facade_color:'VARCHAR',facade_material:'VARCHAR',roof_color:'VARCHAR',subclass:'VARCHAR',width:'DOUBLE',bridge:'BOOLEAN'";
const tables={
 building:"id, height, floors AS num_floors, NULL::DOUBLE AS min_height, subtype, kind AS class, roof_shape, roof_height, facade_color, facade_material, roof_color, false AS is_underground, false AS has_parts",
 building_part:"NULL::VARCHAR AS building_id",
 land:"subtype,kind AS class",
 water:"subtype,kind AS class",
 land_use:"subtype,kind AS class,map(['sport'],[sport]) AS source_tags",
 land_cover:"subtype, struct_pack(min_zoom:=10) AS cartography",
 infrastructure:"subtype,kind AS class,height,map(['min_height'],['0']) AS source_tags",
 segment:"subtype,kind AS class,subclass,CASE WHEN bridge THEN [struct_pack(values:=['is_bridge'])] ELSE NULL END AS road_flags,NULL::JSON AS rail_flags,NULL::JSON AS level_rules,[struct_pack(value:=width)] AS width_rules"
};
for(const [name,select] of Object.entries(tables)){
 const f=path.join(folder,name+'.json');
 const rows=input[name]??[];
 if(!rows.length && name!=="building_part") rows.push({subtype:"unused",kind:"unused",geo:'{"type":"Point","coordinates":[0,0]}'});
 fs.writeFileSync(f,JSON.stringify(rows));
 const out=path.join(DIRS.raw,name+'.parquet');
 await conn.run(`COPY (SELECT ${select}, struct_pack("primary":=name) AS names, ST_GeomFromGeoJSON(geo) AS geometry FROM read_json(${q(f)},format='array',columns={${columns}})) TO ${q(out)} (FORMAT parquet, COMPRESSION zstd)`);
}
conn.closeSync();
