// Offline, real-browser quality checks. No external accounts or production data.
const {chromium} = require('playwright');
const axe = require('axe-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const root = path.resolve(__dirname, '../..');
const reports = ['index.html','doclab-astra/evidence/report.html','queuefoundry-astra/index.html',
 'framecheck-astra/index.html','dataforge-astra/evidence/run.html','signallens-astra/demo.html',
 'safety-eval-astra/demo/index.html','policygate-astra/index.html','research-audit-astra/evidence/report.html',
 'edgebench-astra/calibration/index.html','edgebench-astra/digits/index.html'];
const tags = ['wcag2a','wcag2aa','wcag21a','wcag21aa'];

async function actions(page, report){
 if(report.startsWith('doclab')){
  assert.equal(await page.locator('#cases option').count(),4);
  assert.equal(await page.locator('#scan').evaluate(img=>img.complete&&img.naturalWidth>0),true);
  await page.locator('#note').fill('Checked against the clean synthetic scan');
  await page.getByRole('button',{name:'Export review JSON'}).click();
  assert.match(await page.locator('#notice').innerText(),/must equal total/);
  await page.locator('#total').fill('121.52');
  const [download] = await Promise.all([page.waitForEvent('download'),page.getByRole('button',{name:'Export review JSON'}).click()]);
  const patch=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
  assert.equal(patch.case,'heldout-00-faded');
  assert.equal(patch.before.total,'21.52');
  assert.equal(patch.after.total,'121.52');
 }else if(report.startsWith('framecheck')){
  await page.getByRole('button',{name:'Tick 8, rejoin'}).click();
  assert.equal(await page.locator('#status').textContent(),'rejoin');
  assert.equal(await page.locator('#left').innerText(),await page.locator('#right').innerText());
 }else if(report.startsWith('signallens')){
  await page.getByLabel('Show regressions only').check();
  assert.equal(await page.locator('details:visible').count(),3);
  await page.getByLabel('Show regressions only').uncheck();
 }else if(report.endsWith('digits/index.html')){
  assert.equal(await page.locator('#readout').innerText(),'Label 8 → predicted 1');
  await page.locator('#sample').focus();
  await page.keyboard.press('Home');
  await page.keyboard.press('Tab');
  assert.equal(await page.locator('#readout').innerText(),'Label 0 → predicted 0');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'mask');
  await page.keyboard.press('End');
  assert.equal(await page.locator('.covered').count(),64);
  await page.getByRole('button',{name:'Restore image'}).click();
  assert.equal(await page.locator('.covered').count(),0);
 }else if(report.startsWith('safety-eval')){
  await page.locator('label[for="rate-4"]').click();
  assert.equal(await page.locator('#panel-4 strong').innerText(),'7.59%');
  assert.equal(await page.locator('section:visible').count(),1);
 }
}

async function scan(page, report, width, state){
 const size=await page.evaluate(()=>({width:innerWidth,scroll:Math.max(document.documentElement.scrollWidth,document.body.scrollWidth)}));
 assert.ok(size.scroll<=width, `${report} at ${width}px (${state}) overflows: ${size.scroll}`);
 // Evaluate the installed, pinned local engine; nothing is fetched by the reports.
 const result=await page.evaluate(async tags=>await axe.run({runOnly:{type:'tag',values:tags}}),tags);
 return {report,width,state,overflow:size.scroll>width,violations:result.violations.map(v=>({
   id:v.id,impact:v.impact,nodes:v.nodes.map(n=>n.target)})),manualReview:result.incomplete.map(x=>x.id)};
}
(async()=>{
 const options={headless:true};
 // A caller may provide a locally provisioned Chromium, e.g. in a constrained CI executor.
 if(process.argv.includes('--bundled')){
  options.executablePath=await require('@sparticuz/chromium').executablePath();
  options.args=['--single-process','--no-zygote'];
 }
 if(process.env.CHROMIUM_PATH)options.executablePath=process.env.CHROMIUM_PATH;
 if(process.env.CHROMIUM_SINGLE_PROCESS==='1')options.args=['--single-process','--no-zygote'];
 const browser=await chromium.launch(options);
 const results=[];
 try{
  const ctx=await browser.newContext({offline:true,viewport:{width:375,height:860},acceptDownloads:true});
  const page=await ctx.newPage();
  for (const width of [375,1280]){
   await page.setViewportSize({width,height:860});
   for(const report of reports){
    await page.goto(pathToFileURL(path.join(root,report)).href);
    await page.evaluate(axe.source);
    results.push(await scan(page,report,width,'default'));
    await actions(page,report);
    const details=await page.locator('details:not([open])').count();
    if(details){
     await page.evaluate(()=>{for(const d of document.querySelectorAll('details')) d.open=true});
     results.push(await scan(page,report,width,'expanded'));
    }
    // Confirm every named scroll region can receive focus.
    for(const region of await page.locator('[tabindex="0"][role="region"]:visible').all()){
     assert.equal(await region.getAttribute('tabindex'),'0');
     await region.focus();
     assert.ok(await region.evaluate(el=>document.activeElement===el));
    }
    console.log(`${width}px ${report} · verified`);
   }
  }
 }finally{await browser.close();}
 const report={axe:axe.version,playwright:require('playwright/package.json').version,results};
 if(process.env.UI_AUDIT_OUTPUT)fs.writeFileSync(process.env.UI_AUDIT_OUTPUT,JSON.stringify(report,null,2)+'\n');
 const failures=results.filter(r=>r.violations.length||r.overflow);
 assert.equal(failures.length,0,JSON.stringify(failures,null,2));
 console.log(`${results.length} rendered state scans; no overflow or detected WCAG A/AA violations. Manual review still required.`);
})().catch(e=>{console.error(e);process.exit(1)});
