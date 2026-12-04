/**
 * Lon/lat → metres on a local tangent plane → a 2:1 dimetric ("isometric") map.
 *
 *   east  = (lon − lon0) · π/180 · R · cos(lat0)
 *   north = (lat − lat0) · π/180 · R
 *   p = east·sin β + north·cos β      metres uptown
 *   q = east·cos β − north·sin β      metres crosstown, eastward
 *   X = (p + q) · k
 *   Y = (q − p) · k/2 − h · kz
 *
 * The camera looks along a diagonal of the street grid from 30° above the horizon, so a ground
 * square becomes a 2:1 rhombus and heights scale by cos 30° relative to the true pixel scale
 * (k·√2): kz = k·√1.5.
 */
export const EARTH_RADIUS = 6371008.8;
const RAD = Math.PI / 180;
/**
 * A point in the metres of a grid of one bearing → the same point on the ground in the metres of
 * a grid turned `deg` further clockwise: how something written along a city's street grid is
 * placed on a view turned elsewhere. (q, p) is (east, north) turned by the bearing, so turning
 * the grid is one more rotation of (q, p).
 */
export function turnGrid(p, q, deg) {
    if (deg === 0)
        return [p, q];
    const sin = Math.sin(deg * RAD);
    const cos = Math.cos(deg * RAD);
    return [q * sin + p * cos, q * cos - p * sin];
}
export function makeGeo(lon0, lat0, betaDeg, k) {
    return { lon0, lat0, betaDeg, k, kz: k * Math.sqrt(1.5) };
}
export function makeProjection(geo) {
    const { lon0, lat0, betaDeg, k, kz } = geo;
    const mPerLon = RAD * EARTH_RADIUS * Math.cos(lat0 * RAD);
    const mPerLat = RAD * EARTH_RADIUS;
    const sinB = Math.sin(betaDeg * RAD);
    const cosB = Math.cos(betaDeg * RAD);
    const toGrid = (lon, lat) => {
        const east = (lon - lon0) * mPerLon;
        const north = (lat - lat0) * mPerLat;
        return [east * sinB + north * cosB, east * cosB - north * sinB];
    };
    const gridToMap = (p, q) => [(p + q) * k, ((q - p) * k) / 2];
    const mapToGrid = (x, y) => {
        const sum = x / k; // p + q
        const diff = (2 * y) / k; // q − p
        return [(sum - diff) / 2, (sum + diff) / 2];
    };
    const toMap = (lon, lat) => {
        const [p, q] = toGrid(lon, lat);
        return gridToMap(p, q);
    };
    const toLonLat = (x, y) => {
        const [p, q] = mapToGrid(x, y);
        const east = p * sinB + q * cosB;
        const north = p * cosB - q * sinB;
        return [lon0 + east / mPerLon, lat0 + north / mPerLat];
    };
    // north on screen: (p, q) = (cos β, −sin β)
    const nx = cosB - sinB;
    const ny = (-sinB - cosB) / 2;
    const northDeg = (Math.atan2(nx, -ny) * 180) / Math.PI;
    return {
        geo,
        toMap,
        toLonLat,
        toGrid,
        gridToMap,
        mapToGrid,
        rise: (h) => h * kz,
        pxPerMetre: k * Math.SQRT2,
        northDeg,
    };
}
