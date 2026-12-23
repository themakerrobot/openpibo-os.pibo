// B5 개발자 스타일 — 시안 배치(261222): 코딩 시작 화면·대화 기록·[음성] 네 칸·아래 상태 줄이 실제로 돌아가는지 + 화면 밝기 × 편집기 테마 대비.
//   node design/audit/dev_check.js <미리보기 IP> <캡처 폴더>      (미리보기 design/preview.py 가 떠 있어야 한다)
const {chromium}=require('playwright');const IP=process.argv[2],OUT=process.argv[3]||'design/audit/out',H='http://'+IP+':';let bad=0;const ck=(n,o,d)=>{console.log('B5 '+(o?'OK ':'FAIL ')+n,o?'':JSON.stringify(d));if(!o)bad++};
const hook=()=>{let real;Object.defineProperty(window,'io',{configurable:true,get(){return real&&function(...a){const s=real(...a);window.__s=s;return s}},set(v){real=v}});window.__fire=(ev,d)=>window.__s.listeners(ev).forEach(f=>f(d))};
(async()=>{const b=await chromium.launch();await editor(b);for(const [pd,off] of [['pibo',0],['pibrain',100]]){
const c=await b.newContext({viewport:{width:1366,height:768}});await c.addCookies([['pibo_theme','dark'],['pibo_style','dev'],['pibo_lang','ko'],['pibo_cid','z'+off]].map(([name,value])=>({name,value,domain:IP,path:'/'})));await c.addInitScript(hook);
let p=await c.newPage();const er=[];p.on('pageerror',e=>er.push(e.message));
// 대화 — 도구 줄
await p.route('**/api/chat',r=>r.fulfill({status:200,contentType:'text/plain',body:JSON.stringify({d:"눈에 빨간불을 켰어요! it's"})+'\n'+JSON.stringify({done:true,sec:4.8,speak:true,tools:[['light','빨강',true],['look','',false]]})+'\n'}));
await p.goto(H+(18030+off)+'/?ide='+(18080+off));await p.waitForFunction(()=>document.querySelectorAll('#model_sel option').length>2,null,{timeout:15000});await p.waitForTimeout(400);if(await p.isVisible('#model_cards .chat-card >> nth=1'))await p.click('#model_cards .chat-card >> nth=1');else await p.selectOption('#model_sel','themaker-ko');   // 앞 시험이 이미 모델을 골라 뒀을 수 있다
await p.waitForFunction(()=>document.querySelector('#try button')&&!document.querySelector('#try button:disabled'),null,{timeout:15000});
await p.fill('#text',"it's 빨간불\\ 켜");await p.keyboard.press('Enter');await p.waitForTimeout(800);
const m=await p.evaluate(()=>[...document.querySelectorAll('.msg')].map(e=>e.innerText));ck(pd+' 도구 줄',/불빛\('빨강'\) ok/.test(m[1])&&/보기\(\) fail/.test(m[1])&&/4.8/.test(m[1]),m);
const cd=await p.$eval('#dev_code pre',e=>e.textContent);ck(pd+' 코드 따옴표',cd.includes("'it\\'s 빨간불\\\\ 켜'"),cd);
await p.screenshot({path:OUT+'/dv_chat_'+pd+'.png'});
await p.selectOption('#language','en');await p.waitForTimeout(300);ck(pd+' 영문 코드 칸',(await p.$eval('#dev_code h2',e=>e.textContent))=='The same thing in code');ck(pd+' 영문 상태 줄',/ready/.test(await p.$eval('#pb_devbar',e=>e.innerText)));await p.selectOption('#language','ko');
// 코딩
p=await c.newPage();p.on('pageerror',e=>er.push(e.message));await p.goto(H+(18080+off)+'/ide');await p.waitForTimeout(1500);await p.evaluate(()=>{__fire('init',{codepath:'',codetext:'',path:'/home/pi/code'});document.body.setAttribute('data-side','closed')});await p.waitForTimeout(700);
// 파일 없이 쓰기 시작하면 안내가 비키고, 다 지우면 다시 나온다(261223 — 친 코드와 안내가 겹쳐 보였다)
{const vis=()=>p.isVisible('.v2-dstart');const md=n=>p.evaluate(n=>document.querySelector('div[name=codetype] button[name='+n+']').click(),n);const was=await p.evaluate(()=>document.querySelector('div[name=codetype] button.checked').name);
await md('python');await p.waitForTimeout(300);const a=await vis();await p.evaluate(()=>codeEditor.focus());await p.keyboard.type('a = 1');await p.waitForTimeout(150);const b1=await vis();await p.evaluate(()=>codeEditor.setValue(''));await p.waitForTimeout(150);const c1=await vis();
await md('block');await p.waitForTimeout(400);const d=await vis();await p.evaluate(()=>{const b=workspace.newBlock('text_print');b.initSvg();b.render()});await p.waitForTimeout(300);const e=await vis();await p.waitForTimeout(500);await p.evaluate(()=>{workspace.getAllBlocks(false).filter(b=>b.type!=='flag_event').forEach(b=>b.dispose());const o=document.querySelector('#alertPopup button, .alert-popup button');if(o)o.click()});await p.waitForTimeout(300);const f=await vis();
ck(pd+' 쓰기 시작하면 안내가 비킨다(파이썬·블록)',a&&!b1&&c1&&d&&!e&&f,[a,b1,c1,d,e,f].join());ck(pd+' 시작 화면에 예시 코드 없음',!(await p.evaluate(()=>!!document.querySelector('.v2-dstart .pb-code'))));await md(was);await p.waitForTimeout(300)}
ck(pd+' 시작 4줄·최근',await p.evaluate(()=>document.querySelectorAll('.v2-dstart [data-start]').length==4&&document.querySelectorAll('.v2-dstart__rec button').length>=1&&!document.querySelector('.v2-start__card').offsetParent));
await p.evaluate(()=>{window.__em=[];const o=socket.emit;socket.emit=function(...a){__em.push(a);return o.apply(this,a)}});
await p.click('.v2-dstart [data-start=find]');await p.waitForTimeout(300);ck(pd+' 파일 찾기',await p.isVisible('.v2-find input'));await p.keyboard.press('Escape');
await p.click('.v2-dstart [data-start=open]');await p.waitForTimeout(400);ck(pd+' 내 파일 열기',await p.evaluate(()=>document.body.getAttribute('data-side')!=='closed'));
await p.evaluate(()=>document.body.setAttribute('data-side','closed'));await p.waitForTimeout(400);await p.click('.v2-dstart [data-start=example]');await p.waitForTimeout(500);ck(pd+' 예제',await p.isVisible('.v2-ex__box'));await p.keyboard.press('Escape');await p.waitForTimeout(300);
await p.click('.v2-dstart [data-start=new]');await p.waitForTimeout(400);ck(pd+' 새 파일 창',await p.isVisible('.prompt-popup, #promptPopup'));await p.keyboard.press('Escape');await p.evaluate(()=>document.querySelectorAll('.prompt-popup').forEach(e=>e.style.display='none'));
await p.click('.v2-dstart__rec button >> nth=0');await p.waitForTimeout(500);const em=await p.evaluate(()=>__em.filter(a=>a[0]=='load'));ck(pd+' 최근 파일 열기',em.length==1&&/^\/home\/pi\/code\//.test(em[0][1]),em);
await p.evaluate(()=>document.querySelector('div[name=codetype] button[name=python]').click());await p.waitForTimeout(400);await p.evaluate(()=>{__fire('update',{code:'a=1\nb=2',filepath:'/home/pi/code/x.py'});__fire('init',{codepath:'/home/pi/code/x.py',codetext:'a=1\nb=2',path:'/home/pi/code'})});await p.waitForTimeout(300);await p.evaluate(()=>codeEditor.setCursor({line:1,ch:2}));ck(pd+' 줄 칸',/줄 2, 칸 3/.test(await p.$eval('#pb_devbar',e=>e.innerText)),await p.$eval('#pb_devbar',e=>e.innerText));
ck(pd+' 파일 열면 시작 화면 사라짐',!(await p.isVisible('.v2-dstart')));
// 음성
p=await c.newPage();p.on('pageerror',e=>er.push(e.message));const wv={sec:3.2,peak:-14.1,bars:Array.from({length:150},(_,i)=>Math.abs(Math.sin(i/11))*Math.abs(Math.sin(i/3))+.02)};
if(!off){await p.goto(H+'18000/');await p.waitForTimeout(1200);await p.evaluate(()=>{__fire('onoff',true);__fire('voice_state','ready')});await p.click('nav button[name=speech]');await p.waitForTimeout(900);await p.fill('#s_tts_val',"나는 '파이보'야");await p.selectOption('select[name=s_voice_type]','espeak');await p.evaluate(w=>{__fire('wave',w);__fire('stt_result',{ok:true,text:'오늘 날씨 참 좋다'})},wv);
}else{await p.route('**/stt?*',r=>r.fulfill({json:{ok:true,text:'오늘 날씨 참 좋다',wave:wv}}));await p.route('**/stt_warm',r=>r.fulfill({json:{ok:true}}));await p.goto(H+'18100/');await p.waitForTimeout(1500);await p.evaluate(()=>[...document.querySelectorAll('button[onclick*=switchTab]')].find(x=>/tts/.test(x.getAttribute('onclick'))).click());await p.fill('#tts-text',"나는 '파이보'야");await p.selectOption('#dev-voice','espeak');await p.click('#stt-btn');await p.waitForTimeout(500)}
await p.waitForTimeout(300);const s=await p.evaluate(()=>[document.querySelector('.sd-code pre').textContent,document.querySelectorAll('.pb-wave rect').length,document.querySelector('.sd-wave p').textContent]);
ck(pd+' 음성 코드',s[0].includes("Speech().tts('나는 \\'파이보\\'야'")&&s[0].includes("voice='espeak'"),s[0]);ck(pd+' 파형',s[1]==150&&/3.2 s · peak -14.1/.test(s[2]),s);
await p.screenshot({path:OUT+'/dv_speech_'+pd+'.png'});ck(pd+' pageerror 0',!er.length,er);await c.close()}
// 상태 줄 — 코딩·도구·AI 가르치기·대화 모두 두 제품에 내용이 있는지(261222 — piBrain [AI 가르치기]만 비어 있었다)
{const c=await b.newContext({viewport:{width:1366,height:768}});await c.addCookies([['pibo_theme','dark'],['pibo_style','dev'],['pibo_lang','ko'],['pibo_cid','bar']].map(([name,value])=>({name,value,domain:IP,path:'/'})));
for(const off of [0,100])for(const [n,po,u,re] of [['코딩',18080,'/ide',/CPU .*MEM/],['도구',18000,'/',/pi@/],['AI 가르치기',18010,'/',/classes \d+ · samples \d+/],['대화',18030,'/?ide='+(18080+off),/:50020/]]){const p=await c.newPage();await p.goto(H+(po+off)+u);await p.waitForTimeout(2200);
const t=await p.evaluate(()=>{const e=document.getElementById('pb_devbar');return e?e.innerText.replace(/\s+/g,' '):''});ck((off?'pibrain ':'pibo ')+n+' 상태 줄',/pi@/.test(t)&&re.test(t),t);await p.close()}await c.close()}
await b.close();console.log('B5 개발자 스타일: FAIL '+bad);process.exit(bad?1:0)})()

// 화면 밝기와 편집기 테마가 달라도 시작 안내가 읽히는지(제목·이름·설명 4.5:1)
async function editor(b){const J=[];
for(const po of ['18080','18180'])for(const st of ['dev',''])for(const th of ['soft','light','dark'])for(const ed of ['dark','light'])J.push([po,st,th,ed]);
await Promise.all([0,1,2,3].map(async()=>{let j;while(j=J.shift()){const[po,st,th,ed]=j;const c=await b.newContext({viewport:{width:1366,height:768}});await c.addCookies([['pibo_theme',th],['pibo_style',st],['pibo_lang','ko'],['pibo_cid','t'+Math.random()]].filter(x=>x[1]).map(([name,value])=>({name,value,domain:IP,path:'/'})));
await c.addInitScript(e=>{try{localStorage.setItem('pibo_editor_theme',e)}catch(x){}},ed);const p=await c.newPage();const er=[];p.on('pageerror',e=>er.push(e.message));
await p.goto(H+po+'/ide');await p.waitForTimeout(1500);const out=[];
for(const m of ['python','block']){await p.evaluate(m=>{const x=document.querySelector('div[name=codetype] button[name='+m+']');if(!x.classList.contains('checked'))x.click()},m);await p.waitForTimeout(400);await p.evaluate(()=>{const q=document.querySelector('#v2_side');document.body.setAttribute('data-side','closed')});await p.waitForTimeout(300);
const r=await p.evaluate(()=>{const s=document.querySelector('#v2_start');if(s.hidden)return ['숨음'];const P=x=>x.match(/[\d.]+/g).map(Number),L=c=>{const f=c.slice(0,3).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*f[0]+.7152*f[1]+.0722*f[2]},K=(a,b)=>{a=L(P(a));b=L(P(b));return +((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(1)};const cs=e=>getComputedStyle(e);
const cm=document.querySelector('.CodeMirror'),py=cm&&cm.offsetParent;let bg;if(py)bg=cs(cm).backgroundColor;else{let e=document.querySelector('.blocklyMainBackground');bg=cs(e).fill;if(!/rgb\(/.test(bg)||/url/.test(bg))bg=cs(document.querySelector('.blocklySvg')).backgroundColor}
const D=document.documentElement.getAttribute('data-style')==='dev';if(D){const q=x=>K(cs(s.querySelector(x)).color,bg);return ['dev','제목',q('.v2-dstart__cmd'),'이름',q('.v2-dstart button > span'),'설명',q('.v2-dstart h2'),'설명',q('.v2-dstart__cmd > span')]}const card=s.querySelector('.v2-start__card'),cb=cs(card).backgroundColor;return [s.dataset.ed||'-','제목',K(cs(s.querySelector('.v2-start__title')).color,bg),'이름',K(cs(card.querySelector('b')).color,cb),'설명',K(cs(card.querySelector('small')).color,cb),'아이콘',K(cs(card.querySelector('i')).color,cb)]});out.push(m+' '+r.join(' '));
}
const low=out.join(' ').match(/(제목|이름|설명) [\d.]+/g).some(x=>+x.split(' ')[1]<4.5);ck('편집기 '+j.join('/'),!low&&!er.length,[out,er[0]]);await c.close()}}))}
