// Minimal, bounded reader for the packer's ZIP entries (stored or deflated).
// No filenames are used for I/O or HTML: the metadata's allow-listed paths are
// looked up in this in-memory map and every entry is SHA-256 checked later.
export async function readZipEntries(buffer) {
  const bytes = new Uint8Array(buffer), view = new DataView(buffer);
  if (bytes.length < 22) throw new Error('Scientific array container is truncated.');
  const u16 = p => view.getUint16(p, true), u32 = p => view.getUint32(p, true);
  let eocd = -1;
  for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i--) {
    if (u32(i) === 0x06054b50) { eocd = i; break; }
  }
  if (eocd < 0) throw new Error('Scientific array container has no ZIP directory.');
  const count = u16(eocd + 10), central = u32(eocd + 16), entries = {};
  if (count > 100 || central >= bytes.length) throw new Error('Unexpected scientific array container dimensions.');
  let p = central;
  for (let n = 0; n < count; n++) {
    if (p + 46 > bytes.length || u32(p) !== 0x02014b50) throw new Error('Invalid ZIP central directory.');
    const method = u16(p + 10), compressedSize = u32(p + 20), size = u32(p + 24);
    const nameLength = u16(p + 28), extraLength = u16(p + 30), commentLength = u16(p + 32);
    const local = u32(p + 42), name = new TextDecoder().decode(bytes.slice(p + 46, p + 46 + nameLength));
    if (!name || name.includes('..') || name.startsWith('/') || entries[name]) throw new Error('Unsafe or duplicate ZIP entry name.');
    if (size > 20000000 || compressedSize > 20000000) throw new Error('Scientific array entry is unexpectedly large.');
    if (local + 30 > bytes.length || u32(local) !== 0x04034b50) throw new Error('Invalid ZIP local header.');
    const start = local + 30 + u16(local + 26) + u16(local + 28);
    const compressed = bytes.slice(start, start + compressedSize);
    if (compressed.byteLength !== compressedSize) throw new Error('Truncated ZIP entry.');
    let data;
    if (method === 0) data = compressed;
    else if (method === 8) {
      const stream = new Blob([compressed]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
      data = new Uint8Array(await new Response(stream).arrayBuffer());
    } else throw new Error(`Unsupported ZIP compression method ${method}.`);
    if (data.byteLength !== size) throw new Error(`ZIP entry size mismatch: ${name}`);
    entries[name] = data;
    p += 46 + nameLength + extraLength + commentLength;
  }
  return entries;
}
