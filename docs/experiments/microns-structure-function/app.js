import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { SWCLoader } from './swc-loader.js';
import { unpackDataset } from './packed-data.js';
import { readZipEntries } from './zip-reader.js';

const $ = id => document.getElementById(id);
const fmt = (x, digits = 2) => Number(x).toLocaleString(undefined, { maximumFractionDigits: digits });
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, t) => a + (b - a) * t;
const percentile = (arr, q) => {
  const a = Float64Array.from(arr).sort();
  const p = (a.length - 1) * q, lo = Math.floor(p), hi = Math.ceil(p);
  return lerp(a[lo], a[hi], p - lo);
};
const escapeHtml = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const timeString = sec => `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, '0')}.${String(Math.floor((sec % 1) * 10))}`;
const axisTimeString = sec => {
  const minutes = Math.floor(sec / 60), seconds = Math.floor(sec % 60);
  return `${minutes}:${String(seconds).padStart(2, '0')}m`;
};

let DATA, scene, camera, renderer, controls, raycaster, pointer;
let cells = [], selected = -1, compartment = 'all';
let frame = 0, playing = false, speed = 1, lastTick = 0, accumulator = 0;
let windowSeconds = 300, spin = false, scaleGroup, pickMeshes = [];
let chartMouse = null, lastRepeatView = null, lastChartView = null;
const state = { loaded: false, selected: -1, frame: 0, playing: false, values: [], stimulus: null };

async function init() {
  try {
    const [response, arrayResponse] = await Promise.all([fetch('data/dataset.json'), fetch('data/dataset.arrays.zip')]);
    if (!response.ok || !arrayResponse.ok) throw new Error(`Dataset request failed: metadata HTTP ${response.status}, arrays HTTP ${arrayResponse.status}`);
    const raw = await response.json();
    raw.binaryEntries = await readZipEntries(await arrayResponse.arrayBuffer());
    DATA = await unpackDataset(raw);
    validateData(DATA);
    setupScene();
    setupControls();
    setupSelectors();
    updateSummary();
    selectCell(-1);
    seekFrame(0);
    drawCharts();
    state.loaded = true;
    window.__microns = { data: DATA, state, cells, renderer, scene, camera, controls, seekFrame, selectCell, getFrame: () => frame, viewWindow: () => visibleWindow(), repeatView: () => lastRepeatView, chartView: () => lastChartView };
    animate(0);
  } catch (err) {
    console.error(err);
    $('error').hidden = false;
    $('error').className = 'error';
    $('error').textContent = `The interactive could not load.\n${err.message}\n\nNo demonstration data has been substituted. See data/dataset.json and data/source_manifest.json for the source payload.`;
  }
}

function validateData(data) {
  if (!data.meta || !Array.isArray(data.cells) || data.cells.length !== 4) throw new Error('Expected the four-cell MICrONS payload.');
  if (data.meta.sampleCount !== 40000 || data.meta.timestamps.length !== 40000) throw new Error('Unexpected recording dimensions.');
  for (const c of data.cells) {
    if (c.fluorescence.length !== 40000 || c.sourceMaskType !== 'soma') throw new Error(`Invalid fluorescence mapping for ${c.id}.`);
    if (c.fluorescence.some(v => !Number.isFinite(v))) throw new Error(`Non-finite values in ${c.id}.`);
    if (!c.swc || c.nodes < 100) throw new Error(`Missing reconstruction for ${c.id}.`);
    if (!/^\d+$/.test(c.rootId) || c.rootId.length < 15 || !Number.isInteger(c.nucleusId) || !Number.isInteger(c.maskId)) throw new Error(`Invalid cell identity for ${c.id}.`);
  }
}

