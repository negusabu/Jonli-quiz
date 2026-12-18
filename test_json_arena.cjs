const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const base=process.env.ARENA_URL||"http://127.0.0.1:8142";
const fixture=path.join(__dirname,"tests/arena/mixed.json");
const files=process.argv.slice(2).map(f=>path.resolve(f));
if(!files.length)files.push(fixture);
if(new URL(base).hostname!=="127.0.0.1")assert.deepEqual(files,[fixture]);
const modes=["kahoot","jeopardy","auction","classic_test","manual","bomb","millionaire"];
const failed=[];
async function check(b,mode,k){
 const p=await b.newPage({...(process.env.MOBILE?{viewport:{width:390,height:844},isMobile:true,hasTouch:true}:{viewport:{width:1920,height:1080}}),reducedMotion:"reduce"});
 const errors=[];
 p.setDefaultTimeout(12000);
 p.on("pageerror",e=>errors.push(e.name+" "+e.message.slice(0,65)));
 p.on("console",e=>{if(e.type()==="error")errors.push("console error")});
 p.on("dialog",async d=>{errors.push(d.message().slice(0,75));await d.dismiss()});
 p.on("response",r=>{if(r.status()>=400)errors.push(r.status()+" "+new URL(r.url()).pathname)});
 await p.route("**/*",r=>{
   const req=r.request(),url=new URL(req.url());
   if(url.origin!==base)return r.fulfill({status:200,body:""});
   if(req.method()==="POST"&&url.pathname!=="/api/action"){
     if(url.pathname.includes("generate"))errors.push("unexpected generation");
     return r.fulfill({status:200,json:{ok:true}});
   }
   return r.continue();
 });
 const click=async s=>{await p.locator(s).first().click();await p.waitForFunction(()=>!liveBusy)};
 const upload=async file=>{
   const [chooser]=await Promise.all([p.waitForEvent("filechooser"),p.click("#arena-upload")]);
   await chooser.setFiles(file);
   await p.waitForFunction(()=>!document.querySelector("#manual-live").disabled&&document.querySelector("#manual-msg").textContent.length>0);
 };
 let i=0;
 try{
  const id="Q"+require("node:crypto").randomBytes(4).toString("hex").slice(0,7);
  await p.goto(base+"/?room="+id,{timeout:80000});
  await p.waitForSelector("#live-stage .j-cell");
  await click(mode==="manual"?"#btn-manual-toggle":'[data-mode="'+mode+'"]');
  if(mode==="kahoot"){
    for(let repeat=0;repeat<2;repeat++){
      await upload(path.join(__dirname,"tests/arena/invalid.json"));
      assert.match(await p.innerText("#manual-msg"),/1-savol/);
    }
  }
  const file=files[k%files.length];
  const rows=JSON.parse(fs.readFileSync(file,"utf8").replace(/^\uFEFF/,""));
  await upload(file);
  await p.waitForFunction(n=>document.querySelectorAll("#manual-list .manual-item").length===n,rows.length);
  assert.equal(await p.locator("#manual-list .answer-key").count(),rows.length);
  assert.equal(await p.inputValue("#manual-mode"),mode==="manual"?"classic_test":mode);
  await p.fill("#manual-teams","Atlas, Ipak");
  await p.fill("#manual-seconds","20");
  await click("#manual-live");
  await click("#btn-fullscreen");
  await p.waitForFunction(()=>!!document.fullscreenElement);
  assert.equal(await p.innerText("#live-room-code"),"#"+id);
  assert.deepEqual(await p.locator(".team-name").allTextContents(),["Atlas","Ipak"]);
  const scores=[0,0],visited=new Set();
  const board=mode==="jeopardy"||mode==="auction";
  const root=board?"#live-modal ":"#live-stage ";
  for(;i<rows.length;i++){
   if(board)await click(".j-cell:not(:disabled)");
   const title=await p.innerText(root+"h2");
   const row=rows.find(r=>r.q.trim()===title.trim());
   assert.ok(row&&!visited.has(title),"question order or repeat");
   visited.add(title);
   assert.match(await p.innerText(root+"[data-clock]"),/\d+ s/);
   assert.equal(await p.locator(root+".opt-btn").count(),row.opts.length);
   const right=i!==1||!row.opts.length;
   if(row.opts.length){
     const choice=right?row.c:(row.c+1)%row.opts.length;
     await click(root+'[data-choice="'+choice+'"]');
     assert.equal(await p.locator(root+".correct").getAttribute("data-choice"),String(row.c));
     assert.equal(await p.locator(root+".wrong").count(),right?0:1);
   }else{
     await click(board?"#btn-modal-reveal":"[data-reveal]");
     assert.ok((await p.innerText(root+".modal-answer-box")).includes(row.ans));
     await click(root+'[data-credit="'+i%2+'"]');
   }
   if(right)scores[i%2]+=row.pts;
   assert.deepEqual((await p.locator(".team-score").allTextContents()).map(Number),scores);
   await click(board?"#btn-modal-reveal":i===rows.length-1?"[data-finish]":'[data-index="'+(i+1)+'"]');
  }
  await p.waitForSelector("[data-finished]");
  assert.ok((await p.innerText("[data-finished]")).includes(String(Math.max(...scores))));
  if(mode==="kahoot"){
    await click("#btn-fullscreen");
    await upload(fixture);
    await p.fill("#manual-seconds","2");
    await click("#manual-live");
    await p.waitForSelector("#live-stage .modal-answer-box");
    assert.match(await p.innerText("#live-stage .modal-answer-box"),/Vaqt tugadi/);
    assert.deepEqual(await p.locator(".team-score").allTextContents(),["0","0"]);
    assert.equal(await p.locator("#live-stage .opt-btn:enabled").count(),0);
  }
  assert.deepEqual(errors,[]);
  console.log("PASS",mode,rows.length,scores,"JSON / fullscreen / score / finish");
 }catch(e){
  console.error("FAIL",mode,i,errors,String(e).slice(0,245));
  failed.push(mode);
 }finally{await p.close()}
}
(async()=>{
 const b=await chromium.launch({executablePath:process.env.QA_CHROMIUM||undefined});
 try{
   const parallel=base.startsWith("http://127.")?7:2;
   for(let j=0;j<modes.length;j+=parallel)await Promise.all(modes.slice(j,j+parallel).map((m,i)=>check(b,m,j+i)));
   if(failed.length)process.exitCode=1;
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
