// Run against the isolated test server. No login, generation or library writes.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const base=process.env.ARENA_URL||"http://127.0.0.1:8142";
const modes=["jeopardy","millionaire","auction","bomb","kahoot","classic_test","manual"];
const failures=[];
const upload=process.env.ARENA_UPLOAD==="1";
async function scenario(browser,mode){
  const page=await browser.newPage({viewport:{width:1920,height:1080},reducedMotion:'reduce'});
  page.setDefaultTimeout(5500);
  const errors=[], actions=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",e=>{if(e.type()==="error")errors.push(e.text().slice(0,120))});
  page.on("dialog",async d=>{
    if(d.type()==="prompt")await d.accept("A, B");
    else {errors.push(d.message());await d.dismiss()}
  });
  page.on("response",r=>{if(r.status()>=400)errors.push(r.status()+" "+new URL(r.url()).pathname)});
  await page.route("**/*",route=>{
    const req=route.request(),u=new URL(req.url());
    if(u.origin!==base)return route.fulfill({status:200,body:""});
    if(req.method()==="POST"){
      if(u.pathname!=="/api/action")return route.fulfill({status:200,json:{ok:true}});
      actions.push(req.postDataJSON().action);
    }
    return route.continue();
  });
  const click=async selector=>{
    await page.locator(selector).first().click();
    await page.waitForFunction(()=>!liveBusy);
  };
  const scores=async()=> (await page.locator(".team-score").allTextContents()).map(Number);
  const id="Q"+require("node:crypto").randomBytes(4).toString("hex").slice(0,7);
  try{
    await page.goto(base+"/?room="+id);
    await page.waitForSelector("#live-stage .j-cell");
    assert.equal(await page.innerText("#live-room-code"),"#"+id);
    await click("#btn-edit-teams");
    assert.deepEqual(await scores(),[0,0]);
    if(mode==="jeopardy"){
      await click("#btn-fullscreen");
      await page.waitForFunction(()=>!!document.fullscreenElement);
    }
    if (mode==="manual") {
      const before=actions.length;
      await click("#btn-manual-toggle");
      assert.equal(actions.length,before);
      await click("#manual-demo");
      assert.match(await page.innerText("#manual-count"),/20/);
      await page.setInputFiles("#manual-source-file",{name:"dars.csv",mimeType:"text/csv",
        buffer:Buffer.from("Savol,A,B,C,D,Javob\n2+2?,3,4,5,6,B\n3+2?,4,5,6,7,B\n4+2?,5,6,7,8,B")});
      await page.waitForFunction(()=>document.querySelector("#manual-count").textContent.startsWith("3 "));
      await click("#manual-live");
    }else {
      if(upload){
        await click("#btn-manual-toggle");
        const text=mode==="bomb";
        const rows=[0,1,2].map(i=>({q:(i+2)+"+2?",options:[3+i,4+i,5+i,6+i].map(String),answer:String(4+i)}));
        await page.setInputFiles("#manual-source-file",{
          name:text?"dars.txt":"dars.json",mimeType:text?"text/plain":"application/json",
          buffer:Buffer.from(text?rows.map(q=>[q.q,...q.options,"B"].join("|")).join("\n"):JSON.stringify({questions:rows}))});
        await page.waitForFunction(()=>document.querySelector("#manual-count").textContent.startsWith("3 "));
      }
      await click('[data-mode="'+mode+'"]');
      if(upload)await click("#manual-live");
    }
    const board=mode==="jeopardy"||mode==="auction",n=mode==="manual"||upload?3:20;
    assert.equal(await page.locator(".mode-pill.active").getAttribute("data-mode"),mode==="manual"?"classic_test":mode);
    const expected=[0,0];
    for(let i=0;i<n;i++){
      if(board)await click(".j-cell:not(:disabled)");
      const root=board?"#live-modal":"#live-stage";
      const q=await page.evaluate(()=>{
        const {data,active:a}=APP.roomState;
        return data.questions?data.questions[a.q_index]:data.categories[a.cat_idx].questions[a.q_idx];
      });
      assert.equal(await page.innerText(root+" h2"),q.q);
      assert.equal(await page.locator(root+" .opt-btn").count(),4);
      if(mode==="manual"||upload)assert.equal(q.options[q.answer],String(i+4));
      const correct=i!==1, pick=correct?q.answer:(q.answer+1)%4;
      await click(root+' [data-choice="'+pick+'"]');
      assert.equal(await page.locator(root+" .opt-btn.correct").count(),1);
      assert.equal(await page.locator(root+" .opt-btn.wrong").count(),correct?0:1);
      assert.equal(await page.locator(root+" .opt-btn:enabled").count(),0);
      if(correct)expected[i%2]+=q.points;
      assert.deepEqual(await scores(),expected);
      if(i===0&&mode==="classic_test"){
        await page.reload();
        await page.waitForSelector("#live-stage .correct");
        assert.deepEqual(await scores(),expected);
      }
      await click(board?"#btn-modal-reveal":i===n-1?"[data-finish]":'[data-index="'+(i+1)+'"]');
    }
    await page.waitForSelector("[data-finished]");
    assert.deepEqual(await scores(),expected);
    await click("[data-restart]");
    assert.deepEqual(await scores(),[0,0]);
    assert.equal(await page.locator("[data-finished]").count(),0);
    assert.deepEqual(errors,[]);
    console.log("PASS",mode,n,"questions",expected);
  }catch(e){
    failures.push(mode);
    console.error(mode,errors,String(e).slice(0,450),actions.slice(-4));
  }finally{await page.close()}
}
(async()=>{
 const b=await chromium.launch({executablePath:process.env.QA_CHROMIUM||undefined});
 try{
  const list=process.argv.slice(2);
  await Promise.all((list.length?list:modes).map(m=>scenario(b,m)));
  if(failures.length)process.exitCode=1;
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
