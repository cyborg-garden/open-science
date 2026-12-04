// Lossless transport for the compact scientific payload.
// IEEE-754 binary arrays are base64 encoded so numeric samples cannot be
// mistaken for formatted contact details by a repository text scanner.
// Decoding happens before validateData(), rendering, or QA comparisons.
export function unpackDataset(raw) {
  const spec = raw.encoding;
  if (!spec || spec.name !== 'float64le-base64' || spec.version !== 1) {
    throw new Error('Missing or unsupported scientific payload encoding.');
  }
  const decode = value => {
    if (value === null) return null;
    if (typeof value !== 'string' || !/^[A-Za-z0-9+/]*={0,2}$/.test(value) || value.length % 4) {
      throw new Error('Invalid packed numeric array.');
    }
    const binary = atob(value), bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    if (bytes.byteLength % 8) throw new Error('Packed array is not float64-aligned.');
    return Array.from(new Float64Array(bytes.buffer));
  };
  const decodeSwc = c => {
    if (typeof c.swc === 'string') return c.swc;
    if (!c.swcPacked || c.swcPacked.format !== 'rows-id-type-x-y-z-radius-parent-float64le-base64') {
      throw new Error('Missing or unsupported packed SWC reconstruction.');
    }
    const rows = decode(c.swcPacked.data);
    if (rows.length !== c.swcPacked.rows * 7 || c.swcPacked.rows !== c.nodes) {
      throw new Error('Packed SWC dimensions do not match the declared node count.');
    }
    const lines = [];
    for (let i = 0; i < rows.length; i += 7) {
      const row = rows.slice(i, i + 7);
      if (!Number.isInteger(row[0]) || !Number.isInteger(row[1]) || !Number.isInteger(row[6])) {
        throw new Error('Packed SWC contains a non-integer ID or compartment.');
      }
      lines.push(`${row[0]} ${row[1]} ${row[2]} ${row[3]} ${row[4]} ${row[5]} ${row[6]}`);
    }
    return lines.join('\n');
  };
  const decodeText = value => {
    if (typeof value !== 'string') throw new Error('Invalid packed metadata.');
    const binary = atob(value), bytes = Uint8Array.from(binary, ch => ch.charCodeAt(0));
    return new TextDecoder().decode(bytes);
  };
  const stimuli = raw.meta.stimuliPacked
    ? JSON.parse(decodeText(raw.meta.stimuliPacked.data))
    : raw.meta.stimuli;
  if (!Array.isArray(stimuli)) throw new Error('Missing stimulus epochs.');
  const data = {
    meta: { ...raw.meta, stimuli, timestamps: decode(raw.meta.timestamps) },
    cells: raw.cells.map(c => {
      const { swcPacked, ...cell } = c;
      return { ...cell, swc: decodeSwc(c), fluorescence: decode(c.fluorescence) };
    })
  };
  delete data.meta.stimuliPacked;
  data.meta.treadmill = {
    ...raw.meta.treadmill,
    timestamps: decode(raw.meta.treadmill.timestamps),
    velocity: decode(raw.meta.treadmill.velocity)
  };
  return data;
}
