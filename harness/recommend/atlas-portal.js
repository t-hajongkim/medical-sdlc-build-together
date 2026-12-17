const {studies,papers,repo,environment,collection}=data;
const pages=['전체 현황','논문 탐색','연구 진행','연구 환경'];
const paths=['M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  'M15 15l6 6M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0','M3 12h5l3-8 4 16 3-8h3',
  'M3 7h5m4 0h9M3 17h10m4 0h4M8 5h4v4H8zM13 15h4v4h-4z'];
const github=`<div class="tools">${link(repo,'GitHub 저장소')}${link(repo+'/issues?q=is%3Aissue+in%3Atitle+논문+추천함','논문 추천함')}${link(repo+'/pulls','검토 요청')}${link(repo+'/actions','Actions')}</div>`;
const notice=(collection.published?`<strong>${esc(collection.published)}</strong>`:'')+
  `<p class="copy">${esc(collection.message)}　${link(repo+'/actions/'+(collection.run?'runs/'+collection.run:'workflows/research-collect.yml'),'수집 기록 ↗')}</p>`;
const options=key=>[...new Set(papers.map(p=>p[key]).filter(Boolean))].map(v=>`<option>${esc(v)}</option>`).join('');
const pending=studies.filter(s=>!s.result&&s.reviewPr&&['계획 검토','결과 검토'].includes(s.status));
const reviewLink=s=>link(`${repo}/pull/${s.reviewPr}`,`연구 #${s.number} · ${s.status} PR #${s.reviewPr} 바로가기 →`);
const refs=s=>`<div class="tools">${link(`${repo}/issues/${s.number}`,`Issue #${s.number}`)} ${s.prs.map(n=>link(`${repo}/pull/${n}`,`${n===s.planPr?'계획 승인 ':''}PR #${n}`)).join(' ')}
  ${s.run?link(`${repo}/actions/runs/${s.run}`,'실행 기록'):''}
  ${s.reviewRun?link(`${repo}/actions/runs/${s.reviewRun}`,'독립 AI 검토 재시도 기록'):''}</div>`;
const retry=s=>`<p class="copy">원인을 해결한 뒤에만 요청하세요. ${s.planPr?'승인 확인과 분석부터 다시 실행합니다.':'계획 준비부터 다시 시작합니다.'}
  <button class="text" data-retry="${s.number}">재시도 요청 →</button>
  <span role="status">/retry를 복사하고 원 Issue로 이동합니다. 댓글에 붙여넣고 직접 전송하세요. 복사되지 않으면 /retry를 입력하세요.</span></p>`;
const jump=s=>`<div>${s.aiReview?lines(['독립 '+s.aiReview+' · 사람의 승인과 별개입니다.']):''}
  <div class="tools">${s.reading?`<button class="text" data-reading="${s.number}" data-page="-5">승인된 논문 해설 →</button>`:''}
  ${pending.includes(s)?reviewLink(s):''}
  ${s.result?`<button class="text" data-study="${done.indexOf(s)}" data-page="0">연구 요약 →</button>`:link(`${repo}/issues/${s.number}`,'원 Issue 열기 →')}</div>
  ${s.retry&&!s.result?retry(s):''}</div>`;
let selectedPaper;
function reading(){
  const s=selectedPaper;
  return box(`연구 #${s.number}　/　${s.status}`,refs(s)+lines(['승인된 논문 해설입니다.',s.next])+
    (s.result?`<button class="primary" data-study="${done.indexOf(s)}" data-page="0">반영된 연구 결과 →</button>`:button('연구 진행 보기 →',-3)))+
    deep(s.reading,false);
}
function search(){
  const q=$('query').value.trim().toLowerCase(), day=$('date').value, field=$('field').value;
  const hits=papers.filter(p=>(!day||day===p.date)&&(!field||field===p.field)&&
    [p.title,p.id,p.field,p.intro,p.reason,p.venue,...(p.authors||[])].join(' ').toLowerCase().includes(q));
  const available=hits.filter(p=>p.request), refs=hits.filter(p=>!p.request);
  $('hits').textContent=`검색 결과 ${hits.length}편 · 분석 요청 가능 ${available.length}편, 참고용 ${refs.length}편`;
  const card=p=>`<article class="box">
    <small>${esc(p.field)}　 /　 수집일 ${esc(p.date)}　 /　 ${esc(p.venue)}　 /　 ${esc(p.year)}</small>
    <h2>${esc(p.title)}</h2><p>${esc(p.authors?.join(', ')||'저자 미확인')}</p>
    ${p.request?line('서론 / 공개 초록',p.intro)+line('추천 이유',p.reason)+
      `<details><summary>적합성과 한계</summary>${line('임상 관련성',p.clinical)+line('변수 적합성',p.variables)+
        line('모델 적합성',p.model)+line('필요한 자료',p.requirements)+line('한계',p.limitations)}</details>`:''}
    <div class="tools">${link(p.url,p.id)}${link(repo+'/pull/'+p.pr,'추천 PR')}
    ${pending.filter(s=>s.reviewPaper===p.id).map(reviewLink).join(' ')}
    ${p.request?link(p.request,'이 논문으로 분석 요청','primary'):'공개 초록 없음 — 분석 요청 불가'}</div></article>`;
  $('papers').innerHTML=available.map(card).join('')+
    (refs.length?`<h2>참고 자료 · 초록 없음 (${refs.length}편)</h2>`+refs.map(card).join(''):'')||
    '<p>조건에 맞는 논문이 없습니다.</p>';
}
function overview(){
  const open=studies.filter(s=>!s.result);
  const waiting=open.filter(s=>s.status.endsWith('검토')).length;
  const held=open.filter(s=>['권한 부족','중단','실행 종료','결과 확인 필요'].includes(s.status)||/보류|실패/.test(s.status)).length;
  return `<h1>전체 연구 현황</h1>${notice}`+
    metrics([['전체 분석 요청 가능',papers.filter(p=>p.request).length,`참고용 ${papers.filter(p=>!p.request).length}편`],['진행 중',open.length-waiting-held],['승인 대기',waiting,`보류 또는 실패 ${held}건`],['게시 완료',done.length]])+
    box('내 연구',(studies.map(s=>`<div class="row line"><div><small>연구 #${s.number}　/　${esc(s.status)}</small>
      <h3>${esc(s.result?.title??s.reading?.title??s.next)}</h3>${s.reading&&!s.result?lines([s.next]):''}</div>${jump(s)}</div>`).join('')||'<p class="copy">등록된 연구 요청이 없습니다.</p>')+
      button('추천 논문 탐색 →',-2,'primary'));
}
function library(){
  return `<h1>논문 탐색</h1>${notice}<p class="copy">수집일별 최대 20편입니다. 분석 요청을 누른 뒤 GitHub Issue에서 논문 ID와 링크를 확인하고 제출하세요. 임상 질문은 비워도 됩니다.</p>
    <div class="filters"><input type="search" id="query" placeholder="제목, 서론, 추천 이유 검색" aria-label="논문 검색">
    <select aria-label="수집일" id="date"><option value="">전체 수집일</option>${options('date')}</select>
    <select aria-label="연구 분야" id="field"><option value="">전체 분야</option>${options('field')}</select>${button('초기화',-2,'')}</div>
    <small id="hits" aria-live="polite"></small><div id="papers" class="collection"></div>`;
}
function historyView(){
  return '<h1>연구 진행</h1><p class="copy">요청별 다음 행동과 반영 기록은 원 Issue에서 확인하세요.</p>'+
    (studies.map(s=>`<div class="grid">${box(`연구 #${s.number}　/　${s.status}`,lines([s.next])+jump(s))}
      ${box('진행 기록',refs(s)+(s.status==='보류'?'<p class="copy">원 Issue에서 “@copilot 그럼 어떤 분석이 가능해?”로 상담하세요. 기존 조건으로 다시 조사할 때만 /resume-approved 를 입력하세요.</p>':''))}</div>`).join('')||
      box('등록된 요청 없음',button('논문 탐색 →',-2)));
}
function settings(){
  return `<h1>연구 환경</h1><p class="copy">현재 반영된 구축 설정입니다. ${link(repo,'원본 실습 저장소 ↗')}</p>
    <div class="grid">${box('연구 분야와 자료',line('분야',environment['분야'])+line('대상 자료',environment['자료']))}
    ${box('분석 조건',line('비교 기준',environment['비교 기준'])+line('수집 주기 (UTC)',environment['수집 주기 (UTC)']))}</div>`;
}
portal={
  nav(page,results){
    return pages.map((t,j)=>(j===3?results:'')+button(icon(paths[j])+t,-1-j,page===-1-j?'on':'')).join('');
  },
  view:page=>[overview,library,historyView,settings,reading][-page-1](),
  bind(page){
    if(page===0&&pending.length){
      const links=pending.map(s=>`<div class="line">${reviewLink(s)}</div>`).join('');
      $('body').insertAdjacentHTML('afterbegin',box('검토 대기',links,'jump'));
    }
    document.querySelectorAll('[data-retry]').forEach(b=>b.onclick=async()=>{
      const url=`${repo}/issues/${b.dataset.retry}#issuecomment-new`;
      try{
        await navigator.clipboard.writeText('/retry');
      }catch{
        b.nextElementSibling.innerHTML=`복사하지 못했습니다. ${link(url,'원 Issue 댓글 열기 →')}에서 <code>/retry</code>를 직접 입력하고 전송하세요.`;
        return;
      }
      location.assign(url);
    });
    document.querySelectorAll('[data-reading]').forEach(b=>b.onclick=()=>{
      selectedPaper=studies.find(s=>s.number===Number(b.dataset.reading));
      history.replaceState(null,'',`#paper-${selectedPaper.number}`);
    });
    $('tools').insertAdjacentHTML('afterbegin',github+(page>=0&&done.length?refs(done[$('study').value]):''));
    if(page===-2){
      $('query').oninput=$('date').onchange=$('field').onchange=search;
      search();
    }
  }
};
document.title='Research Atlas | Medical SDLC';
document.querySelector('.demo').textContent=data.preview?'합성 미리보기':data.public?'공개 데모':'비공개 실습';
portal.start=()=>{
  selectedPaper=studies.find(s=>s.reading&&location.hash===`#paper-${s.number}`);
  if(selectedPaper)return -5;
  const selected=done.findIndex(s=>location.hash===`#study-${s.number}`);
  if(selected>=0){$('study').value=selected;return 0}
  return location.hash==='#papers'?-2:-1;
};
document.querySelector('footer').textContent=`Medical SDLC　/　${data.preview?'합성 미리보기':'최근 갱신'}　${data.updated}`;
