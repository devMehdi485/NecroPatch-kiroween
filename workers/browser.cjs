const fs=require('node:fs'), path=require('node:path');
const {chromium}=require('playwright');
const ts=require('typescript');
const config=JSON.parse(fs.readFileSync('../fixture.json','utf8'));
const root=process.cwd();
async function observe() {
  const issues=[];
  if(config.target){
    const roots=fs.readdirSync(root,{recursive:true}).filter(x=>x.endsWith('.ts')).map(x=>path.join(root,x));
    if(!roots.length)throw Error('No TypeScript source to compile');
    const program=ts.createProgram(roots,{target:ts.ScriptTarget.ES2019,skipLibCheck:true,noEmitOnError:true,types:[]});
    const result=program.emit();
    if(result.emitSkipped)throw Error(ts.getPreEmitDiagnostics(program).map(d=>ts.flattenDiagnosticMessageText(d.messageText,' ')).slice(0,8).join('\n'));
  }
  const browser=await chromium.launch({headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
  try {
    for(const test of config.cases){
      const ctx=await browser.newContext({serviceWorkers:'block',timezoneId:'UTC',locale:'en-US'});
      const requests=[],errors=[],steps=[];
      await ctx.route('**/*',async route=>{
        const req=route.request(),u=new URL(req.url());
        if(u.origin!=='http://specimen.test'){errors.push('Unobserved external asset or service: '+u.origin);return route.abort();}
        if(u.pathname.startsWith('/api/')){
          requests.push({method:req.method(),path:u.pathname+u.search,body:req.postData()});
          return route.fulfill({contentType:'application/json',body:'{"ok":true}'});
        }
        const rel=decodeURIComponent(u.pathname).replace(/^\/+/,'');
        const file=path.resolve(root,rel);
        if(!file.startsWith(root+path.sep))return route.abort();
        const asset=rel==='vendor/jquery.js'?require.resolve((config.target?'jquery-new':'jquery-old')+'/dist/jquery.min.js'):file;
        if(!fs.existsSync(asset)||!fs.statSync(asset).isFile()){errors.push('Missing source asset: '+rel);return route.fulfill({status:404,body:'missing asset'});}
        const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.json':'application/json'}[path.extname(asset)]||'application/octet-stream';
        await route.fulfill({contentType:mime,body:fs.readFileSync(asset)});
      });
      const page=await ctx.newPage();page.setDefaultTimeout(4000);
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto('http://specimen.test/'+config.entry);
      for(const step of test.steps){
        if(step.action==='click')await page.locator(step.selector).click();
        else if(step.action==='fill')await page.locator(step.selector).fill(step.value);
        else if(step.action==='press')await page.locator(step.selector).press(step.key);
        else if(step.action!=='observe')throw Error('Unknown browser action');
        await page.waitForLoadState('networkidle');
        const dom=await page.locator(config.observe||'body').innerText();
        const state=await page.evaluate(()=>({focus:document.activeElement.id||document.activeElement.tagName,controls:[...document.querySelectorAll('input,select,textarea')].map(el=>({name:el.name,value:el.value,checked:el.checked??null}))}));
        steps.push({dom,state,requests:requests.slice(),errors:errors.slice()});
      }
      issues.push({case:test.name,steps});await ctx.close();
    }
  }finally{await browser.close()}
  process.stdout.write(JSON.stringify(issues));
}
observe().catch(e=>{console.error(e.message);process.exitCode=1});
