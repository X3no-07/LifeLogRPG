import { readScene } from "../scene/store.js";
/** Assemble the typed view from raw arrays (which may have crossed a thread boundary). */
export function sceneFrom(data) {
    const a = data.arrays;
    const meta = data.meta;
    const poly = (prefix) => ({
        ringStart: a[`${prefix}.ringStart`],
        vertStart: a[`${prefix}.vertStart`],
        xy: a[`${prefix}.xy`],
        bbox: a[`${prefix}.bbox`],
        count: a[`${prefix}.ringStart`].length - 1,
    });
    return {
        ground: { ...poly("ground"), kind: a["ground.kind"] },
        lines: {
            vertStart: a["lines.vertStart"],
            xy: a["lines.xy"],
            bbox: a["lines.bbox"],
            kind: a["lines.kind"],
            flags: a["lines.flags"],
            width: a["lines.width"],
            count: a["lines.kind"].length,
        },
        vol: {
            ...poly("vol"),
            base: a["vol.base"],
            top: a["vol.top"],
            roofH: a["vol.roofH"],
            roofShape: a["vol.roofShape"],
            wall: a["vol.wall"],
            roof: a["vol.roof"],
            glass: a["vol.glass"],
            pattern: a["vol.pattern"],
            flags: a["vol.flags"],
            seed: a["vol.seed"],
            ridge: a["vol.ridge"],
            center: a["vol.center"],
            area: a["vol.area"],
        },
        trees: {
            xy: a["trees.xy"],
            kind: a["trees.kind"],
            count: a["trees.kind"].length,
        },
        cab: {
            start: a["cab.start"],
            xyz: a["cab.xyz"],
            kind: a["cab.kind"],
            bbox: a["cab.bbox"],
            count: a["cab.kind"].length,
        },
        fog: { ...meta.fog, d: a["fog.d"] },
        geo: meta.geo,
        bounds: meta.bounds,
        flora: meta.flora ?? "temperate",
        clip: meta.clip,
    };
}
export function loadScene(dir) {
    const data = readScene(dir);
    return { scene: sceneFrom(data), data };
}
