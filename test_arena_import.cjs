const test=require("node:test"),assert=require("node:assert/strict");
require("./assets/arena_import.js");
const {normalize,parse}=ArenaImport;
const row={q:"2+2?",opts:["1","2","3","4"],c:3,cat:"Hisob",pts:200,exp:"OK"};
test("legacy and current wrappers preserve answer, text, category and points",()=>{
 for(const src of [[row],{payload:{questions:[row]}},{format:"jeo-manual-v1",data:{categories:[{title:"Hisob",questions:[row]}]}}]){
  const result=parse("\uFEFF"+JSON.stringify(src),"json").questions[0];
  assert.deepEqual(result,{q:row.q,answer:3,category:"Hisob",points:200,options:row.opts,explanation:"OK"});
  assert.deepEqual(normalize({questions:[result]}).questions[0],result);
 }
});
test("letter, zero index, numeric text, explicit answer keys, true/false, open",()=>{
 const data=normalize([{question:"A?",choices:["Yes","No"],correctAnswer:"B"},
 {q:"B?",opts:["A","B"],c:0},{q:"C?",options:["1","2","3"],answer:"2"},
 {q:"D?",options:[{text:"x"},{text:"y",correct:true}]},{q:"E?",opts:[],ans:"Toshkent"}]);
 assert.deepEqual(data.questions.map(q=>q.answer),[1,0,1,1,"Toshkent"]);
});
test("bad input provides action or question index and never substitutes demo content",()=>{
 assert.throws(()=>parse("{","json"),/JSON/);
 assert.throws(()=>normalize([row,{...row,c:9}]),/2-savol/);
 assert.throws(()=>normalize([{q:"Missing",options:["x","y"]}]),/1-savol/);
 assert.throws(()=>normalize([]),/topilmadi/);
});
