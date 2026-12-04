import fs from "node:fs";
/** The polygon features of a GeoJSON file, with Polygon and MultiPolygon made alike. */
export function readAreas(file) {
    const collection = JSON.parse(fs.readFileSync(file, "utf8"));
    const out = [];
    for (const feature of collection.features) {
        const g = feature.geometry;
        if (!g)
            continue;
        const polygons = g.type === "Polygon"
            ? [g.coordinates]
            : g.type === "MultiPolygon"
                ? g.coordinates
                : null;
        if (polygons)
            out.push({ properties: feature.properties ?? {}, polygons });
    }
    return out;
}
