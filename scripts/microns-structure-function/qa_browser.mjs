const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
import fs from 'node:fs';

const TEST_ROOT=process.env.MICRONS_TEST_ROOT;
if(!TEST_ROOT)throw new Error('Set MICRONS_TEST_ROOT to the local dashboard URL before running browser QA.');
const OUT=process.env.MICRONS_QA_OUT || new URL('../microns-qa/', import.meta.url).pathname;
fs.mkdirSync(OUT,{recursive:true});
const browser = await chromium.launch({ headless: true });
const results = {};
for (const [name, viewport] of [['desktop', {width:1440,height:1000}], ['mobile', {width:390,height:844}]]) {
  const page = await browser.newPage({viewport, deviceScaleFactor:1});
  const errors=[], requests=[];
  page.on('pageerror', e=>errors.push(e.message));
  page.on('console', m=>{if(m.type()==='error')errors.push(m.text());});
  page.on('request', r=>requests.push(r.url()));
  await page.goto(TEST_ROOT, {waitUntil:'networkidle',timeout:90000});
  await page.waitForTimeout(1200);
  const initial=await page.evaluate(()=>({
    loaded:window.__microns?.state.loaded,
    error:document.getElementById('error').textContent,
    kpis:[...document.querySelectorAll('.kpi .value')].map(x=>x.textContent),
    canvas:document.querySelector('#scene').getBoundingClientRect().toJSON(),
    overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth,
    cells:window.__microns?.cells.map(c=>({nodes:c.nodes,edges:c.edges,children:c.group.children.length})),
  }));
  if(initial.loaded) {
    await page.locator('#select-0').click();
    const before=await page.evaluate(()=>window.__microns.state.values.slice());
    await page.locator('#timeSlider').fill('500');
    await page.waitForTimeout(200);
    const after=await page.evaluate(()=>({values:window.__microns.state.values.slice(),frame:window.__microns.state.frame,stimulus:window.__microns.state.stimulus}));
    await page.locator('#play').click(); await page.waitForTimeout(500); await page.locator('#play').click();
    const played=await page.evaluate(()=>window.__microns.state.frame);
    await page.locator('#dendComp').click();
    const dend=await page.evaluate(()=>window.__microns.cells.map(c=>({dendrite:c.group.getObjectByName('dendrite').visible,axon:c.group.getObjectByName('axon').visible})));
    await page.locator('#axonComp').click();
    const axon=await page.evaluate(()=>window.__microns.cells.map(c=>({dendrite:c.group.getObjectByName('dendrite').visible,axon:c.group.getObjectByName('axon').visible})));
    await page.locator('#allComp').click();
    await page.locator('#resetView').click();
    await page.locator('#normalize').uncheck();
    await page.locator('#normalize').check();
    await page.locator('#condition').selectOption({index:0});
    const repeats=await page.locator('#repeatCaption').textContent();
    results[name]={initial,before,after,played,dend,axon,repeats};
  } else results[name]={initial};
  results[name].errors=errors;results[name].requests=requests;
  await page.screenshot({path:`${OUT}/${name}-initial.png`,fullPage:true});
  await page.close();
}
fs.writeFileSync(`${OUT}/browser-results.json`,JSON.stringify(results,null,2));
console.log(JSON.stringify(results,null,2));
await browser.close();
