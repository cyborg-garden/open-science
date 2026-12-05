// Lossless binary transport for the compact scientific payload.
// Metadata stays readable; numeric arrays and the stimulus table arrive in a
// ZIP container with per-entry SHA-256 hashes. Decode before validation/render.
export async function unpackDataset(raw) {
  const spec = raw.encoding;
  if (!spec || spec.name !== 'microns-binary-arrays' || spec.version !== 1) {
    throw new Error('Missing or unsupported scientific payload encoding.');
  }
  if (!raw.binaryEntries) throw new Error('Binary array entries are missing.');
  const bytes = raw.binaryEntries;
  const digest = async data => {
    const hash = await crypto.subtle.digest('SHA-256', data);
    return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('');
  };
  const get = async ref => {
    if (!ref || typeof ref.path !== 'string') throw new Error('Invalid binary array reference.');
    const data = bytes[ref.path];
    if (!(data instanceof Uint8Array)) throw new Error(`Missing binary entry: ${ref.path}`);
    const expected = spec.entries?.[ref.path];
    if (!expected || expected.bytes !== data.byteLength || expected.sha256 !== await digest(data)) {
      throw new Error(`Binary entry failed its size/hash check: ${ref.path}`);
    }
    return data;
  };
  const decode = async ref => {
    if (ref === null) return null;
    if (ref.format !== 'float64le') throw new Error('Unsupported numeric array format.');
    const data = await get(ref);
    if (data.byteLength % 8 || data.byteLength !== ref.length * 8) throw new Error('Packed array has the wrong dimensions.');
    const copy = data.slice(); // own aligned buffer; do not reinterpret ZIP offsets.
    const values = new Float64Array(copy.buffer);
    if (!values.every(Number.isFinite)) {
      // Treadmill has a documented paired missing sample. Other arrays are
      // checked for finite values by validateData(), after decoding.
      for (const v of values) if (Number.isNaN(v) || v === Infinity || v === -Infinity) {
        if (ref.path.startsWith('meta/treadmill/')) continue;
        throw new Error(`Non-finite numeric value in ${ref.path}`);
      }
    }
    return Array.from(values);
  };
  const decodeSwc = async cell => {
    const ref = cell.swcRef;
    if (!ref || ref.format !== 'rows-id-type-x-y-z-radius-parent-float64le' || ref.columns !== 7) {
      throw new Error('Missing or unsupported packed SWC reconstruction.');
    }
    const data = await get(ref);
    if (data.byteLength !== ref.rows * 7 * 8 || ref.rows !== cell.nodes) throw new Error('Packed SWC dimensions do not match the node count.');
    const rows = new Float64Array(data.slice().buffer), lines = [];
    for (let i = 0; i < rows.length; i += 7) {
      const row = Array.from(rows.slice(i, i + 7));
      if (![row[0], row[1], row[6]].every(Number.isInteger) || !row.every(Number.isFinite)) {
        throw new Error('Packed SWC contains an invalid ID, compartment, or coordinate.');
      }
      lines.push(`${row[0]} ${row[1]} ${row[2]} ${row[3]} ${row[4]} ${row[5]} ${row[6]}`);
    }
    return lines.join('\n');
  };
  const stimulusRef = raw.meta.stimuliRef;
  if (!stimulusRef || stimulusRef.format !== 'json-utf8-micronss1') throw new Error('Missing stimulus epochs.');
  const stimulusData = await get(stimulusRef);
  const magic = new TextDecoder().decode(stimulusData.slice(0, 10));
  if (magic !== 'MICRONSS1\0') throw new Error('Invalid stimulus-table header.');
  const stimuli = JSON.parse(new TextDecoder().decode(stimulusData.slice(10)));
  if (!Array.isArray(stimuli) || stimuli.length !== stimulusRef.records) throw new Error('Stimulus table has the wrong record count.');
  const cells = [];
  for (const c of raw.cells) {
    const { swcRef, fluorescenceRef, ...cell } = c;
    cells.push({ ...cell, swc: await decodeSwc(c), fluorescence: await decode(fluorescenceRef) });
  }
  const { timestampsRef, stimuliRef: ignoredStimuliRef, treadmill, ...meta } = raw.meta;
  const { timestampsRef: treadmillTimeRef, velocityRef, ...treadmillMeta } = treadmill;
  return {
    meta: {
      ...meta, stimuli, timestamps: await decode(timestampsRef),
      treadmill: {
        ...treadmillMeta,
        timestamps: await decode(treadmillTimeRef), velocity: await decode(velocityRef)
      }
    },
    cells
  };
}