function setupScene() {
  const canvas = $('scene');
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setClearColor(0x101c28, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  scene = new THREE.Scene();
  scene.add(new THREE.AmbientLight(0xc3e4ef, 2));
  const key = new THREE.DirectionalLight(0xfff1da, 2.2); key.position.set(2, 4, 3); scene.add(key);
  const fill = new THREE.DirectionalLight(0x82b6e7, 1.4); fill.position.set(-3, 1, -2); scene.add(fill);
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 30000);
  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true; controls.dampingFactor = 0.08;
  controls.minDistance = 20; controls.maxDistance = 10000;
  controls.autoRotateSpeed = 0.35;
  raycaster = new THREE.Raycaster(); pointer = new THREE.Vector2();
  const allNodes = [];
  const loader = new SWCLoader();
  DATA.cells.forEach((c, i) => {
    const swc = loader.parse(c.swc);
    const group = new THREE.Group(); group.name = c.id;
    const center = new THREE.Vector3(...c.somaUm);
    const color = new THREE.Color(c.color);
    const base = new THREE.Color('#7792a2');
    const mats = {
      dendrite: new THREE.LineBasicMaterial({ color: base.clone().lerp(color, .38), transparent: true, opacity: .72 }),
      axon: new THREE.LineBasicMaterial({ color: new THREE.Color('#a58395').lerp(color, .42), transparent: true, opacity: .65 }),
      soma: new THREE.MeshStandardMaterial({ color: color, emissive: color, emissiveIntensity: .45, roughness: .5 }),
    };
    const verts = { dendrite: [], axon: [] };
    let edges = 0;
    for (const { parent, child } of swc.segments) {
      const type = child.type === 2 ? 'axon' : 'dendrite';
      verts[type].push(parent.x, parent.y, parent.z, child.x, child.y, child.z);
      allNodes.push(new THREE.Vector3(child.x, child.y, child.z));
      edges++;
    }
    for (const type of ['dendrite', 'axon']) {
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(verts[type], 3));
      const line = new THREE.LineSegments(geo, mats[type]); line.name = type; line.userData.cellIndex = i; group.add(line);
    }
    const soma = new THREE.Mesh(new THREE.SphereGeometry(7, 18, 14), mats.soma);
    soma.position.copy(center); soma.userData.cellIndex = i; group.add(soma); pickMeshes.push(soma);
    const halo = new THREE.Mesh(new THREE.SphereGeometry(11, 16, 12), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: .1, depthWrite: false }));
    halo.position.copy(center); group.add(halo);
    scene.add(group);
    cells.push({ group, mats, soma, halo, center, color, base, nodes: c.nodes, edges, swc, p05: percentile(c.fluorescence, .05), p95: percentile(c.fluorescence, .95) });
  });
  const bounds = new THREE.Box3();
  DATA.cells.forEach((c, i) => bounds.union(new THREE.Box3().setFromObject(cells[i].group)));
  const centre = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3());
  controls.target.copy(centre);
  camera.position.copy(centre).add(new THREE.Vector3(size.x * .48, size.y * .62, size.z * 1.3));
  fitCameraToBounds(bounds);
  controls.update();
  controls.saveState();
  scaleGroup = new THREE.Group();
  // Screen-fixed 100 µm scale: its pixel length is recalculated at the
  // controls' target depth after every orbit, pan and zoom.
  canvas.addEventListener('pointerdown', e => { pointer.downX = e.clientX; pointer.downY = e.clientY; });
  canvas.addEventListener('pointerup', e => {
    if (Math.hypot(e.clientX - (pointer.downX || 0), e.clientY - (pointer.downY || 0)) > 6) return;
    const rect = canvas.getBoundingClientRect();
    pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects(pickMeshes, false)[0];
    if (hit) selectCell(hit.object.userData.cellIndex);
  });
  new ResizeObserver(resize).observe(canvas.parentElement);
  resize();
}

function resize() {
  if (!renderer) return;
  const rect = $('scene').parentElement.getBoundingClientRect();
  renderer.setSize(rect.width, rect.height, false);
  camera.aspect = rect.width / rect.height;
  camera.updateProjectionMatrix();
}

