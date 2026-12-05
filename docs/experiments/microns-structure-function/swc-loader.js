// Parse SWC parent edges, preserving IDs and compartments.
// Supported source layout: id, compartment, x, y, z, radius, parent_id.
// Node order in the text is not assumed to be topological or contiguous.
import * as THREE from 'three';

export class SWCLoader {
  parse(text) {
    const nodes = new Map();
    let edges = 0;
    const lines = String(text).split(/\r?\n/);
    for (const line of lines) {
      const s = line.trim();
      if (!s || s.startsWith('#')) continue;
      const p = s.split(/\s+/);
      if (p.length < 7) throw new Error(`Malformed SWC row: ${line}`);
      const id = Number(p[0]), type = Number(p[1]);
      const xyz = [Number(p[2]), Number(p[3]), Number(p[4])];
      const radius = Number(p[5]), parent = Number(p[6]);
      if (!Number.isInteger(id) || ![1,2,3,4].includes(type) || !xyz.every(Number.isFinite) || !Number.isFinite(radius) || !Number.isInteger(parent)) {
        throw new Error(`Invalid SWC values: ${line}`);
      }
      if (nodes.has(id)) throw new Error(`Duplicate SWC id: ${id}`);
      nodes.set(id, { id, type, x: xyz[0], y: xyz[1], z: xyz[2], radius, parent });
    }
    const roots = [...nodes.values()].filter(n => n.parent === -1);
    if (roots.length !== 1) throw new Error(`Expected one SWC root; got ${roots.length}`);
    const segments = [];
    for (const n of nodes.values()) {
      if (n.parent === -1) continue;
      const parent = nodes.get(n.parent);
      if (!parent) throw new Error(`Missing SWC parent ${n.parent} for ${n.id}`);
      segments.push({ parent, child: n });
      edges++;
    }
    return { nodes, segments, roots, edges };
  }
}
