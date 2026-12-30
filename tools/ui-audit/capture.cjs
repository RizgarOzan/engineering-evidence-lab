// Capture real report viewports, never rendered mockups. Run from any directory.
const {chromium}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'../..');
const pages={doclab:'doclab-astra/evidence/report.html',queuefoundry:'queuefoundry-astra/index.html',framecheck:'framecheck-astra/index.html',dataforge:'dataforge-astra/evidence/run.html',signallens:'signallens-astra/demo.html',safety:'safety-eval-astra/demo/index.html',policygate:'policygate-astra/index.html',research:'research-audit-astra/evidence/report.html',edgebench:'edgebench-astra/digits/index.html'};
const digest=file=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
(async()=>{
 const options={headless:true};
 if(process.argv.includes('--bundled')){options.executablePath=await require('@sparticuz/chromium').executablePath();options.args=['--single-process','--no-zygote'];}
 if(process.env.CHROMIUM_PATH)options.executablePath=process.env.CHROMIUM_PATH;
 if(process.env.CHROMIUM_SINGLE_PROCESS==='1')options.args=['--single-process','--no-zygote'];
 const browser=await chromium.launch(options);const browserVersion=browser.version();const result=[];const dir=path.join(root,'gallery');fs.mkdirSync(dir,{recursive:true});
 try{
  const ctx=await browser.newContext({offline:true,viewport:{width:1280,height:860},deviceScaleFactor:1,reducedMotion:'reduce'});
  const page=await ctx.newPage();
  for(const [id,source] of Object.entries(pages)){
   const sourcePath=path.join(root,source);await page.goto(pathToFileURL(sourcePath).href);await page.evaluate(()=>document.fonts.ready);const filename=id+'.jpg';
   if(id==='doclab')await page.evaluate(()=>window.scrollTo(0,document.getElementById('scan').getBoundingClientRect().top+window.scrollY-150));
   await page.screenshot({path:path.join(dir,filename),type:'jpeg',quality:87,fullPage:false,animations:'disabled'});
   const runtimeAssets={};if(id==='edgebench'){for(const asset of ['screen.css','run.js','infer.js','screen.js']){const rel=path.posix.join(path.posix.dirname(source),asset);runtimeAssets[rel]=digest(path.join(root,rel));}}
   result.push({id,source,runtimeAssets,sourceSha256:digest(sourcePath),image:filename,imageSha256:digest(path.join(dir,filename)),viewport:{width:1280,height:860},state:id==='doclab'?'receipt workbench, scrolled to active scan':'default'});console.log(id+' captured');
  }
 }finally{await browser.close();}
 fs.writeFileSync(path.join(dir,'manifest.json'),JSON.stringify({browser:browserVersion,playwright:require('playwright/package.json').version,method:'Offline Chromium real report viewport, no compositing or image edits; capture only, not a measurement.',captures:result},null,2)+'\n');
})().catch(err=>{console.error(err);process.exit(1)});