function setupControls() {
  $('allComp').onclick = () => setCompartment('all');
  $('dendComp').onclick = () => setCompartment('dendrite');
  $('axonComp').onclick = () => setCompartment('axon');
  $('showAll').onclick = () => selectCell(-1);
  $('resetView').onclick = resetCamera;
  $('spinView').onclick = () => { spin = !spin; controls.autoRotate = spin; $('spinView').textContent = spin ? 'Stop spin' : 'Spin'; };
  $('play').onclick = () => { playing = !playing; state.playing = playing; $('play').textContent = playing ? 'Ⅱ Pause' : '▶ Play'; $('play').setAttribute('aria-label', playing ? 'Pause recording' : 'Play recording'); lastTick = performance.now(); };
  $('stepBack').onclick = () => seekTime(DATA.meta.timestamps[frame] - 1);
  $('stepForward').onclick = () => seekTime(DATA.meta.timestamps[frame] + 1);
  $('speed').onchange = e => speed = Number(e.target.value);
  $('timeSlider').oninput = e => seekTime(Number(e.target.value) / 1000 * DATA.meta.timestamps.at(-1));
  $('windowSize').onchange = e => { windowSeconds = e.target.value === 'full' ? Infinity : Number(e.target.value); drawCharts(); };
  $('normalize').onchange = () => { updateFrameVisuals(); drawCharts(); };
  $('traces').addEventListener('pointerdown', e => seekFromChart(e, $('traces')));
  $('treadmill').addEventListener('pointerdown', e => seekFromChart(e, $('treadmill')));
  $('condition').onchange = drawRepeats;
  $('repeatCell').onchange = drawRepeats;
}

function setupSelectors() {
  const list = $('cellList');
  DATA.cells.forEach((c, i) => {
    const b = document.createElement('button'); b.className = 'cell-btn'; b.id = `select-${i}`;
    b.innerHTML = `<span class="swatch" style="background:${c.color}"></span><span><span class="name">Cell ${i+1}</span><br><span class="id">nucleus ${c.nucleusId}</span></span><span class="n">${fmt(c.nodes,0)}<br>nodes</span>`;
    b.onclick = () => selectCell(i); list.appendChild(b);
    const option = document.createElement('option'); option.value = i; option.textContent = `Cell ${i+1} · ${c.nucleusId}`; $('repeatCell').appendChild(option);
  });
  const counts = {};
  for (const s of DATA.meta.stimuli) if (s.type === 'Clip') counts[s.condition_hash] = (counts[s.condition_hash] || 0) + 1;
  const repeated = Object.entries(counts).filter(([, n]) => n >= 3).sort((a,b) => b[1]-a[1]);
  repeated.forEach(([hash, n], i) => {
    const epochs = DATA.meta.stimuli.filter(s => s.type === 'Clip' && s.condition_hash === hash);
    const type = epochs[0].short_movie_name;
    const option = document.createElement('option'); option.value = hash;
    option.textContent = `${type} · ${n}× · ${timeString(epochs[0].start_time)}`;
    $('condition').appendChild(option);
  });
  if (!repeated.length) {
    const option = document.createElement('option'); option.textContent = 'No repeated Clip condition in this scan'; $('condition').appendChild(option);
  }
}

function updateSummary() {
  $('kCells').textContent = DATA.cells.length;
  $('kNodes').textContent = fmt(DATA.cells.reduce((n, c) => n + c.nodes, 0), 0);
  $('kDuration').textContent = `${fmt(DATA.meta.durationSeconds / 60, 1)} min`;
  $('kRate').textContent = `${fmt(DATA.meta.medianSamplingHz, 2)} Hz median · true timestamps`;
  $('kStim').textContent = DATA.meta.stimuli.length;
}

function setCompartment(type) {
  compartment = type;
  for (const [id, t] of [['allComp','all'],['dendComp','dendrite'],['axonComp','axon']]) $(id).classList.toggle('active', type === t);
  for (const c of cells) {
    c.group.getObjectByName('dendrite').visible = type !== 'axon';
    c.group.getObjectByName('axon').visible = type !== 'dendrite';
  }
}

