/* 판례 페이지 아래: ① 언론에 보도된 판결의 결과(죄명별) ② 날짜별 교차검증 추이.
   원천: data/content.json sentencing_news (build_content.py) · data/cross_validation.json history (cross_validate.py).
   데이터가 없으면 해당 블록을 그리지 않는다 — 숫자를 지어내지 않는다(RULE #75). */
(() => {
  const L = window.LAW;
  if (!L) return;
  const { esc, fmtN, dotDate, json } = L;
  const box = document.getElementById('caseStats');
  if (!box) return;

  const KINDS = [['prison', '실형'], ['suspended', '집행유예'], ['fine', '벌금'], ['acquitted', '무죄']];
  const months = m => !m ? '-' : m >= 12 ? `${Math.round((m / 12) * 10) / 10}년` : `${m}개월`;
  const pct = (a, b) => (b ? Math.round((a / b) * 1000) / 10 : 0);

  function sentencing(SN) {
    if (!SN?.rows?.length) return '';
    const rows = SN.rows.slice(0, 10);
    return `<div class="cst-block">
      <h2 class="st-h big">뉴스에 나온 판결은<br>어떻게 끝났나</h2>
      <div class="cst-stack" role="list">
        ${rows.map(r => {
          const tot = Math.max(1, KINDS.reduce((s, [k]) => s + (r[k] || 0), 0));
          const label = KINDS.filter(([k]) => r[k]).map(([k, l]) => `${l} ${r[k]}`).join(', ');
          return `<div class="cst-row" role="listitem">
            <span class="cst-name">${esc(r.charge)}<small>${fmtN(r.corroborated)}건</small></span>
            <span class="cst-bar" role="img" aria-label="${esc(`${r.charge}: ${label}`)}">${KINDS.map(([k]) => r[k] ? `<i class="k-${k}" style="width:${(r[k] / tot) * 100}%"></i>` : '').join('')}</span>
            <b class="cst-med num">${months(r.median_months)}</b>
          </div>`;
        }).join('')}
      </div>
      <div class="legend row">${KINDS.map(([k, l]) => `<div><i class="k-${k}"></i>${l}</div>`).join('')}<div class="lg-note">오른쪽은 실형의 가운데 형량</div></div>
      <details class="an-note"><summary>세는 기준</summary><p>${esc((SN.months || []).map(m => `${+m.slice(5)}월`).join('·'))} 보도 ${fmtN(SN.total_reported)}건 가운데 ${fmtN(SN.total_corroborated)}건입니다. ${esc(SN.rule)}${SN.excluded_out_of_bounds ? ` 외국 판결과 잘못 분류된 ${fmtN(SN.excluded_out_of_bounds)}건은 뺐습니다.` : ''} 기사에서 형량을 읽은 값이라 판결문과 다를 수 있습니다.</p></details>
    </div>`;
  }

  function trend(V) {
    const H = (V?.history || []).slice(-10).reverse();
    if (!H.length) return '';
    return `<details class="cst-block an-note"><summary>자료를 매일 대조한 기록</summary>
      <p class="cst-note">법령 원문·판례 원장·뉴스보드·렛츠인슈·렛츠피플과 렛츠로 내용을 대조합니다. 불일치는 자동으로 고치지 않고 원문 확인 후 바로잡습니다.</p>
      <div class="v-hist"><table><thead><tr><th>날짜</th><th>대조 기록</th><th>일치</th><th>불일치</th><th>확인 불가</th><th>일치율</th></tr></thead><tbody>
      ${H.map(h => {
        const t = (h.passed || 0) + (h.flagged || 0) + (h.unverified || 0);
        return `<tr><td class="num">${esc(dotDate(h.date))}</td><td class="num">${fmtN(h.records)}</td><td class="num">${fmtN(h.passed)}</td><td class="num ${h.flagged ? 'red' : ''}">${fmtN(h.flagged)}</td><td class="num">${fmtN(h.unverified)}</td><td class="num"><span class="hbar"><i style="width:${pct(h.passed, t)}%"></i></span>${pct(h.passed, t)}%</td></tr>`;
      }).join('')}
      </tbody></table></div>
      <p class="cst-note sm">확인 불가 = 원천이 하나뿐이라 서로 맞춰 볼 대상이 없는 기록(보도 1곳에만 나온 판결 등)</p>
    </details>`;
  }

  Promise.allSettled([json('data/content.json'), json('data/cross_validation.json')]).then(([c, v]) => {
    const C = c.status === 'fulfilled' ? c.value : null, V = v.status === 'fulfilled' ? v.value : null;
    const html = sentencing(C?.sentencing_news) + trend(V);
    if (!html) return;
    box.innerHTML = html;
    box.hidden = false;
  });
})();
