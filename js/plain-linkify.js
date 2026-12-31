// 평문 링크화: 정확 1건 상세, 동명 검색, 모호·미발행 평문(SDK 규칙)
(function(){
 var SDK='https://pyw31337.github.io/lets-sdk/sdk/lets-entity.js?v=20261231';
 var RULES=[['[data-law],[data-statute],.law-name,.statute-name','statute'],['[data-case],.case-name,.precedent-name','precedent'],['[data-bill],.bill-name','bill'],['[data-person],.person-name,.author-name','person'],['[data-org],.org-name,.company-name','org'],['[data-insurer],.insurer-name','insu_insurer'],['[data-insu-scene],.insu-scene','insu_scene']];
 var NAMES={statute:['개인정보 보호법','민사소송법','형사소송법','근로기준법','상법','민법','형법','헌법']};
 var IS_CASE_OR_DISPUTE=/(?:cases|disputes)\.html(?:$|[?#])/i.test(location.pathname+location.search);
 var INSU_TERMS={
  insu_insurer:['삼성화재','현대해상','DB손해보험','KB손해보험','메리츠화재','흥국화재','롯데손해보험','한화손해보험','농협손해보험','삼성생명','한화생명','교보생명','신한라이프','동양생명','미래에셋생명','라이나생명'],
  insu_scene:['실손의료비','실손보험','암보험','뇌혈관','심장질환','일상생활배상책임','자동차보험','운전자보험','치매보험','간편심사보험','상해보험','치아보험','화재보험','고지의무','후유장해']
 };
 function linkInsuKeywords(){
  if(!IS_CASE_OR_DISPUTE||!window.LetsEntity||typeof window.LetsEntity.resolve!=='function')return;
  var main=document.querySelector('main')||document.body;
  if(!main)return;
  Object.keys(INSU_TERMS).forEach(function(kind){
   INSU_TERMS[kind].forEach(function(term){
    var walker=document.createTreeWalker(main,NodeFilter.SHOW_TEXT);
    var hits=[];
    while(walker.nextNode()){
     var node=walker.currentNode;
     if(!node.nodeValue||node.nodeValue.indexOf(term)<0)continue;
     var p=node.parentElement;
     if(!p||p.closest('a,button,script,style,input,textarea,select,h1,[data-lets-entity],[data-insu-checked]'))continue;
     hits.push(node);
     if(hits.length>=12)break;
    }
    if(!hits.length)return;
    window.LetsEntity.resolve(kind,term).then(function(res){
     // insu 정적 샤드가 아직 없거나(404) 모호·미해결이면 평문 그대로 유지
     if(!res||!res.found||res.ambiguous||!res.url)return;
     hits.forEach(function(node){
      if(!node.parentNode||!node.nodeValue)return;
      var i=node.nodeValue.indexOf(term);
      if(i<0)return;
      var a=document.createElement('a');
      a.className='lds-entity';
      a.href=res.url;
      a.rel='noopener';
      a.dataset.letsEntity=kind;
      a.dataset.insuChecked='1';
      a.textContent=term;
      var after=node.splitText(i);
      after.nodeValue=after.nodeValue.slice(term.length);
      node.parentNode.insertBefore(a,after);
     });
    }).catch(function(){});
   });
  });
 }
 function mark(){
  RULES.forEach(function(r){document.querySelectorAll(r[0]).forEach(function(el){if(el.dataset.letsEntity||el.closest('a'))return;var n=(el.getAttribute('data-law')||el.getAttribute('data-statute')||el.getAttribute('data-case')||el.getAttribute('data-bill')||el.getAttribute('data-person')||el.getAttribute('data-org')||el.getAttribute('data-insurer')||el.getAttribute('data-insu-scene')||el.textContent||'').trim();if(n&&n.length<=80){el.dataset.letsEntity=r[1];el.dataset.name=n;}});});
  Object.keys(NAMES).forEach(function(kind){NAMES[kind].forEach(function(name){var walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);var nodes=[];while(walker.nextNode()){var node=walker.currentNode;if(node.nodeValue&&node.nodeValue.indexOf(name)>=0&&!node.parentElement.closest('a,button,script,style,[data-lets-entity]'))nodes.push(node);}nodes.slice(0,30).forEach(function(node){var i=node.nodeValue.indexOf(name);var span=document.createElement('span');span.dataset.letsEntity=kind;span.dataset.name=name;span.textContent=name;var after=node.splitText(i);after.nodeValue=after.nodeValue.slice(name.length);node.parentNode.insertBefore(span,after);});});});
  if(window.LetsEntity){
   var fn=window.LetsEntity.enhance||window.LetsEntity.bind;
   if(typeof fn==='function')fn(document);
   linkInsuKeywords();
  }
 }
 function load(){if(window.LetsEntity){mark();return;}var s=document.createElement('script');s.src=SDK;s.defer=true;s.onload=mark;document.head.appendChild(s);}
 var mo=new MutationObserver(function(){mark();});
 function start(){load();mark();mo.observe(document.body,{childList:true,subtree:true});setTimeout(function(){mo.disconnect();},15000);}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