function selectCell(i) {
  selected = i; state.selected = i;
  DATA.cells.forEach((c, j) => {
    $(`select-${j}`).classList.toggle('selected', j === i);
    const cj = cells[j];
    const active = i < 0 || i === j;
    cj.mats.dendrite.opacity = active ? .86 : .1;
    cj.mats.axon.opacity = active ? .75 : .07;
    cj.soma.material.opacity = active ? 1 : .2;
    cj.soma.material.transparent = !active;
    cj.halo.visible = active;
  });
  if (i >= 0) {
    const c = DATA.cells[i];
    $('sceneTitle').textContent = `Cell ${i+1} · nucleus ${c.nucleusId}`;
    $('sceneDetail').textContent = `${fmt(c.nodes,0)} skeleton nodes · ROI ${c.maskId} · soma fluorescence`;
    $('cellMeta').innerHTML = `<span>EM root <b class="mono" style="font-size:10px">${c.rootId}</b></span><span>Recording <b>unit ${c.unitId} · field 8 · mask ${c.maskId}</b></span><span>Match residual <b>${fmt(c.coRegistrationResidualUm, 2)} µm</b></span><span>Proofread <b>dendrites + axon extended</b></span><span>Scan delay <b>${c.scanDelayMs} ms</b></span>`;
    $('repeatCell').value = String(i);
  } else {
    $('sceneTitle').textContent = 'All four reconstructed cells';
    $('sceneDetail').textContent = 'brightness = soma fluorescence · not propagation';
    $('cellMeta').innerHTML = '<span>Select a cell for its IDs, match residual and proofreading status.</span>';
  }
  updateFrameVisuals(); drawRepeats();
  resetCamera();
}

function resetCamera() {
  const objects = selected >= 0 ? [cells[selected].group] : cells.map(c => c.group);
  const bounds = new THREE.Box3(); objects.forEach(o => bounds.union(new THREE.Box3().setFromObject(o)));
  const centre = bounds.getCenter(new THREE.Vector3()), size = bounds.getSize(new THREE.Vector3());
  controls.target.copy(centre);
  camera.position.copy(centre).add(new THREE.Vector3(size.x * .48, size.y * .62, size.z * 1.3));
  fitCameraToBounds(bounds);
  controls.update();
  controls.saveState();
}

function fitCameraToBounds(bounds) {
  const centre = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3());
  const direction = camera.position.clone().sub(centre).normalize();
  const vertical = size.y / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)));
  const horizontal = size.x / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.aspect);
  const depth = size.z * .65 + Math.max(vertical, horizontal) * 1.16;
  camera.position.copy(centre).addScaledVector(direction, Math.max(50, depth));
  controls.target.copy(centre);
  camera.near = Math.max(.1, depth / 1000);
  camera.far = Math.max(30000, depth * 10);
  camera.updateProjectionMatrix();
}

function frameAtTime(t) {
  const ts = DATA.meta.timestamps;
  let lo = 0, hi = ts.length - 1;
  while (lo < hi) { const mid = Math.ceil((lo + hi) / 2); if (ts[mid] <= t) lo = mid; else hi = mid - 1; }
  return lo;
}

function firstFrameAtOrAfter(t) {
  const ts=DATA.meta.timestamps;
  let lo=0,hi=ts.length-1;
  while(lo<hi){const m=Math.floor((lo+hi)/2);if(ts[m]<t)lo=m+1;else hi=m;}
  return lo;
}

function seekTime(t) { seekFrame(frameAtTime(clamp(t, 0, DATA.meta.timestamps.at(-1)))); }
function seekFrame(i) {
  frame = clamp(Math.round(i), 0, DATA.meta.sampleCount - 1);
  state.frame = frame;
  const t = DATA.meta.timestamps[frame];
  $('timeSlider').value = String(t / DATA.meta.timestamps.at(-1) * 1000);
  $('timeReadout').textContent = `${timeString(t)} / ${timeString(DATA.meta.timestamps.at(-1))}`;
  updateFrameVisuals(); drawCharts();
  lastDrawnFrame = frame;
}

let lastDrawnFrame = -1;

