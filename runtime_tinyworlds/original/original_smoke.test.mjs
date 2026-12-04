import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createHash} from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {test} from "node:test";
import {validateJob,UPSTREAM_COMMIT} from "./scene.mjs";

const poly=(w,s,e,n)=>JSON.stringify({type:"Polygon",coordinates:[[[w,s],[e,s],[e,n],[w,n],[w,s]]]});
const job={geo:{lon0:120.37,lat0:36.066,betaDeg:0,k:.5},rect:{x0:-160,y0:-120,w:320,h:240},
    bounds:[120.36,36.056,120.38,36.076],layers:{
       building:[{id:"fixture-b1",kind:"commercial",height:34,geo:poly(120.3701,36.0661,120.3705,36.0665)}],
       land:[{kind:"land",subtype:"land",geo:poly(120.36,36.056,120.38,36.076)}],
       segment:[{subtype:"road",kind:"residential",geo:JSON.stringify({type:"LineString",
           coordinates:[[120.368,36.066],[120.373,36.066]]})}]},
};
test("exact upstream compiled modules",()=>{
    const manifest=JSON.parse(fs.readFileSync(new URL("./upstream/manifest.json",import.meta.url)));
    assert.equal(manifest.commit,UPSTREAM_COMMIT);
    for(const [p,expected] of Object.entries(manifest.files)){
        const data=fs.readFileSync(new URL("./upstream/"+p,import.meta.url));
        assert.equal(createHash("sha256").update(data).digest("hex"),expected,p);
    }
});
test("bounds prevent an unbounded original city build",()=>assert.throws(()=>validateJob({...job,bounds:[120,36,124,38]})));
test("invalid projection rejects nonfinite values",()=>assert.throws(()=>validateJob({...job,geo:{...job.geo,k:Infinity}})));
test("oversized images rejected",()=>assert.throws(()=>validateJob({...job,rect:{...job.rect,w:5000}})));
test("layer accepts the exact vector contract",()=>{
    assert.doesNotThrow(()=>validateJob(job));
    assert.throws(()=>validateJob({...job,layers:{bad:[]}}));
});
test("original scene builds roads and facades and renders completely offline",()=>{
    const root=fs.mkdtempSync(path.join(os.tmpdir(),"lifelog-tinyworlds-test-"));
    try{
        const file=path.join(root,"job.json"),out=path.join(root,"out");
        fs.writeFileSync(file,JSON.stringify(job));
        const proc=spawnSync(process.execPath,[fileURLToPath(new URL("./render.mjs",import.meta.url)),file,out],
            {encoding:"utf8",timeout:20000,env:{...process.env,HTTP_PROXY:"http://127.0.0.1:1",
                HTTPS_PROXY:"http://127.0.0.1:1",ALL_PROXY:"http://127.0.0.1:1"}});
        assert.equal(proc.status,0,proc.stderr);
        const meta=JSON.parse(fs.readFileSync(path.join(out,"scene.json")));
        assert.equal(meta.upstream,UPSTREAM_COMMIT);
        assert.ok(meta.roads>0&&meta.buildings>=1);
        assert.equal(meta.trees,0,"the residential road must not seed trees");
        assert.equal(fs.statSync(path.join(out,"ground.rgba")).size,320*240*4);
        const front=fs.readFileSync(path.join(out,"front.rgba"));
        assert.ok(front.some((v,i)=>i%4===3&&v>0),"foreground has building pixels");
    }finally{fs.rmSync(root,{recursive:true,force:true})}
});

test("marked trees and tree rows survive original scene building",()=>{
    const root=fs.mkdtempSync(path.join(os.tmpdir(),"lifelog-tree-marked-"));
    try{
        const src=path.join(root,"job.json"), out=path.join(root,"out"), j=structuredClone(job);
        j.layers.land.push(
            {kind:"tree",subtype:"tree",geo:JSON.stringify({type:"Point",coordinates:[120.3706,36.0667]})},
            {kind:"tree_row",subtype:"tree",geo:JSON.stringify({type:"LineString",
                coordinates:[[120.3706,36.0669],[120.3712,36.0669]]})}
        );
        fs.writeFileSync(src,JSON.stringify(j));
        const proc=spawnSync(process.execPath,[fileURLToPath(new URL("./render.mjs",import.meta.url)),src,out],
            {encoding:"utf8",timeout:20000,env:{...process.env,HTTP_PROXY:"http://127.0.0.1:1",HTTPS_PROXY:"http://127.0.0.1:1"}});
        assert.equal(proc.status,0,proc.stderr);
        const meta=JSON.parse(fs.readFileSync(path.join(out,"scene.json")));
        assert.ok(meta.trees>1,"explicit point and row were accepted");
    }finally{fs.rmSync(root,{recursive:true,force:true})}
});
