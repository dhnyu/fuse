// Loaded into the same page before the initial query.
const dims = ["E7-128", "E7-96", "E7-64", "E7-32"],
  newModels = ["E3-Fixed-L6", "E3-Fixed-L5", ...dims];
labels.E3 = "E3 Legacy";
$("controls").insertAdjacentHTML(
  "afterbegin",
  `<div class="bar"><b>1.1-B</b>
<select id="mode"><option value="">기존 비교</option><option value="raw">Raw · Init · Final</option><option value="states">Init · Best · Final</option><option value="final">차원별 Final</option><option value="zero">차원별 Init</option><option value="width">차원별 선택 Epoch</option><option value="fix">전처리 · 깊이</option><option value="drop">위치 · 환경 제거</option><option value="custom">직접 지정</option></select>
<select id="focus">${[...dims, ...newModels.slice(0, 2), "E3", "E4", "E5"].map((v) => "<option>" + v + "</option>").join("")}</select>
<label>E7 seed <select id="seed"><option>152973715</option><option>101</option><option>202</option></select></label>
<select id="policy"><option value="include">POI 전체</option><option value="exclude6">같은 전체 경로 제외</option><option value="exclude5">같은 L5 경로 제외</option></select>
<select id="scale"><option value="metric">공통 축척</option><option value="unit">크기 정규화</option></select>
<input id="custom" style="width:95%" aria-label="모델@epoch 목록" value="Raw,E0,E1,E2-15,E2-60,E3,E4,E5,E3-Fixed-L6,E3-Fixed-L5,E7-128@0,E7-128@best,E7-96,E7-64,E7-32" /></div>`,
);
const studyFields = ["mode", "seed", "focus", "policy", "custom", "scale"],
  priorSettings = settings,
  priorRender = render,
  priorComparison = comparison,
  priorDashboard = dashboard;