function updateFrameVisuals() {
  state.values = [];
  DATA.cells.forEach((c, i) => {
    const raw = c.fluorescence[frame]; state.values.push(raw);
    const intensity = $('normalize').checked ? clamp((raw - cells[i].p05) / Math.max(1e-9, cells[i].p95 - cells[i].p05)) : clamp((raw + 100) / 300);
    cells[i].mats.dendrite.color.copy(cells[i].base).lerp(cells[i].color, .25 + .7 * intensity);
    cells[i].mats.axon.color.set('#a58395').lerp(cells[i].color, .25 + .7 * intensity);
    cells[i].soma.material.emissiveIntensity = .2 + intensity * 1.9;
    cells[i].halo.material.opacity = .03 + intensity * .22;
    cells[i].halo.scale.setScalar(.75 + intensity * .55);
  });
  const i = selected >= 0 ? selected : 0;
  document.querySelector('.control-section .control-label').textContent = selected >= 0 ? `Cell ${selected+1} · live measurement` : 'Cell 1 · preview measurement';
  $('currentValue').textContent = `${fmt(state.values[i], 2)}${selected < 0 ? ' · C1' : ''}`;
  const stimuli = DATA.meta.stimuli.filter(s => s.start_time <= DATA.meta.timestamps[frame] && s.stop_time >= DATA.meta.timestamps[frame]);
  const stim = stimuli.at(-1);
  state.stimulus = stim || null;
  if (stim) {
    $('stimType').textContent = stim.type;
    $('stimDetail').textContent = stim.type === 'Clip' ? `${stim.short_movie_name} · ${fmt(DATA.meta.timestamps[frame] - stim.start_time,1)} s into a ${stim.duration}s clip` : stim.type === 'Monet2' ? 'oriented/directional noise · 16 directions' : 'parametric phase movie · 4 Hz';
  } else {
    $('stimType').textContent = 'No epoch'; $('stimDetail').textContent = 'outside a labelled stimulus interval';
  }
}

function animate(now) {
  requestAnimationFrame(animate);
  if (playing) {
    const dt = Math.min(.2, (now - lastTick) / 1000); lastTick = now;
    accumulator += dt * speed;
    const t = DATA.meta.timestamps[frame] + accumulator;
    const next = frameAtTime(t);
    if (next !== frame) {
      accumulator = 0;
      if (next >= DATA.meta.sampleCount - 1) { playing = false; state.playing = false; $('play').textContent = '▶ Play'; }
      seekFrame(next);
    }
  }
  controls.update();
  renderer.render(scene, camera);
  updateScaleBar();
  if (frame !== lastDrawnFrame) {
    drawCharts();
    lastDrawnFrame = frame;
  }
}

function updateScaleBar() {
  const depth = Math.max(.001, camera.position.distanceTo(controls.target));
  const height = $('scene').clientHeight;
  const worldPerPixel = 2 * depth * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / height;
  const px = Math.min($('scene').clientWidth * .32, 100 / worldPerPixel);
  $('scaleLabel').style.width = `${Math.max(24, px)}px`;
  $('scaleLabel').style.borderTop = '2px solid #a2b5c3';
  $('scaleLabel').style.paddingTop = '4px';
  const label = $('scaleLabel');
  if (px < 24) {
    label.style.width = 'auto'; label.style.borderTop = '0';
    label.textContent = '100 µm · target plane (off-scale)';
  } else {
    label.style.width = `${px}px`; label.style.borderTop = '2px solid #a2b5c3';
    label.textContent = '100 µm · target plane';
  }
  state.scalePixels = px;
  state.scaleWorldPerPixel = worldPerPixel;
  state.compartments = cells.map(c => ({ dendrite: c.group.getObjectByName('dendrite').visible, axon: c.group.getObjectByName('axon').visible }));
  state.playSpeed = speed;
  state.normalize = $('normalize').checked;
  state.chartWindow = windowSeconds;
}

