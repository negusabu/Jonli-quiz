/* Read both Jeo Quiz export generations. Answer indices are zero based. */
(function(root) {
  "use strict";
  const text = v => typeof v === "string" || typeof v === "number" ? String(v).trim() : "";
  const letters = "ABCDEFGH";

  function row(raw, i) {
    const fail = message => {throw Error((i+1)+"-savol. "+message);};
    if(!raw || typeof raw !== "object")fail("Savol obyekt ko‘rinishida bo‘lishi kerak.");
    const q=text(raw.q ?? raw.question ?? raw.savol ?? raw.text);
    if(!q)fail("Savol matni topilmadi.");
    let values=raw.options ?? raw.opts ?? raw.choices ?? raw.variants ?? raw.variantlar ?? raw.answers;
    if(values==null && raw.A!=null)values=[raw.A,raw.B,raw.C,raw.D];
    if(values && !Array.isArray(values) && typeof values==="object" && "A" in values){
      values=[...letters].filter(k=>k in values).map(k=>values[k]);
    }
    if(values!=null && !Array.isArray(values))fail("Variantlar ro‘yxatini tekshiring.");
    const options=(values||[]).map(v=>text(v?.text ?? v?.option ?? v));
    const item={q,options,category:text(raw.category ?? raw.cat)||"Umumiy",
      points:Number(raw.points ?? raw.pts)||100, explanation:text(raw.explanation ?? raw.exp ?? raw.izoh)};
    if(!Number.isSafeInteger(item.points)||item.points<1||item.points>10000000)fail("Ball musbat butun son bo‘lishi kerak.");
    const index=raw.correctIndex ?? raw.correct_index ?? raw.answerIndex ?? raw.correctOptionIndex ?? raw.c;
    let answer=index ?? raw.answer ?? raw.ans ?? raw.correctAnswer ?? raw.correct_answer ?? raw.correct ?? raw.javob;
    if(!options.length){
      if(index!=null || !text(answer) || typeof answer!=="string")fail("Variantlar yoki ochiq savol javobi yetishmaydi.");
      return {...item,answer:text(answer)};
    }
    if(options.length<2||options.length>8||options.some(x=>!x))fail("2–8 ta to‘liq variant kiriting.");
    const keys=options.map(s=>s.toLowerCase());
    if(new Set(keys).size!==keys.length)fail("Variantlar takrorlangan.");
    if(answer==null){
      const marked=values.map((v,j)=>v?.correct===true||v?.isCorrect===true?j:-1).filter(j=>j>=0);
      if(marked.length===1)answer=marked[0];
    }
    if(typeof answer==="string"){
      const value=answer.trim(),exact=keys.indexOf(value.toLowerCase());
      if(index==null && exact>=0)answer=exact;
      else if(/^[A-H]$/i.test(value))answer=letters.indexOf(value.toUpperCase());
      else if(/^[0-7]$/.test(value))answer=Number(value);
    }
    if(!Number.isInteger(answer)||answer<0||answer>=options.length)
      fail("To‘g‘ri javob topilmadi. Variant matni, A–"+letters[options.length-1]+" yoki 0–"+(options.length-1)+" indeksini kiriting.");
    return {...item,answer};
  }

  function normalize(src) {
    let data=src,topic="";
    for(let n=0;n<5&&data&&!Array.isArray(data);n++){
      topic=topic||text(data.topic ?? data.title);
      if(Array.isArray(data.questions)||Array.isArray(data.categories))break;
      const nested=data.data ?? data.payload ?? data.quiz ?? data.items ?? data.savollar;
      if(!nested)break;
      data=nested;
    }
    let rows=Array.isArray(data)?data:data?.questions;
    if(!rows?.length && Array.isArray(data?.categories)){
      rows=data.categories.flatMap((group,i)=>{
        if(!Array.isArray(group?.questions))throw Error((i+1)+"-bo‘limda questions ro‘yxati topilmadi.");
        return group.questions.map(q=>({...q,category:group.title||group.name||q?.category||q?.cat}));
      });
    }
    if(!Array.isArray(rows)||!rows.length)throw Error("Savollar topilmadi. JSON ro‘yxati, questions yoki categories kerak.");
    if(rows.length>100)throw Error("Bir o‘yinda ko‘pi bilan 100 ta savol bo‘lishi mumkin.");
    return {topic:topic.slice(0,120),questions:rows.map(row)};
  }

  function parse(source,ext) {
    const input=source.replace(/^\uFEFF/,"").trim();
    if(!input)throw Error("Fayl bo‘sh.");
    if(ext==="json"){
      let data;
      try{data=JSON.parse(input);}catch{throw Error("JSON sintaksisida xato. Vergul, qo‘shtirnoq va qavslarni tekshiring.");}
      return normalize(data);
    }
    if(!["csv","txt"].includes(ext))throw Error("JSON, CSV yoki TXT faylini tanlang.");
    function splitCSV(line){
      const out=[];let cur="",quoted=false;
      for(let i=0;i<line.length;i++){
        const ch=line[i];
        if(ch==='"'){
          if(quoted&&line[i+1]==='"'){cur+='"';i++;}else quoted=!quoted;
        }else if(ch===","&&!quoted){out.push(cur.trim());cur="";}else cur+=ch;
      }
      out.push(cur.trim());
      return out;
    }
    const rows=input.split(/\r?\n/).filter(x=>x.trim()).map((line,i)=>{
      const parts=ext==="csv"?splitCSV(line):line.split("|").map(x=>x.trim());
      if(parts.length<6)throw Error((i+1)+"-qatorda savol, 4 variant va javob kerak.");
      return {q:parts[0],options:parts.slice(1,5),answer:parts[5],explanation:parts[6]};
    });
    if(/^(savol|question)$/i.test(rows[0]?.q))rows.shift();
    return normalize(rows);
  }
  root.ArenaImport={parse,normalize};
})(globalThis);
