/* Local headless Edge UI test. Uses a separate profile, never the user's tabs. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {spawn,execFileSync}=require('node:child_process');
const http=require('node:http');
const os=require('node:os');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'tmp','superadmin-review');fs.mkdirSync(out,{recursive:true});
const env=fs.readFileSync(path.join(root,'trial','.env'),'utf8');
const password=env.match(/^ADMIN_PASSWORD=(.*)$/m)?.[1].trim().replace(/^['"]|['"]$/g,'');assert(password,'Local admin password is missing');
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const profile=fs.mkdtempSync(path.join(os.tmpdir(),'prescriptoo-ui-'));
const edgePath=path.join(process.env['ProgramFiles(x86)'],'Microsoft','Edge','Application','msedge.exe');
const browser=spawn(edgePath,['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--remote-debugging-port=9337','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:'ignore'});
let ws;const pending=new Map();let id=0;const errors=[];
async function cdp(method,params={}){const request=++id;return new Promise((resolve,reject)=>{const timeout=setTimeout(()=>{pending.delete(request);reject(new Error('CDP timeout: '+method));},30000);pending.set(request,{resolve:value=>{clearTimeout(timeout);resolve(value);},reject});ws.send(JSON.stringify({id:request,method,params}));});}
async function evaluate(expression){const result=await cdp('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(result.exceptionDetails)throw new Error(result.exceptionDetails.text);return result.result?.value;}
async function until(expression,label){for(let i=0;i<100;i++){if(await evaluate(expression))return;await wait(250);}throw new Error('UI timeout: '+label);}
async function capture(name){const result=await cdp('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(path.join(out,name),Buffer.from(result.data,'base64'));}
(async()=>{
 try{
  let version;for(let i=0;i<80;i++){try{version=await(await fetch('http://127.0.0.1:9337/json/version')).json();break;}catch(_){await wait(250);}}assert(version,'Headless browser did not start');
  const tab=await(await fetch('http://127.0.0.1:9337/json/new?about:blank',{method:'PUT'})).json();ws=new WebSocket(tab.webSocketDebuggerUrl);await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});ws.onmessage=event=>{const message=JSON.parse(event.data);if(message.id){const handler=pending.get(message.id);if(handler){pending.delete(message.id);if(message.error)handler.reject(new Error(message.error.message));else handler.resolve(message.result);}}else if(message.method==='Runtime.exceptionThrown')errors.push(message.params.exceptionDetails.exception?.description||message.params.exceptionDetails.text);};
  await cdp('Runtime.enable');await cdp('Page.enable');await cdp('Network.enable');
  if(process.argv.includes('--cleanup-only')){console.log('PASS: isolated test browser launch');return;}
  const login=await new Promise((resolve,reject)=>{const req=http.request({hostname:'127.0.0.1',port:8000,path:'/api/method/login',method:'POST',headers:{Host:'central.localhost','Content-Type':'application/x-www-form-urlencoded'}},res=>{res.resume();res.on('end',()=>resolve({status:res.statusCode,cookies:res.headers['set-cookie']||[]}));});req.on('error',reject);req.end(new URLSearchParams({usr:'Administrator',pwd:password}).toString());});assert.equal(login.status,200,'Admin login failed');const sid=login.cookies.map(c=>c.match(/^sid=([^;]+)/)?.[1]).find(Boolean);assert(sid,'No session cookie');
  await cdp('Network.setCookie',{name:'sid',value:sid,domain:'central.localhost',path:'/',httpOnly:true,sameSite:'Lax'});
  await cdp('Emulation.setDeviceMetricsOverride',{width:1440,height:1050,deviceScaleFactor:1,mobile:false});
  await cdp('Page.navigate',{url:'http://central.localhost:8000/saas#overview'});
  await until(`document.querySelectorAll('#metrics .metric').length===4 && !document.getElementById('refresh').classList.contains('loading')`,'network overview');
  assert.equal(await evaluate(`document.getElementById('notice').hidden`),true,'Overview API error');
  assert.equal(await evaluate('document.body.scrollWidth<=innerWidth'),true,'Desktop horizontal overflow');
  await capture('superadmin-desktop.png');console.log('PASS: desktop overview, connected pharmacies, charts, no overflow');
  await evaluate(`const c=document.getElementById('currency');c.add(new Option('USD','USD'));c.value='USD';c.dispatchEvent(new Event('change',{bubbles:true}));c.value='BDT';c.dispatchEvent(new Event('change',{bubbles:true}));`);
  await until(`!document.getElementById('refresh').classList.contains('loading') && document.querySelectorAll('#metrics .metric-value')[3].textContent.includes('738,244')`,'rapid filter changes');
  assert.equal(await evaluate(`document.getElementById('currency').value`),'BDT');
  await evaluate(`location.hash='#stock'`);await until(`document.querySelectorAll('#report-table tbody tr').length>0`,'inventory rows');
  assert.match(await evaluate(`document.getElementById('page-info').textContent`),/482/,'Expected Pharmacy A inventory');
  await evaluate(`document.getElementById('next-page').click()`);await until(`document.getElementById('page-info').textContent.startsWith('26')`,'inventory pagination');
  await evaluate(`const input=document.getElementById('report-search');input.value="%' OR 1=1 --";input.dispatchEvent(new Event('input',{bubbles:true}));`);
  await until(`document.getElementById('report-table').textContent.includes('No matching inventory')`,'literal search');
  await evaluate(`document.getElementById('report-search').value='';document.getElementById('report-search').dispatchEvent(new Event('input',{bubbles:true}));`);
  await until(`document.querySelectorAll('#report-table tbody tr').length>0`,'inventory reset');await capture('superadmin-inventory.png');
  console.log('PASS: network inventory, pagination, literal search and reset');
  await evaluate(`location.hash='#pharmacies'`);await until(`document.querySelectorAll('.pharmacy-card').length>=4`,'pharmacy cards');
  await evaluate(`document.querySelector('.pharmacy-card .card-footer .button').click()`);await until(`document.getElementById('manage-dialog').open`,'manage pharmacy');
  assert.match(await evaluate(`document.getElementById('manage-content').textContent`),/View reports/);
  await evaluate(`document.getElementById('manage-dialog').close();document.getElementById('create-open').click()`);await until(`document.getElementById('tenant-dialog').open`,'create form');
  assert.equal(await evaluate(`document.querySelector('#tenant-form [name=pharmacy_name]').required`),true);await evaluate(`document.getElementById('tenant-dialog').close();location.hash='#billing'`);
  await until(`document.querySelectorAll('.plan-card').length>0`,'subscription plans');console.log('PASS: pharmacy management dialog, tenant creation form and billing');
  await evaluate(`location.hash='#sales'`);await until(`document.getElementById('report-title').textContent==='Sales & invoices' && !document.querySelector('#report-table .loading-state')`,'sales view');
  await evaluate(`location.hash='#medicines'`);await until(`document.getElementById('report-title').textContent==='Medicine sales' && !document.querySelector('#report-table .loading-state')`,'medicine view');
  await cdp('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await evaluate(`location.hash='#overview'`);await wait(400);
  assert.equal(await evaluate('document.body.scrollWidth<=innerWidth'),true,'Mobile horizontal overflow');await capture('superadmin-mobile.png');
  await evaluate(`document.getElementById('mobile-menu').click()`);assert.equal(await evaluate(`document.getElementById('sidebar').classList.contains('open')`),true);await evaluate(`document.getElementById('sidebar-backdrop').click()`);assert.equal(await evaluate(`document.getElementById('sidebar').classList.contains('open')`),false);
  assert.deepEqual(errors,[],'Browser JavaScript errors');console.log('PASS: sales and medicine views, mobile layout and menu, no JavaScript exceptions');
  console.log('Screenshots: tmp/superadmin-review');
 }finally{
  if(browser.exitCode===null){
   try{execFileSync('taskkill.exe',['/PID',String(browser.pid),'/T','/F'],{windowsHide:true,stdio:'ignore',timeout:10000});}
   catch(_){browser.kill();}
  }
  if(ws)ws.close();
  const target=path.resolve(profile),temp=path.resolve(os.tmpdir());
  if(path.dirname(target)!==temp||!path.basename(target).startsWith('prescriptoo-ui-'))throw new Error('Unexpected temporary browser profile path');
  const quote=value=>"'"+value.replace(/'/g,"''")+"'";
  const cleanup=`$testTarget=${quote(target)}; $tempRoot=${quote(temp)}; if ((Split-Path -Parent $testTarget) -ne $tempRoot -or (Split-Path -Leaf $testTarget) -notlike 'prescriptoo-ui-*') { throw 'Unexpected profile path' }; for ($attempt=0; $attempt -lt 8; $attempt++) { try { if (Test-Path -LiteralPath $testTarget) { Remove-Item -LiteralPath $testTarget -Recurse -Force -ErrorAction Stop }; exit 0 } catch { if ($attempt -eq 7) { throw }; Start-Sleep -Milliseconds 500 } }`;
  execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',cleanup],{windowsHide:true,stdio:'pipe',encoding:'utf8',timeout:30000});
 }
})().catch(error=>{console.error(error.message);process.exitCode=1;});