for (const key of studyFields) {
  if (params.has(key)) $(key).value = params.get(key);
  $(key).onchange = () => load();
}
settings = () => {
  const p = priorSettings(),
    mode = $("mode").value;
  $("custom").hidden = mode !== "custom";
  $("models").style.display = mode ? "none" : "flex";
  for (const k of ["all", "none"]) $(k).hidden = !!mode;
  for (const opt of $("stage").options)
    if (["position", "context", "environment"].includes(opt.value)) opt.disabled = !!mode;
  if (mode && $("stage").selectedOptions[0].disabled) {
    $("stage").value = "fused";
    p.set("stage", "fused");
  }
  if (mode) for (const key of studyFields) p.set(key, $(key).value);
  return p;
};
const extent = (x) => Math.max(1, ...x.paths.flat(2).map(Math.abs));
render = () => {
  if (!result || tab === "dash") return;
  for (const r of result.results) labels[r.model] ??= r.model;
  const limit = Math.max(extent(result.query), ...result.results.flatMap((r) => r.neighbors.map(extent)));
  window.comparisonScale = (x) =>
    !result.other || $("k").value === "P" ? null : $("scale").value === "unit" ? extent(x) : limit;
  priorRender();
  if (!result.other) return;
  if ($("scale").value === "unit" && $("k").value !== "P")
    $("notes").innerHTML = $("notes").innerHTML.replace("같은 축척", "개별 크기 정규화");
  const q = result.query;
  if (q.correct)
    $("query").insertAdjacentHTML(
      "beforeend",
      "<p>위는 기존 입력<br><b>원천 · 수정 L" +
        q.correct.length +
        "</b><br>" +
        q.correct.map(esc).join(" › ") +
        "</p>",
    );
  $("query").insertAdjacentHTML("beforeend", "<p>같은 원천의 다른 장면 " + result.other.length + "건</p>");
  for (const r of result.other) {
    const b = document.createElement("button");
    b.textContent = r.scene + (r.cut ? " · 절단" : "");
    b.onclick = () => load({ row: r.row });
    $("query").append(b);
  }
};
comparison = (el, r) => {
  priorComparison(el, r);
  if (!r.rank) return;
  const q = result.query,
    delta = r.change,
    attr = q.correct || Object.values(q.category),
    y = r.correct || Object.values(r.category);
  const diff = q.correct
    ? "공통 깊이 " +
      attr.filter((x, j) => x === y[j] && attr.slice(0, j).every((v, i) => v === y[i])).length +
      "<br>" +
      y.map(esc).join(" › ")
    : "Δ크기 " +
      fmt(r.size - q.size) +
      " · 축차 " +
      fmt(q.angle == null || r.angle == null ? null : Math.abs(((q.angle - r.angle + 270) % 180) - 90)) +
      "°<br>범주 일치 " +
      attr.filter((x, j) => x != null && x === y[j]).length +
      "/" +
      attr.length +
      " · Δ수치 " +
      Object.keys(q.numeric)
        .filter((k) => !k.startsWith("object_"))
        .map((k) => fmt(r.numeric[k] == null || q.numeric[k] == null ? null : r.numeric[k] - q.numeric[k]))
        .join(" / ");
  el.insertAdjacentHTML(
    "beforeend",
    "<p><b>" +
      r.rank +
      "위 · Init 대비 " +
      (delta == null ? "—" : (delta > 0 ? "+" : "") + delta) +
      "</b><br>" +
      diff +
      "</p>",
  );
};
let study;
dashboard = async () => {
  await priorDashboard();
  study ??= await (await fetch("/study")).json();
  const parent = $("dashboard");
  if ($("studyBox")) return;
  parent.insertAdjacentHTML(
    "afterbegin",
    '<section id="studyBox" style="overflow:auto"><h2>1.1-B　정보 보존과 비용</h2><select id="sample"><option>validation</option><option>all</option></select> <select id="which"><option>best</option><option>final</option></select> <select id="feature"><option>fused</option><option>geometry</option><option>semantic</option></select> <select id="curve"></select><div id="trace"></div><div id="studyTable"></div></section>',
  );
  for (const v in study.history) $("curve").add(new Option(v, v));
  function show() {
    const v = $("curve").value,
      history = study.history[v],
      keys = ["loss", "val_loss", "val_geo", "val_sem"];
    $("trace").innerHTML =
      "<p>" + v + " · Best e" + study.best[v] + " · 로그 축　학습 / 검증 / 검증 기하 / 검증 의미</p>";
    const ys = keys.map((k) => history.map((r) => Math.log10(Math.max(1e-9, r[k]))));
    linechart(canvas($("trace"), 780, 170), ys, Math.min(...ys.flat()), Math.max(...ys.flat()), [
      ...colors,
      "#af8000",
    ]);
    const rows = study.probe
      .filter(
        (r) =>
          r.group === $("sample").value && r.stage === $("feature").value && r.state === $("which").value,
      )
      .sort((a, b) => a.model.localeCompare(b.model) || a.kind.localeCompare(b.kind));
    $("studyTable").innerHTML = table(
      [
        "모델_시드",
        "유형",
        "e",
        "Encoder",
        "MAC",
        "Best rank",
        "rank/d",
        "Fourier",
        "Δ",
        "용도·등급·경로5 F1",
        "Δ",
      ],
      rows.map((r) => {
        const match = (x) => x.model === r.model && x.kind === r.kind,
          c = study.cost.find(match),
          h = study.rank.find(match),
          key = { B: "A9_f1", R: "ROAD_RANK_f1", P: "path5_f1" }[r.kind];
        return [
          r.model,
          r.kind,
          r.epoch,
          c.enc,
          c.enc_mac,
          fmt(h.rank),
          fmt(h.ratio),
          ...[r.fourier, r.delta_fourier, r[key], r["delta_" + key]].map((x) => fmt(x, 4)),
        ];
      }),
    );
  }
  for (const k of ["curve", "sample", "feature", "which"]) $(k).onchange = show;
  show();
};
