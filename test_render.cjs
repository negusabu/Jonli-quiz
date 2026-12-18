const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const base=process.env.ARENA_URL||'http://127.0.0.1:8143';
const errors=[];
const fixture=f=>path.join(__dirname,'tests/arena',f+'.json');
async function page(b,phone=false){
  const p=await b.newPage(phone?{viewport:{width:390,height:844},isMobile:true,hasTouch:true}:{viewport:{width:1600,height:960}});
  p.setDefaultTimeout(18000);
  p.on('pageerror',e=>errors.push(e.name));
  p.on('dialog',async d=>{errors.push(d.type());await d.dismiss()});
  p.on('request',r=>{
    if(base.startsWith('https:') && /localhost|127\.0\.0\.1|192\.168\./.test(new URL(r.url()).hostname))errors.push('local request');
  });
  return p;
}
async function enter(p,code){
  await p.goto(base+'/',{timeout:90000});
  await p.fill('#auth-student-room',code);
  await p.click('#btn-auth-student-join');
}
async function group(b){
  const host=await page(b);
  await host.goto(base+'/group.html',{timeout:90000});
  await host.click('[data-mode="race"]');
  await host.selectOption('#teamCount','2');
  await host.uncheck('#auto');
  await host.setInputFiles('#file',fixture('group'));
  await host.waitForFunction(()=>document.querySelector('#questions').value.includes('4 + 3'));
  await host.click('#create');
  await host.waitForSelector('#roomCode');
  const code=await host.innerText('#roomCode');
  assert.match(code,/^\d{6}$/);
  const phones=await Promise.all([page(b,true),page(b,true)]);
  await Promise.all(phones.map(async(p,i)=>{
    await enter(p,code);
    await p.waitForURL(base+'/group.html?code='+code);
    assert.equal(await p.inputValue('#code'),code);
    await p.fill('#name','QA '+(i+1));
    await p.click('#join');
    await p.waitForSelector('#game');
    await p.waitForFunction(()=>document.querySelector('#me').textContent.includes('ball'));
  }));
  assert.notEqual(...await Promise.all(phones.map(async p=>(await p.innerText('#me')).split(' · ')[1])));
  await host.waitForFunction(()=>document.querySelector('#count').textContent.startsWith('2 '));
  for(const answer of ['7','Yo‘q']){
    await host.click('#controls button:first-child');
    await Promise.all(phones.map(async p=>{
      await p.locator('#options button:enabled').filter({hasText:answer}).click();
      await p.waitForFunction(()=>document.querySelector('#feedback').textContent.includes('To‘g‘ri'));
    }));
    await host.waitForFunction(()=>document.querySelector('#phase').textContent.includes('NATIJASI'));
  }
  await host.click('#controls button:first-child');
  for(const p of [host,...phones]){
    await p.waitForFunction(()=>document.querySelector('#phase').textContent.includes('YAKUNLANDI'));
    if(p!==host)assert.match(await p.innerText('#me'),/[2-4]\d\d ball/);
    await p.close();
  }
  console.log('PASS group JSON, 2 phones, 2 teams, answers and final scores');
}
async function shared(b){
  const h=await page(b),p=await page(b,true);
  const id='Q'+require('node:crypto').randomBytes(4).toString('hex').slice(0,7);
  await h.goto(base+'/?room='+id,{timeout:90000});
  await enter(p,'Z'+id.slice(1));
  await p.waitForFunction(()=>document.querySelector('#auth-alert').textContent.includes('topilmadi'));
  await h.waitForSelector('.j-cell');
  await enter(p,id);
  await p.waitForURL(base+'/?room='+id);
  await p.waitForSelector('.j-cell');
  await h.click('[data-mode="kahoot"]');
  await h.waitForFunction(()=>!liveBusy);
  await h.setInputFiles('#manual-import',fixture('group'));
  await h.waitForSelector('#manual-list .answer-key');
  await h.fill('#manual-teams','Atlas, Ipak');
  await h.fill('#manual-seconds','40');
  await h.click('#manual-live');
  for(const [i,a] of ['7','Yo‘q'].entries()){
    await p.locator('#live-stage .opt-btn:enabled').filter({hasText:a}).click();
    await h.waitForSelector('#live-stage .correct');
    assert.equal((await h.locator('.team-score').allTextContents())[i],'100');
    await h.click(i?'[data-finish]':'[data-index="1"]');
  }
  await p.waitForSelector('[data-finished]');
  assert.deepEqual(await p.locator('.team-score').allTextContents(),['100','100']);
  await h.close();await p.close();
  console.log('PASS shared Kahoot, mobile answers, host score, final');
}
async function ai(b){
  const p=await page(b);
  await p.goto(base+'/?room=Q'+require('node:crypto').randomBytes(3).toString('hex'),{timeout:90000});
  await p.waitForSelector('.j-cell');
  await p.click('[data-tab="ai-quiz"]');
  await p.fill('#quiz-topic','Quyosh tizimi va sayyoralar');
  await p.fill('#quiz-count','5');
  await p.selectOption('#quiz-mode','kahoot');
  const [r]=await Promise.all([p.waitForResponse(r=>r.url()===base+'/api/generate_quiz',{timeout:95000}),p.click('#btn-gen-quiz')]);
  const d=await r.json();
  const provider=String(d.provider||'').match(/gemini|openrouter|groq/i)?.[0];
  console.log('AI',r.status(),provider||'unknown',d.data?.questions?.length);
  assert.ok(d.ok&&provider&&d.data?.questions?.length===5);
  await p.click('#btn-launch-quiz-live');
  await p.waitForSelector('#live-stage .opt-btn');
  assert.equal(await p.innerText('#live-stage h2'),d.data.questions[0].q||d.data.questions[0].question);
  await p.close();
  console.log('PASS AI Studio -> Kahoot');
}
(async()=>{
 const b=await chromium.launch({executablePath:process.env.QA_CHROMIUM||undefined});
 try{
   for(const run of [shared,group,ai]){
     if(run===ai&&!process.env.TEST_AI)continue;
     try{await run(b)}catch(e){console.error('FAIL',run.name,String(e).slice(0,330),e.stack.split('\n').filter(x=>x.includes('test_render')).slice(0,2));process.exitCode=1}
   }
   assert.deepEqual(errors,[]);
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
