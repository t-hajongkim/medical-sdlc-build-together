const {studies,papers,repo,environment,collection}=data;
const pages=['전체 현황','논문 탐색','연구 진행','연구 환경'];
const paths=['M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  'M15 15l6 6M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0','M3 12h5l3-8 4 16 3-8h3',
  'M3 7h5m4 0h9M3 17h10m4 0h4M8 5h4v4H8zM13 15h4v4h-4z'];
const notice=`<p class="copy">${esc(collection.message)}　${link(repo+'/actions/'+(collection.run?'runs/'+collection.run:'workflows/research-collect.yml'),'수집 기록 ↗')}</p>`;
const options=key=>[...new Set(papers.map(p=>p[key]).filter(Boolean))].map(v=>`<option>${esc(v)}</option>`).join('');
const refs=s=>`<div class="tools">${link(`${repo}/issues/${s.number}`,`Issue #${s.number}`)} ${s.prs.map(n=>link(`${repo}/pull/${n}`,`PR #${n}`)).join(' ')}</div>`;
const jump=s=>s.result?`<button class="text" data-study="${done.indexOf(s)}" data-page="0">연구 요약 →</button>`:link(`${repo}/issues/${s.number}`,'원 Issue 열기 →');
function search(){
  const q=$('query').value.trim().toLowerCase(), day=$('date').value, field=$('field').value;
  const hits=papers.filter(p=>(!day||day===p.date)&&(!field||field===p.field)&&
    [p.title,p.id,p.field,p.intro,p.reason,p.venue].join(' ').toLowerCase().includes(q));
  $('hits').textContent=`검색 결과 ${hits.length}편`;
  $('papers').innerHTML=hits.map(p=>`<article class="box">
    <small>${esc(p.field)}　 /　 수집일 ${esc(p.date)}　 /　 ${esc(p.venue)}　 /　 ${esc(p.year)}</small>
    <h2>${esc(p.title)}</h2><p class="copy">${esc(p.intro)}</p>
    <div class="row"><p><b>추천 이유</b>　${esc(p.reason)}</p><div class="tools">${link(p.url,p.id)}
    ${link(repo+'/pull/'+p.pr,'추천 PR')}${p.request?link(p.request,'이 논문으로 분석 요청','primary'):'공개 초록 없음 — 분석 요청 불가'}</div></div></article>`).join('')||
    '<p>조건에 맞는 논문이 없습니다.</p>';
}
function overview(){
  const open=studies.filter(s=>!s.result&&s.status!=='종료');
  const waiting=open.filter(s=>s.status.endsWith('검토')).length;
  const held=open.filter(s=>['보류','권한 부족','중단'].includes(s.status)||s.status.includes('실패')).length;
  return `<h1>전체 연구 현황</h1>${notice}`+
    metrics([['최근 추천 논문',papers.length],['진행 중',open.length-waiting-held],['승인 대기',waiting,`보류 또는 실패 ${held}건`],['게시 완료',done.length]])+
    box('내 연구',(studies.map(s=>`<div class="row line"><div><small>연구 #${s.number}　/　${esc(s.status)}</small>
      <h3>${esc(s.result?.title??s.next)}</h3></div>${jump(s)}</div>`).join('')||'<p class="copy">등록된 연구 요청이 없습니다.</p>')+
      button('추천 논문 탐색 →',-2,'primary'));
}
function library(){
  return `<h1>논문 탐색</h1>${notice}<p class="copy">최근 반영된 최대 20편입니다. ‘이 논문을 우리 데이터로 분석해줘’라면 분석 요청을 선택해 GitHub에서 제출하세요. 임상 질문은 비워도 됩니다.</p>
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
  view:page=>[overview,library,historyView,settings][-page-1](),
  bind(page){
    if(page===-2){
      $('query').oninput=$('date').onchange=$('field').onchange=search;
      search();
    }
  }
};
document.querySelector('.demo').textContent=data.preview?'합성 미리보기':'비공개 실습';
document.querySelector('footer').textContent=`Medical SDLC　/　${data.preview?'합성 미리보기':'최근 갱신'}　${data.updated}`;
