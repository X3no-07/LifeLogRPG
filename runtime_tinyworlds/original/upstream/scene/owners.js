/** Distance from (x, y) to the segment (ax, ay)–(bx, by). */
function toSegment(x, y, ax, ay, bx, by) {
    const dx = bx - ax;
    const dy = by - ay;
    const len2 = dx * dx + dy * dy;
    const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / len2));
    return Math.hypot(x - (ax + dx * t), y - (ay + dy * t));
}
/**
 * The bridge whose deck passes nearest (x, y), if one passes within `maxPx`. A deck's `xy` is a
 * flat path of map px [x0, y0, x1, y1, …].
 */
export function nearestBridge(x, y, decks, maxPx) {
    let best = null;
    let bestD = maxPx;
    for (const deck of decks) {
        const xy = deck.xy;
        for (let i = 0; i + 3 < xy.length; i += 2) {
            const d = toSegment(x, y, xy[i], xy[i + 1], xy[i + 2], xy[i + 3]);
            if (d <= bestD) {
                bestD = d;
                best = deck.name;
            }
        }
    }
    return best;
}
