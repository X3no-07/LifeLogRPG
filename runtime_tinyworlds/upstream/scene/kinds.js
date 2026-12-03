export const G_COUNT = 50;
/**
 * Paint order by kind: a higher rank is painted over a lower one. For the original kinds it is
 * simply their number. A kind added later takes the next free number, so that scenes already on
 * disk keep their meaning, and is given a rank between the old ones here.
 */
export const PAINT_RANK = new Float32Array(G_COUNT);
for (let kind = 0; kind < G_COUNT; kind++)
    PAINT_RANK[kind] = kind;
PAINT_RANK[41 /* G.Snow */] = 1 /* G.Land */ + 0.5; // a wash under everything that grows or is built
PAINT_RANK[44 /* G.Meadow */] = 1 /* G.Land */ + 0.6; // open grass country, likewise
PAINT_RANK[43 /* G.DirtRoad */] = 32 /* G.Pier */ + 0.5; // the humblest of the ways
PAINT_RANK[42 /* G.Cobble */] = 35 /* G.Service */ + 0.5; // a paved street, over lanes of dirt
PAINT_RANK[45 /* G.RedRock */] = 18 /* G.Rock */ + 0.5; // rock, of another colour
// Optional Jining showcase terrains; default Tinyworlds IDs are untouched.
PAINT_RANK[46] = 2.1;
PAINT_RANK[47] = 2.5;
PAINT_RANK[48] = 2.7;
PAINT_RANK[49] = 26.1;
/** Ways (roads, paths, rails) start at this rank. */
export const WAY_RANK = 32 /* G.Pier */ + 0.5;
/** Line flags: a bridge's deck, drawn by the map as a volume; the walk makes its own way of it. */
export const L_BRIDGE = 1;
export const isWater = (kind) => kind === 0 /* G.Water */ || kind === 30 /* G.Lake */;
/** Volume flags. */
export const F_NO_OUTLINE = 1;
/** Stands on nothing (a bridge deck): its shadow falls where the sun puts it, not underneath. */
export const F_FLOATING = 4;
