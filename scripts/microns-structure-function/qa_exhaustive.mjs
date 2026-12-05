const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
import fs from 'node:fs';
import assert from 'node:assert/strict';

const OUT=process.env.MICRONS_QA_OUT || new URL('../microns-qa/', import.meta.url).pathname; fs.mkdirSync(OUT,{recursive:true});
const TEST_ROOT=process.env.MICRONS_TEST_ROOT;
if(!TEST_ROOT)throw new Error('Set MICRONS_TEST_ROOT to the local dashboard URL before running browser QA.');
const browser=await chromium.launch({headless:true});
const results={source:TEST_ROOT,cases:{},errors:[]};
const mean=a=>a.reduce((x,y)=>x+y,0)/a.length;
function pearson(a,b){const ma=mean(a),mb=mean(b);let n=0,da=0,db=0;for(let i=0;i<a.length;i++){n+=(a[i]-ma)*(b[i]-mb);da+=(a[i]-ma)**2;db+=(b[i]-mb)**2;}return n/Math.sqrt(da*db);}
async function ready(page){
  await page.waitForFunction(()=>window.__microns?.state.loaded,null,{timeout:90000});
  await page.waitForTimeout(150);
  assert.equal(await page.locator('#error').isVisible(),false,'error panel hidden');
}
async function snapshot(page){return page.evaluate(()=>{
  const m=window.__microns,d=m.data;
  return {selected:m.state.selected,frame:m.state.frame,values:m.state.values,stimulus:m.state.stimulus,playing:m.state.playing,speed:m.state.playSpeed,normalize:m.state.normalize,window:m.state.chartWindow,compartments:m.state.compartments,repeat:m.repeatView(),somas:m.cells.map(c=>{const v=c.center.clone().project(m.camera);return{x:v.x,y:v.y,z:v.z};}),scale:m.state.scaleWorldPerPixel,datasetCells:d.cells.length};
});}
async function assertFrame(page){
  const s=await snapshot(page),d=await page.evaluate(()=>window.__microns.data);
  assert(s.values.every(Number.isFinite));
  d.cells.forEach((c,i)=>assert.equal(s.values[i],c.fluorescence[s.frame],`cell ${i} value at frame ${s.frame}`));
  const ts=d.meta.timestamps[s.frame],expected=d.meta.stimuli.filter(x=>x.start_time<=ts&&x.stop_time>=ts).at(-1);
  assert.equal(s.stimulus?.start_time,expected?.start_time,'stimulus matches frame');
  assert(s.somas.every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y)&&Math.abs(p.x)<=1&&Math.abs(p.y)<=1&&p.z>=-1&&p.z<=1),'all somas projected inside viewport');
  assert(s.scale>0&&Number.isFinite(s.scale),'positive physical scale');
  return s;
}
async function checkRepeats(page){
  const conditions=await page.locator('#condition option').evaluateAll(os=>os.map(o=>o.value));
  assert.equal(conditions.length,6,'six genuine repeated conditions');
  for(const hash of conditions){
    await page.locator('#condition').selectOption(hash);
    for(let ci=0;ci<4;ci++){
      await page.locator('#repeatCell').selectOption(String(ci));
      const r=await page.evaluate(()=>({view:window.__microns.repeatView(),d:window.__microns.data}));
      const v=r.view,c=r.d.cells[ci],epochs=r.d.meta.stimuli.filter(s=>s.type==='Clip'&&s.condition_hash===hash),ts=r.d.meta.timestamps;
      assert.equal(v.hash,hash);assert.equal(v.cellIndex,ci);assert.equal(v.trialStarts.length,10);assert.equal(new Set(v.trialStarts).size,10);
      const aligned=epochs.map(s=>{
        let lo=0,hi=ts.length-1;while(lo<hi){const m=Math.floor((lo+hi)/2);if(ts[m]<s.start_time)lo=m+1;else hi=m;}const a=lo;
        lo=0;hi=ts.length-1;while(lo<hi){const m=Math.ceil((lo+hi)/2);if(ts[m]<=s.stop_time)lo=m;else hi=m-1;}
        return c.fluorescence.slice(a,lo+1);
      });
      assert.deepEqual(v.trialLengths,aligned.map(x=>x.length),'trial lengths match exact source samples');
      assert.equal(v.average.length,v.commonFrames);assert.equal(v.commonFrames,Math.min(...v.trialLengths));
      for(let j=0;j<v.commonFrames;j++)assert(Math.abs(v.average[j]-mean(aligned.map(t=>t[j])))<1e-10,`mean ${hash} cell ${ci} frame ${j}`);
      for(let k=0;k<aligned.length;k++)assert(Math.abs(v.correlations[k]-pearson(aligned[k].slice(0,v.commonFrames),v.average))<1e-10,'descriptive correlation parity');
      assert(v.correlations.every(Number.isFinite));
    }
  }
  return {conditions:conditions.length,cellsPerCondition:4,checkedCombinations:conditions.length*4,trialsPerCombination:10};
}
for(const [name,viewport] of [['desktop',{width:1440,height:1000}],['mobile',{width:390,height:844}]]){
 const page=await browser.newPage({viewport,deviceScaleFactor:1});const errors=[],requests=[];
 page.on('pageerror',e=>errors.push(e.stack||e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>requests.push(r.url()));
 await page.goto(TEST_ROOT,{waitUntil:'networkidle',timeout:90000});await ready(page);
 const initial=await assertFrame(page);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth),0,'zero horizontal overflow');
 const canvas=await page.locator('#scene').evaluate(el=>({width:el.width,height:el.height,cssWidth:el.clientWidth,cssHeight:el.clientHeight}));assert(canvas.width>0&&canvas.height>0);
 await page.screenshot({path:`${OUT}/${name}-default.png`,fullPage:true});
 const expectedKpis=['4','49,792','105.9 min','464','17797 · 8/5','manual'];assert.deepEqual(await page.locator('.kpi .value').allTextContents(),expectedKpis);
 assert.equal(await page.locator('#kRate').textContent(),'6.3 Hz median · true timestamps');
 assert.equal(await page.evaluate(()=>window.__microns.data.cells.reduce((n,c)=>n+c.fluorescence.length,0)),160000);
 assert((await page.locator('.timeline .panel-head').textContent()).includes('40,000 frames per cell'));
 // Every cell selector changes identity and fits the selected morphology.
 for(let i=0;i<4;i++){await page.locator(`#select-${i}`).click();const s=await assertFrame(page);assert.equal(s.selected,i);assert.equal(await page.locator('#repeatCell').inputValue(),String(i));assert((await page.locator('#sceneTitle').textContent()).includes(String((await page.evaluate(x=>window.__microns.data.cells[x].nucleusId,i)))));}
 await page.locator('#showAll').click();assert.equal((await assertFrame(page)).selected,-1);
 await page.locator('#resetView').click();
 const beforeReset=await page.evaluate(()=>({p:window.__microns.camera.position.toArray(),t:window.__microns.controls.target.toArray()}));
 await page.locator('#select-1').click();await page.locator('#resetView').click();
 const afterReset=await page.evaluate(()=>({p:window.__microns.camera.position.toArray(),t:window.__microns.controls.target.toArray()}));assert.notDeepEqual(afterReset,beforeReset,'reset follows selected cell');
 await page.locator('#showAll').click();
 // Compartment controls must change real geometry visibility.
 for(const [id,expected] of [['dendComp',[true,false]],['axonComp',[false,true]],['allComp',[true,true]]]){
   await page.locator(`#${id}`).click();await page.waitForTimeout(60);
   const comps=await page.evaluate(()=>window.__microns.cells.map(c=>[c.group.getObjectByName('dendrite').visible,c.group.getObjectByName('axon').visible]));
   comps.forEach(c=>assert.deepEqual(c,expected));
 }
 // Brightness normalization changes material emissive intensity, without altering source values.
 await page.locator('#normalize').uncheck();await page.waitForTimeout(60);
 const rawMaterials=await page.evaluate(()=>({values:window.__microns.state.values.slice(),emission:window.__microns.cells.map(c=>c.soma.material.emissiveIntensity)}));
 await page.locator('#normalize').check();await page.waitForTimeout(60);
 const normalizedMaterials=await page.evaluate(()=>({values:window.__microns.state.values.slice(),emission:window.__microns.cells.map(c=>c.soma.material.emissiveIntensity)}));
 assert.deepEqual(rawMaterials.values,normalizedMaterials.values);assert.notDeepEqual(rawMaterials.emission,normalizedMaterials.emission);
 // All speeds must be live controls.
  const speeds=await page.locator('#speed option').evaluateAll(os=>os.map(o=>o.value));
 for(const speed of speeds){await page.locator('#speed').selectOption(speed);await page.waitForTimeout(50);assert.equal((await snapshot(page)).speed,Number(speed));}
 await page.locator('#speed').selectOption('16');
 // Scrubbing changes actual source values and stimulus synchronously.
 await page.locator('#timeSlider').fill('500');await page.waitForTimeout(60);const middle=await assertFrame(page);assert(middle.frame>0&&middle.frame<39999);
 await page.locator('#play').click();await page.waitForTimeout(300);await page.locator('#play').click();const played=await assertFrame(page);assert(played.frame>middle.frame);assert.equal(played.playing,false);
 // All window choices and click-to-seek.
 const windows=await page.locator('#windowSize option').evaluateAll(os=>os.map(o=>o.value));
 for(const w of windows){await page.locator('#windowSize').selectOption(w);await page.waitForTimeout(40);const s=await snapshot(page);assert.equal(s.window,w==='full'?Infinity:Number(w));const [a,b]=await page.evaluate(()=>window.__microns.viewWindow());assert(b>a);}
 await page.locator('#windowSize').selectOption('300');
 const box=await page.locator('#traces').boundingBox();await page.mouse.click(box.x+box.width*.8,box.y+box.height*.5);await page.waitForTimeout(60);await assertFrame(page);
 // Click a projected soma, rather than calling selectCell from the console.
 await page.locator('#showAll').click();await page.locator('#scene').scrollIntoViewIfNeeded();await page.waitForTimeout(100);
 const click=await page.evaluate(()=>{const m=window.__microns;m.controls.update();m.camera.updateMatrixWorld();const v=m.cells[2].center.clone().project(m.camera),r=document.getElementById('scene').getBoundingClientRect();return{x:r.x+(v.x+1)*r.width/2,y:r.y+(1-v.y)*r.height/2};});
 await page.mouse.click(click.x,click.y);await page.waitForTimeout(60);if((await snapshot(page)).selected!==2)console.log('RAYCAST_DIAGNOSTIC',name,JSON.stringify({click,state:await snapshot(page),element:await page.evaluate(({x,y})=>document.elementFromPoint(x,y)?.outerHTML,click)}));assert.equal((await snapshot(page)).selected,2,'raycast soma selection');
 const repeats=await checkRepeats(page);
 // Actual orbit and spin controls.
 const rotationBefore=await page.evaluate(()=>window.__microns.camera.position.toArray());await page.locator('#spinView').click();await page.waitForTimeout(220);await page.locator('#spinView').click();const rotationAfter=await page.evaluate(()=>window.__microns.camera.position.toArray());assert.notDeepEqual(rotationBefore,rotationAfter);
 // Physical scale indicator responds to zoom, with an explicit target-plane label.
 const scale0=(await snapshot(page)).scale;await page.locator('#scene').hover();await page.mouse.wheel(0,-300);await page.waitForTimeout(180);const scale1=(await snapshot(page)).scale;assert.notEqual(scale0,scale1);assert((await page.locator('#scaleLabel').textContent()).includes('target plane'));
 // Expand/collapse provenance and data/source notes.
 const detailIds=await page.locator('details[id]').evaluateAll(es=>es.map(e=>e.id));
 for(const id of detailIds){await page.locator(`#${id} summary`).click();assert.equal(await page.locator(`#${id}`).evaluate(e=>e.open),true);await page.locator(`#${id} summary`).click();}
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth),0,'zero horizontal overflow after all interactions');
 await page.locator('#showAll').click();await page.locator('#timeSlider').fill('0');await page.locator('#windowSize').selectOption('300');
 await page.screenshot({path:`${OUT}/${name}-tested.png`,fullPage:true});
 results.cases[name]={initial,canvas,repeatAudit:repeats,requests,errors,overflow:0};results.errors.push(...errors);assert.deepEqual(errors,[],`${name} browser errors`);await page.close();
}
fs.writeFileSync(`${OUT}/browser-exhaustive.json`,JSON.stringify(results,null,2));
console.log(JSON.stringify({passed:true,viewports:Object.keys(results.cases),repeatAudit:results.cases.desktop.repeatAudit,errors:results.errors},null,2));
await browser.close();
