const TABLE = new Uint32Array(256);
for (let n = 0; n < 256; n++) {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  TABLE[n] = c >>> 0;
}
function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) c = TABLE[(c ^ bytes[i]) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
const hex = v => v.toString(16).padStart(8, '0');

async function pipe(bytes, stream) {
  return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer());
}

async function readZip(buffer) {
  const b = new Uint8Array(buffer), v = new DataView(buffer);
  let end = -1;
  for (let p = b.length - 22; p >= Math.max(0, b.length - 65557); p--) {
    if (v.getUint32(p, true) === 0x06054b50) { end = p; break; }
  }
  if (end < 0) throw new Error('ZIP 파일이 아닙니다.');
  const count = v.getUint16(end + 10, true);
  let p = v.getUint32(end + 16, true);
  if (count === 0xffff || p === 0xffffffff) throw new Error('ZIP64 는 지원하지 않습니다.');
  const out = [], text = new TextDecoder();
  for (let i = 0; i < count; i++) {
    if (v.getUint32(p, true) !== 0x02014b50) throw new Error('손상된 ZIP 입니다.');
    const flags = v.getUint16(p + 8, true), method = v.getUint16(p + 10, true);
    const crc = v.getUint32(p + 16, true), packed = v.getUint32(p + 20, true);
    const nameLen = v.getUint16(p + 28, true), extraLen = v.getUint16(p + 30, true), noteLen = v.getUint16(p + 32, true);
    const local = v.getUint32(p + 42, true);
    const name = text.decode(b.subarray(p + 46, p + 46 + nameLen));
    p += 46 + nameLen + extraLen + noteLen;
    if (name.endsWith('/')) continue;
    if (flags & 1) throw new Error('암호가 걸린 ZIP 입니다.');
    if (method !== 0 && method !== 8) throw new Error(name + ': 지원하지 않는 압축 방식입니다.');
    const start = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
    const raw = b.subarray(start, start + packed);
    const data = method === 8 ? await pipe(raw, new DecompressionStream('deflate-raw')) : raw.slice();
    if (crc32(data) !== crc) throw new Error(name + ': ZIP 안의 파일이 손상됐습니다.');
    out.push([name, data]);
  }
  return out;
}

async function writeZip(files) {
  const enc = new TextEncoder(), parts = [], central = [];
  let offset = 0;
  const record = (size, fields) => {
    const a = new Uint8Array(size), v = new DataView(a.buffer);
    for (const [at, width, value] of fields) width === 4 ? v.setUint32(at, value, true) : v.setUint16(at, value, true);
    return a;
  };
  for (const [name, data] of files) {
    const n = enc.encode(name), packed = await pipe(data, new CompressionStream('deflate-raw')), crc = crc32(data);
    parts.push(record(30, [[0, 4, 0x04034b50], [4, 2, 20], [6, 2, 0x800], [8, 2, 8], [12, 2, 0x21],
      [14, 4, crc], [18, 4, packed.length], [22, 4, data.length], [26, 2, n.length]]), n, packed);
    central.push(record(46, [[0, 4, 0x02014b50], [4, 2, 20], [6, 2, 20], [8, 2, 0x800], [10, 2, 8], [14, 2, 0x21],
      [16, 4, crc], [20, 4, packed.length], [24, 4, data.length], [28, 2, n.length], [42, 4, offset]]), n);
    offset += 30 + n.length + packed.length;
  }
  const size = central.reduce((s, x) => s + x.length, 0);
  const tail = record(22, [[0, 4, 0x06054b50], [8, 2, files.size], [10, 2, files.size], [12, 4, size], [16, 4, offset]]);
  return new Blob([...parts, ...central, tail], { type: 'application/zip' });
}

function applyIps(data, ips) {
  let out = data.slice(), length = data.length, p = 5;
  const u = (at, n) => { let v = 0; for (let i = 0; i < n; i++) v = v * 256 + ips[at + i]; return v; };
  if (String.fromCharCode(...ips.subarray(0, 5)) !== 'PATCH') throw new Error('패치 데이터가 손상됐습니다.');
  for (;;) {
    if (p + 3 > ips.length) throw new Error('패치 데이터가 끊겼습니다.');
    const offset = u(p, 3);
    p += 3;
    if (offset === 0x454f46) break;
    let size = u(p, 2), fill = null;
    p += 2;
    if (!size) { size = u(p, 2); fill = ips[p + 2]; p += 3; }
    if (offset + size > out.length) {
      const grown = new Uint8Array(Math.max(offset + size, out.length * 2));
      grown.set(out);
      out = grown;
    }
    if (fill === null) { out.set(ips.subarray(p, p + size), offset); p += size; }
    else out.fill(fill, offset, offset + size);
    length = Math.max(length, offset + size);
  }
  if (ips.length - p === 3) length = u(p, 3);
  return out.slice(0, length);
}

