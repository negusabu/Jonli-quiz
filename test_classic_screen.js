const test=require('node:test'),assert=require('node:assert/strict'),c=require('./assets/classic_screen.js');
const rows=Array.from({length:20},(_,i)=>({q:`Q${i}`,options:['one','two','three','four'],answer:1}));
test('JSON and TXT',()=>{assert.equal(c.parse(JSON.stringify({questions:rows})).length,20);assert.equal(c.parse('Savol | a | b | c | d | C')[0].answer,2)});
test('Invalid and duplicate rejected',()=>{assert.throws(()=>c.normalize([rows[0],rows[0]]));assert.throws(()=>c.normalize([{...rows[0],answer:9}]))});
test('Balance preserves correct option, avoids repetition',()=>{for(let n=1;n<=200;n++){const a=c.balance(Array.from({length:n},(_,i)=>({...rows[i%20],q:String(i)})));const counts=[0,0,0,0];a.forEach((q,i)=>{assert.equal(q.options[q.answer],'two');counts[q.answer]++;if(i)assert.notEqual(q.answer,a[i-1].answer)});assert.ok(Math.max(...counts)-Math.min(...counts)<=1)}});
test('Equal turn counts and score',()=>{const s=c.create(rows,['A','B','C','D'],30);for(let i=0;i<20;i++){assert.ok(c.answer(s,s.rows[i].answer));assert.equal(c.answer(s,s.rows[i].answer),false);assert.ok(c.next(s))}assert.equal(s.phase,'end');assert.ok(s.teams.every(t=>t.score===500&&t.played===5));assert.equal(c.next(s),false)});
test('Wrong answer or timeout gives no score',()=>{const s=c.create(rows,['A','B'],15);assert.ok(c.answer(s,-1));c.next(s);assert.ok(c.answer(s,(s.rows[1].answer+1)%4));assert.equal(s.teams.reduce((a,t)=>a+t.score,0),0)});
test('Unequal turns rejected',()=>assert.throws(()=>c.create(rows,['A','B','C'],0)));