function chartSetup(canvas, height) {
  const rect = canvas.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(rect.width * dpr); canvas.height = Math.round(height * dpr);
  const ctx = canvas.getContext('2d'); ctx.scale(dpr, dpr);
  const w = rect.width, h = height;
  ctx.clearRect(0, 0, w, h);
  ctx.font = '11px ui-monospace, monospace'; ctx.lineWidth = 1;
  return { ctx, w, h, left: 55, right: 14, top: 20, bottom: 32 };
}
function visibleWindow() {
  const ts = DATA.meta.timestamps;
  const t = ts[frame];
  if (windowSeconds === Infinity) return [ts[0], ts.at(-1)];
  return [Math.max(ts[0], t - windowSeconds * .22), Math.min(ts.at(-1), t + windowSeconds * .78)];
}
function xFor(t, start, end, left, width) { return left + (t - start) / (end - start) * width; }
function drawAxes(g, start, end, yLabel) {
  const { ctx, w, h, left, right, top, bottom } = g;
  const width = w - left - right;
  ctx.strokeStyle = '#314655'; ctx.fillStyle = '#8ba2b4'; ctx.textAlign = 'left';
  for (let i=0;i<=4;i++) {
    const t=start+(end-start)*i/4, x=xFor(t,start,end,left,width);
    ctx.beginPath();ctx.moveTo(x,top);ctx.lineTo(x,h-bottom);ctx.stroke();
    ctx.fillText(axisTimeString(t),x-16,h-11);
  }
  const axisLabel = w < 400 ? (yLabel.includes('independent') ? 'fluorescence · archive units' : yLabel) : yLabel;
  ctx.fillStyle='#a1b4c3';ctx.fillText(axisLabel,left,12);
}
function epochColor(type) { return type === 'Clip' ? '#4a7e8a' : type === 'Monet2' ? '#695882' : '#80664b'; }
function drawStimulusBands(g,start,end) {
  const {ctx,w,h,left,right,top,bottom}=g,width=w-left-right;
  for (const s of DATA.meta.stimuli) {
    if (s.stop_time<start||s.start_time>end) continue;
    const x=xFor(Math.max(start,s.start_time),start,end,left,width);
    const x2=xFor(Math.min(end,s.stop_time),start,end,left,width);
    ctx.fillStyle=epochColor(s.type)+'35';ctx.fillRect(x,top,Math.max(1,x2-x),h-top-bottom);
  }
}
function drawCursor(g,start,end) {
  const {ctx,w,h,left,right,top,bottom}=g;
  const x=xFor(DATA.meta.timestamps[frame],start,end,left,w-left-right);
  if(x<left||x>w-right)return;
  ctx.strokeStyle='#f6c86f';ctx.lineWidth=1.4;ctx.beginPath();ctx.moveTo(x,top);ctx.lineTo(x,h-bottom);ctx.stroke();
}

function drawCharts() {
  if (!DATA || !cells.length) return;
  const [start,end]=visibleWindow();
  const g=chartSetup($('traces'),220);drawStimulusBands(g,start,end);drawAxes(g,start,end,'fluorescence · archive units · independent row scales');
  const i0=frameAtTime(start),i1=frameAtTime(end),{ctx,w,h,left,right,top,bottom}=g,width=w-left-right;
  const rowH=(h-top-bottom)/DATA.cells.length;
  const traceScales=[];
  DATA.cells.forEach((c,i)=>{
    const vals=c.fluorescence.slice(i0,i1+1),p05=percentile(vals,.02),p95=percentile(vals,.98);
    traceScales.push([p05,p95]);
    const y0=top+i*rowH+rowH*.86, span=rowH*.65;
    ctx.fillStyle=c.color;ctx.textAlign='left';ctx.fillText(`C${i+1}`,6,y0-span*.55);
    ctx.strokeStyle=c.color;ctx.globalAlpha=selected<0||selected===i?.95:.28;ctx.lineWidth=1;ctx.beginPath();
    const pixels=tracePixels(c,i0,i1,start,end,left,width,[p05,p95],y0,span);
    pixels.forEach((p,j)=>{if(j===0)ctx.moveTo(p.x,p.y);else ctx.lineTo(p.x,p.y);});
    ctx.stroke();ctx.globalAlpha=1;
    if(selected===i){ctx.fillStyle='#dceaf2';ctx.fillText(fmt(c.fluorescence[frame],1),w-right-32,top+i*rowH+rowH*.45);}
  });
  drawCursor(g,start,end);
  $('traceCaption').textContent=`C1–C4 correspond to the four cell buttons above. Each row has its own 2nd–98th-percentile display range in the visible window (not a shared y-axis); archived values are not z-scored. Min/max extremes are preserved when downsampling.`;
  lastChartView = { start, end, i0, i1, traceScales, traceExtremes: DATA.cells.map((c,i) => tracePixels(c,i0,i1,start,end,left,width,traceScales[i],top+i*rowH+rowH*.86,rowH*.65).filter(p=>p.extreme)) };
  const tg=chartSetup($('treadmill'),170);drawStimulusBands(tg,start,end);drawAxes(tg,start,end,'treadmill · m/s');
  const tt=DATA.meta.treadmill.timestamps,tv=DATA.meta.treadmill.velocity;
  let lo=0,hi=tt.length-1;while(lo<hi){const m=Math.ceil((lo+hi)/2);if(tt[m]<start)lo=m;else hi=m-1;}const a=lo;
  lo=0;hi=tt.length-1;while(lo<hi){const m=Math.ceil((lo+hi)/2);if(tt[m]<=end)lo=m;else hi=m-1;}const b=lo;
  let max=.05;
  for(let i=a;i<=b;i++) max=Math.max(max,Math.abs(tv[i]));
  const {ctx:tc,w:tw,h:th,left:tl,right:tr,top:ttop,bottom:tb}=tg;
  const yForVelocity=v=>ttop+(1-(v+max)/(2*max))*(th-ttop-tb);
  const zeroY=yForVelocity(0);
  tc.strokeStyle='#6f879a';tc.beginPath();tc.moveTo(tl,zeroY);tc.lineTo(tw-tr,zeroY);tc.stroke();
  tc.fillStyle='#a1b4c3';tc.fillText('0',6,zeroY+4);
  tc.strokeStyle='#93b5d5';tc.lineWidth=1;tc.beginPath();const stride=Math.max(1,Math.floor((b-a)/1200));
  for(let i=a;i<=b;i+=stride){const x=xFor(tt[i],start,end,tl,tw-tl-tr),y=yForVelocity(tv[i]);if(i===a)tc.moveTo(x,y);else tc.lineTo(x,y);}tc.stroke();
  tc.fillStyle='#a1b4c3';tc.fillText(`signed velocity · ±${fmt(max,2)} m/s`,tl,th-tb-6);
  drawCursor(tg,start,end);
  drawRepeats();
}

