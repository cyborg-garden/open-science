const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
import fs from 'node:fs';
import assert from 'node:assert/strict';
const OUT=process.env.MICRONS_QA_OUT || new URL('../microns-qa/', import.meta.url).pathname;fs.mkdirSync(OUT,{recursive:true});
const FILE=process.env.MICRONS_OFFLINE_FILE || new URL('../neuroviz-microns-mobile.html', import.meta.url).pathname;
const SOURCE=process.env.MICRONS_DECODED_JSON || new URL('../microns_site/data/dataset.decoded.json', import.meta.url).pathname;
const browser=await chromium.launch({headless:true});
const results={file:FILE,networkBlocked:true,cases:{},errors:[]};
for(const [name,viewport] of [['desktop',{width:1440,height:1000}],['mobile',{width:390,height:844}]]){
 const context=await browser.newContext({viewport,deviceScaleFactor:1,offline:true});
 const page=await context.newPage();const errors=[],blocked=[];
 page.on('pageerror',e=>errors.push(e.stack||e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
 await page.route(/^https?:\/\//,route=>{blocked.push(route.request().url());return route.abort('internetdisconnected');});
 await page.goto(new URL(`file://${FILE}`).href,{waitUntil:'load',timeout:90000});
 await page.waitForFunction(()=>window.__microns?.state.loaded,null,{timeout:90000});
 const source=JSON.parse(fs.readFileSync(SOURCE,'utf8'));
 const embedded=await page.evaluate(()=>window.__microns.data);
 const { createHash } = await import('node:crypto');
 const numericData = d => ({meta:{...d.meta,stimuli:d.meta.stimuli},cells:d.cells.map(c=>({...c,swc:undefined}))});
 assert.deepEqual(numericData(embedded),numericData(source),'offline decoded metadata and fluorescence exactly equal served payload');
 const swcRows = text => text.trim().split(/\r?\n/).filter(Boolean).map(line=>line.trim().split(/\s+/).map(Number));
 assert.deepEqual(embedded.cells.map(c=>swcRows(c.swc)),source.cells.map(c=>swcRows(c.swc)),'offline SWC numeric rows equal served reconstructions');
 assert.equal(await page.locator('#error').isVisible(),false);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth),0);
 const initial=await page.evaluate(()=>({cells:window.__microns.data.cells.length,frames:window.__microns.data.cells.map(c=>c.fluorescence.length),nodes:window.__microns.cells.map(c=>c.nodes),conditions:document.querySelectorAll('#condition option').length}));
 const expectedNodes=source.cells.map(c=>c.nodes);assert.equal(expectedNodes.reduce((a,b)=>a+b,0),49792);
 assert.deepEqual(initial,{cells:4,frames:[40000,40000,40000,40000],nodes:expectedNodes,conditions:6});
 await page.screenshot({path:`${OUT}/offline-${name}-default.png`,fullPage:true});
 await page.locator('#select-3').click();assert.equal(await page.evaluate(()=>window.__microns.state.selected),3);
 await page.locator('#timeSlider').fill('500');await page.waitForTimeout(80);
 const mid=await page.evaluate(()=>({frame:window.__microns.state.frame,values:window.__microns.state.values.slice(),source:window.__microns.data.cells.map(c=>c.fluorescence[window.__microns.state.frame])}));assert.deepEqual(mid.values,mid.source);assert(mid.frame>0&&mid.frame<39999);
 await page.locator('#play').click();await page.waitForTimeout(250);await page.locator('#play').click();assert((await page.evaluate(()=>window.__microns.state.frame))>mid.frame);
 await page.locator('#windowSize').selectOption('full');await page.waitForTimeout(100);
 assert.equal(await page.evaluate(()=>window.__microns.state.chartWindow),Infinity);
 for(const [id,d,a] of [['dendComp',true,false],['axonComp',false,true],['allComp',true,true]]){
   await page.locator(`#${id}`).click();await page.waitForTimeout(40);const states=await page.evaluate(()=>window.__microns.cells.map(c=>[c.group.getObjectByName('dendrite').visible,c.group.getObjectByName('axon').visible]));states.forEach(s=>assert.deepEqual(s,[d,a]));
 }
 await page.locator('#condition').selectOption({index:5});await page.locator('#repeatCell').selectOption('2');
 const repeat=await page.evaluate(()=>window.__microns.repeatView());assert.equal(repeat.trialStarts.length,10);assert.equal(repeat.cellIndex,2);assert.equal(repeat.average.length,repeat.commonFrames);
 for(const id of ['methods','sources','embedded-data','embedded-provenance']){await page.locator(`#${id} summary`).click();assert.equal(await page.locator(`#${id}`).evaluate(e=>e.open),true);await page.locator(`#${id} summary`).click();}
 await page.locator('#showAll').click();await page.locator('#timeSlider').fill('0');await page.locator('#windowSize').selectOption('300');
 await page.screenshot({path:`${OUT}/offline-${name}-tested.png`,fullPage:true});
 assert.deepEqual(errors,[],`offline ${name} errors`);assert.deepEqual(blocked,[],'offline artifact requested no HTTP resources');
 results.cases[name]={initial,offline:true,httpRequests:blocked,errors,overflow:0,playbackAdvanced:true,repeatTrials:10,embeddedDataStructuralEquality:true};await context.close();
}
fs.writeFileSync(`${OUT}/offline-results.json`,JSON.stringify(results,null,2));console.log(JSON.stringify({passed:true,cases:results.cases},null,2));await browser.close();
