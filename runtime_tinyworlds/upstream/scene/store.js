import fs from "node:fs";
import path from "node:path";
const TYPES = {
    f32: Float32Array,
    u32: Uint32Array,
    u16: Uint16Array,
    u8: Uint8Array,
    i16: Int16Array,
};
const typeName = (arr) => Object.keys(TYPES).find((k) => arr instanceof TYPES[k]);
/** A typed array that grows as values are pushed. */
export class Grow {
    ctor;
    data;
    length = 0;
    constructor(ctor, initial = 1 << 14) {
        this.ctor = ctor;
        this.data = new ctor(initial);
    }
    push(v) {
        if (this.length === this.data.length)
            this.reserve(this.length + 1);
        this.data[this.length++] = v;
    }
    push2(a, b) {
        if (this.length + 2 > this.data.length)
            this.reserve(this.length + 2);
        this.data[this.length++] = a;
        this.data[this.length++] = b;
    }
    push4(a, b, c, d) {
        if (this.length + 4 > this.data.length)
            this.reserve(this.length + 4);
        this.data[this.length++] = a;
        this.data[this.length++] = b;
        this.data[this.length++] = c;
        this.data[this.length++] = d;
    }
    reserve(n) {
        let size = this.data.length;
        while (size < n)
            size *= 2;
        const bigger = new this.ctor(size);
        bigger.set(this.data);
        this.data = bigger;
    }
    finish() {
        return this.data.subarray(0, this.length);
    }
}
export const f32 = () => new Grow(Float32Array);
export const u32 = () => new Grow(Uint32Array);
export const u8 = () => new Grow(Uint8Array);
export function writeScene(dir, arrays, meta) {
    fs.mkdirSync(dir, { recursive: true });
    const index = { arrays: {}, meta };
    for (const [name, arr] of Object.entries(arrays)) {
        index.arrays[name] = { type: typeName(arr), length: arr.length };
        fs.writeFileSync(path.join(dir, `${name}.bin`), new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength));
    }
    fs.writeFileSync(path.join(dir, "scene.json"), JSON.stringify(index, null, 1));
}
/** Load a scene into shared memory, so worker threads can read it without copies. */
export function readScene(dir) {
    const index = JSON.parse(fs.readFileSync(path.join(dir, "scene.json"), "utf8"));
    const arrays = {};
    for (const [name, { type, length }] of Object.entries(index.arrays)) {
        const ctor = TYPES[type];
        const shared = new SharedArrayBuffer(Math.max(length * ctor.BYTES_PER_ELEMENT, 1));
        const fd = fs.openSync(path.join(dir, `${name}.bin`), "r");
        const bytes = new Uint8Array(shared);
        let done = 0;
        while (done < bytes.length) {
            const n = fs.readSync(fd, bytes, done, Math.min(bytes.length - done, 1 << 28), done);
            if (n <= 0)
                break;
            done += n;
        }
        fs.closeSync(fd);
        arrays[name] = new ctor(shared, 0, length);
    }
    return { arrays, meta: index.meta };
}
