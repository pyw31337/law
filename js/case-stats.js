/* 판례 페이지 아래: ① 언론에 보도된 판결의 결과(죄명별) ② 날짜별 교차검증 추이.
   원천: data/content.json sentencing_news (build_content.py) · data/cross_validation.json history (cross_validate.py).
   데이터가 없으면 해당 블록을 그리지 않는다 — 숫자를 지어내지 않는다(RULE #75). */
(() => {
  const L = window.LAW;
  if (!L) return;
  const { esc, fmtN, ic, dotDate, relTime, json } = L;
  const box = document.getElementById('caseStats');
  if (!box) return;

  const KINDS = [['prison', '실형'], ['suspended', '집행유예'], ['fine', '벌금'], ['acquitted', '무죄']];
  const months = m => !m ? '-' : m >= 12 ? `${Math.round((m / 12) * 10) / 10}년` : `${m}개월`;
  const pct = (a, b) => (b ? Math.round((a / b) * 1000) / 10 : 0);

  function sentencing(SN) {
    if (!SN?.rows?.length) return '';
    const rows = SN.rows.slice(0, 10);
    return `<div class="cst-block">
      <h2 class="h4">언론에 보도된 판결, 어떻게 끝났나 <small>${esc((SN.months || []).map(m => `${+m.slice(5)}월`).join('·'))} 보도</small></h2>
      <p class="cst-note">${esc(SN.rule)} · 보도 ${fmtN(SN.total_reported)}건 중 ${fmtN(SN.total_corroborated)}건${SN.excluded_out_of_bounds ? ` · 외국 판결·오분류 ${fmtN(SN.excluded_out_of_bounds)}건 제외` : ''}</p>
      <div class="cst-stack" role="list">
        ${rows.map(r => {
          const tot = Math.max(1, KINDS.reduce((s, [k]) => s + (r[k] || 0), 0));
          const label = KINDS.filter(([k]) => r[k]).map(([k, l]) => `${l} ${r[k]}`).join(', ');
          return `<div class="cst-row" role="listitem">
            <span class="cst-name">${esc(r.charge)}<small>${fmtN(r.corroborated)}건</small></span>
            <span class="cst-bar" role="img" aria-label="${esc(`${r.charge}: ${label}`)}">${KINDS.map(([k]) => r[k] ? `<i class="k-${k}" style="width:${(r[k] / tot) * 100}%"></i>` : '').join('')}</span>
            <b class="cst-med num" title="실형 선고의 중앙값">${months(r.median_months)}</b>
          </div>`;
        }).join('')}
      </div>
      <div class="legend row">${KINDS.map(([k, l]) => `<div><i class="k-${k}"></i>${l}</div>`).join('')}<div class="lg-note">오른쪽 숫자 = 실형 선고의 중앙값</div></div>
    </div>`;
  }

  function trend(V) {
    const H = (V?.history || []).slice(-10).reverse();
    if (!H.length) return '';
    return `<div class="cst-block">
      <h2 class="h4">날짜별 교차검증 추이 <small>매일 같은 검사를 다시 돌린 결과</small></h2>
      <p class="cst-note">법령 원문·판례 원장·뉴스보드·렛츠인슈·렛츠피플과 렛츠로 내용을 대조합니다. 불일치는 자동으로 고치지 않고 원문 확인 후 바로잡습니다.</p>
      <div class="v-hist"><table><thead><tr><th>날짜</th><th>대조 기록</th><th>일치</th><th>불일치</th><th>확인 불가</th><th>일치율</th></tr></thead><tbody>
      ${H.map(h => {
        const t = (h.passed || 0) + (h.flagged || 0) + (h.unverified || 0);
        return `<tr><td class="num">${esc(dotDate(h.date))}</td><td class="num">${fmtN(h.records)}</td><td class="num">${fmtN(h.passed)}</td><td class="num ${h.flagged ? 'red' : ''}">${fmtN(h.flagged)}</td><td class="num">${fmtN(h.unverified)}</td><td class="num"><span class="hbar"><i style="width:${pct(h.passed, t)}%"></i></span>${pct(h.passed, t)}%</td></tr>`;
      }).join('')}
      </tbody></table></div>
      <p class="cst-note sm">확인 불가 = 원천이 하나뿐이라 서로 맞춰 볼 대상이 없는 기록(보도 1곳에만 나온 판결 등)</p>
    </div>`;
  }

  Promise.allSettled([json('data/content.json'), json('data/cross_validation.json')]).then(([c, v]) => {
    const C = c.status === 'fulfilled' ? c.value : null, V = v.status === 'fulfilled' ? v.value : null;
    const html = sentencing(C?.sentencing_news) + trend(V);
    if (!html) return;
    box.innerHTML = html + `<p class="src-line">${ic('info')}보도 판결은 뉴스보드가 수집한 기사에서 형량을 읽은 값이라 판결문과 다를 수 있습니다 · 검증 ${esc(relTime(V?.generated_at || C?.generated_at))}</p>`;
    box.hidden = false;
  });
})();