function tracePixels(c,i0,i1,start,end,left,width,scale,y0,span){
  const points=[];
  const buckets=Math.min(i1-i0+1,900);
  const stride=(i1-i0)/buckets;
  for(let b=0;b<buckets;b++){
    const a=i0+Math.floor(b*stride),z=i0+Math.min(i1-i0+1,Math.floor((b+1)*stride));
    if(z<=a)continue;
    let lo=a,hi=a;
    for(let j=a+1;j<z;j++){
      if(c.fluorescence[j]<c.fluorescence[lo])lo=j;
      if(c.fluorescence[j]>c.fluorescence[hi])hi=j;
    }
    const ids=[...new Set([a,lo,hi,z-1])].sort((a,b)=>a-b);
    ids.forEach(j=>points.push({frame:j,x:xFor(DATA.meta.timestamps[j],start,end,left,width),y:y0-clamp((c.fluorescence[j]-scale[0])/Math.max(1e-9,scale[1]-scale[0]))*span,value:c.fluorescence[j],extreme:j===lo||j===hi}));
  }
  return points;
}

function drawRepeats() {
  if (!DATA || !$('condition').options.length) return;
  const hash=$('condition').value, cellIndex=Number($('repeatCell').value||0), c=DATA.cells[cellIndex];
  const trials=DATA.meta.stimuli.filter(s=>s.type==='Clip'&&s.condition_hash===hash);
  const g=chartSetup($('repeats'),170),{ctx,w,h,left,right,top,bottom}=g;
  if(!trials.length){
    ctx.fillStyle='#a1b4c3';ctx.fillText('No repeated natural-movie conditions in this scan.',left,50);
    $('repeatCaption').textContent='No Clip condition with at least three trials is available in this scan.';
    $('repeatAnalysis').textContent='The main trace panel still contains the complete archived fluorescence for every cell.';
    lastRepeatView=null;return;
  }
  const ts=DATA.meta.timestamps, traces=trials.map(s=>{
    const a=firstFrameAtOrAfter(s.start_time),b=frameAtTime(s.stop_time);
    return {a,b,values:c.fluorescence.slice(a,b+1),times:ts.slice(a,b+1).map(t=>t-ts[a]),start:s.start_time};
  });
  const all=traces.flatMap(t=>t.values),lo=percentile(all,.01),hi=percentile(all,.99);
  ctx.fillStyle='#a1b4c3';ctx.textAlign='left';ctx.fillText(w < 400 ? 'fluorescence · archive units' : 'fluorescence · archive units · 1st–99th pct',left,12);
  const nCommon=Math.min(...traces.map(t=>t.values.length));
  const meanTimes=traces[0].times.slice(0,nCommon);
  const duration=meanTimes.at(-1);
  for(let t=0;t<=duration;t+=2){const x=left+t/duration*(w-left-right);ctx.beginPath();ctx.moveTo(x,top);ctx.lineTo(x,h-bottom);ctx.stroke();ctx.fillText(`${t}s`,x-8,h-11);}
  ctx.strokeStyle='#8299ab';ctx.beginPath();ctx.moveTo(left,h-bottom);ctx.lineTo(w-right,h-bottom);ctx.stroke();
  ctx.fillStyle='#a1b4c3';ctx.fillText(fmt(hi,1),6,top+9);ctx.fillText(fmt(lo,1),6,h-bottom);
  const colors=['#7894ad','#90b9c1','#d4b18c','#c98d9e','#b3a5db','#8db69c','#d5a9c7','#a5a4b1','#bec888','#a8bdd9'];
  traces.forEach((t,i)=>{ctx.strokeStyle=colors[i%colors.length];ctx.globalAlpha=.78;ctx.lineWidth=1.1;ctx.beginPath();t.values.slice(0,nCommon).forEach((v,j)=>{const x=left+t.times[j]/duration*(w-left-right),y=h-bottom-clamp((v-lo)/Math.max(1e-9,hi-lo))*(h-top-bottom);if(j===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();});ctx.globalAlpha=1;
  const avg=traces[0].values.slice(0,nCommon).map((_,j)=>{const vals=traces.map(t=>t.values[j]);return vals.reduce((a,b)=>a+b,0)/vals.length;});
  ctx.strokeStyle='#f6c86f';ctx.lineWidth=2;ctx.beginPath();avg.forEach((v,j)=>{const x=left+meanTimes[j]/duration*(w-left-right),y=h-bottom-clamp((v-lo)/Math.max(1e-9,hi-lo))*(h-top-bottom);if(j===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();
  const mean=avg.reduce((a,b)=>a+b,0)/avg.length;
  const cors=traces.map(t=>pearson(t.values.slice(0,avg.length),avg));
  $('repeatCaption').textContent=`${trials.length} trials of ${trials[0].short_movie_name} · Cell ${cellIndex+1}, nucleus ${c.nucleusId}. Gold = unsmoothed trial average; colors = individual trials. Frame 0 of each aligned trial is the first recorded frame at or after the archived stimulus start.`;
  $('repeatAnalysis').textContent=`Range in this panel: ${fmt(lo,1)} to ${fmt(hi,1)} archive units. ${nCommon} common aligned frames per trial; no endpoint extension or interpolation. Correlation with the displayed average: ${cors.map(x=>fmt(x,2)).join(', ')}. These correlations include each trial in its own average and are descriptive, not an Oracle reliability score.`;
  lastRepeatView={hash,cellIndex,trialStarts:traces.map(t=>t.start),trialLengths:traces.map(t=>t.values.length),commonFrames:nCommon,average:avg,correlations:cors,lo,hi,condition:trials[0].condition_hash};
}
function pearson(a,b){const n=Math.min(a.length,b.length);if(n<3)return NaN;const x=a.slice(0,n),y=b.slice(0,n),mx=x.reduce((s,v)=>s+v,0)/n,my=y.reduce((s,v)=>s+v,0)/n;let num=0,dx=0,dy=0;for(let i=0;i<n;i++){num+=(x[i]-mx)*(y[i]-my);dx+=(x[i]-mx)**2;dy+=(y[i]-my)**2;}return num/Math.sqrt(dx*dy);}
function seekFromChart(e,canvas){const r=canvas.getBoundingClientRect(),x=e.clientX-r.left,[start,end]=visibleWindow();const left=55,right=14;seekTime(start+clamp((x-left)/(r.width-left-right))*(end-start));}

init();
