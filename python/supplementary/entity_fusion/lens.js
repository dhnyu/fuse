// Additional presets in the existing comparison form.
const modes = {
  auditInit: "1.1-C · Raw / Init / 학습",
  auditFlow: "1.1-C · 융합 과정",
  auditDrop: "1.1-C · 융합 유무",
  auditDims: "1.1-C · E8 차원",
  auditPair: "1.1-C · E7 / E8",
  auditCustom: "1.1-C · 개별 패널",
};
const stageNames = {
  geometry: "Geometry",
  semantic: "Semantic",
  GS: "Concat-GS",
  GST: "Concat-GST",
  normalized: "Normalized-GS",
  pre: "Pre-LN",
  fused: "Fused",
};
const eights = ["E8-112", "E8-96", "E8-64", "E8-48"],
  controls = ["who", "representation", "panelSeed", "moment"];
const stagesFor = (v) =>
  v === "Raw"
    ? ["fused"]
    : v.startsWith("E7")
      ? Object.keys(stageNames)
      : ["geometry", "semantic", "GS", "normalized"];
const modelList = [...dims, ...eights],
  moments = ["best", "final", "init", "joint", ...Array.from({ length: 61 }, (_, i) => String(i))];
const auditMode = () => $("mode").value.startsWith("audit");
for (const [id, text] of Object.entries(modes)) $("mode").add(new Option(text, id));
if (modes[params.get("mode")]) $("mode").value = params.get("mode");
$("focus").parentElement.querySelector("b").textContent = "객체 비교";
$("seed").parentElement.firstChild.textContent = "Seed ";
$("controls").insertAdjacentHTML("afterbegin", '<div id="panels" style="padding:8px 0"></div>');
const selectList = (options, val, names = {}) =>
  options
    .map(
      (x) =>
        '<option value="' + x + '" ' + (x === val ? "selected" : "") + ">" + esc(names[x] ?? x) + "</option>",
    )
    .join("");
let customRows = [
  ["E7-96", "pre", "152973715", "best"],
  ["E8-96", "GS", "152973715", "best"],
];
if (params.get("mode") === "auditCustom" && params.has("panels"))
  customRows = JSON.parse(params.get("panels"));
function drawPanelControls() {
  const el = $("panels");
  el.innerHTML =
    customRows
      .map(
        ([v, s, seed, ep], i) =>
          '<div class="bar"><b>패널 ' +
          (i + 1) +
          "</b>" +
          [
            selectList(["Raw", ...modelList], v),
            selectList(stagesFor(v), s, stageNames),
            selectList(["152973715", "101", "202"], seed),
            selectList(v.startsWith("E8") ? moments : moments.filter((x) => x !== "joint"), ep),
          ]
            .map((str, j) => '<select class="' + controls[j] + '">' + str + "</select>")
            .join("") +
          "<button>삭제</button></div>",
      )
      .join("") + '<button id="addPanel">패널 추가</button>';
  [...el.querySelectorAll(".bar")].forEach((row, i) => {
    [...row.querySelectorAll("select")].forEach(
      (x, j) =>
        (x.onchange = () => {
          customRows[i][j] = x.value;
          if (j === 0) {
            if (!stagesFor(x.value).includes(customRows[i][1])) customRows[i][1] = stagesFor(x.value).at(-1);
            if (!x.value.startsWith("E8") && customRows[i][3] === "joint") customRows[i][3] = "best";
            drawPanelControls();
          }
          load();
        }),
    );
    row.querySelector("button").onclick = () => {
      if (customRows.length > 1) {
        customRows.splice(i, 1);
        drawPanelControls();
        load();
      }
    };
  });
  $("addPanel").onclick = () => {
    if (customRows.length < 16) {
      customRows.push([...customRows.at(-1)]);
      drawPanelControls();
      load();
    }
  };
}
drawPanelControls();
$("panels").insertAdjacentHTML(
  "beforebegin",
  '<div class="bar" id="auditControls"><b>모델</b><select id="auditModel"></select><b>표현</b><select id="auditStage"></select><span>학습 시점은 아래 Epoch에서 선택 · Best의 두 숫자는 기하/의미 순서 · POI 기하 제외</span></div>',
);
$("auditModel").innerHTML = selectList(modelList, params.get("auditModel") || "E7-96");
const resetStage = (s) => {
  $("auditStage").innerHTML = selectList(stagesFor($("auditModel").value), s, stageNames);
};
resetStage(params.get("auditStage") || "GS");
$("auditModel").onchange = () => {
  resetStage("GS");
  load();
};
$("auditStage").onchange = () => load();
const bSettings = settings,
  bComparison = comparison,
  bDashboard = dashboard;
settings = () => {
  if (auditMode()) $("stage").value = "fused";
  let p = bSettings(),
    mode = $("mode").value;
  $("panels").hidden = mode !== "auditCustom";
  $("auditControls").style.display = mode === "auditInit" || mode === "auditFlow" ? "flex" : "none";
  $("auditStage").hidden = mode === "auditFlow";
  $("focus").hidden = auditMode();
  $("stage").hidden = auditMode();
  if (!auditMode()) return p;
  const model = $("auditModel").value,
    rep = $("auditStage").value,
    seed = $("seed").value,
    ep = $("epoch").value;
  const panel = (v, s = "GS", e = ep) => [v, s, seed, e];
  const raw = panel("Raw", "fused"),
    v7 = "E7-96",
    v8 = "E8-96";
  const sets = {
    auditInit: [raw, panel(model, rep, "0"), panel(model, rep)],
    auditFlow: [raw, ...stagesFor(model).map((s) => panel(model, s))],
    auditDrop: [panel(v7, "fused"), panel(v7), panel(v8), panel(v8, "normalized")],
    auditDims: eights.map((v) => panel(v)),
    auditPair: [panel(v7, "fused", "0"), panel(v7, "fused"), panel(v8, "GS", "0"), panel(v8)],
    auditCustom: customRows,
  };
  p.set("panels", JSON.stringify(sets[mode]));
  p.set("auditModel", model);
  p.set("auditStage", rep);
  return p;
};
comparison = (el, r) => {
  bComparison(el, r);
  if (!r.semantic) return;
  const info = ["geometry", "semantic"]
    .filter((x) => r[x])
    .map((x) => [x, fmt(r[x].cos, 4), fmt(r[x].query), fmt(r[x].norm)]);
  el.insertAdjacentHTML("beforeend", table(["모달리티", "cos", "질의 norm", "이웃 norm"], info));
};
let auditData;
dashboard = async () => {
  await bDashboard();
  auditData ??= await (await fetch("/audit")).json();
  if ($("auditBox")) return;
  const a = auditData;
  $("dashboard").insertAdjacentHTML(
    "afterbegin",
    `<section id="auditBox" style="overflow:auto">
 <h2>1.1-C　융합 단계와 독립 학습</h2>
 <div class="bar"><select id="sourcePart"><option>validation</option><option>evaluation</option></select>
 <select id="entityPart"><option value="B">건물</option><option value="R">도로</option><option value="P">POI</option></select>
 <select id="statePart"><option>best</option><option>init</option><option>final</option><option>joint</option></select>
 <select id="seedPart"><option>152973715</option><option>101</option><option>202</option></select>
 <select id="runPart">${selectList(Object.keys(a.history), "E8-96")}</select></div>
 <div id="auditCurve"></div><p>단계별 의미 판독은 용도·등급 Macro F1 또는 POI 경로5 정확도. Δ는 해당 Init 대비. F는 Fourier 코사인. MLP F는 진폭 단위 조정 결과. 분산과 norm은 평가 표본 기준.</p>
 <div id="auditRows"></div><h3>비용과 이웃 품질 · Top 5</h3><p>효율 경계는 현재 분할과 시드의 동일 유형 안에서 출력 바이트를 줄이고 선형 의미 판독과 Fourier를 높이는 조건이다. POI는 의미만 사용한다. 검색 오차는 건물 1−IoU 또는 도로 Hausdorff 거리. 일치는 용도·등급 또는 동일 L5 제외 접두 깊이.</p><div id="paretoRows"></div></section>`,
  );
  function display() {
    const k = $("entityPart").value,
      rows = a[$("sourcePart").value].filter((r) => r.kind === k && r.state === $("statePart").value);
    const chosen = rows.filter((r) => r.seed == +$("seedPart").value);
    const v = $("runPart").value,
      h = a.history[v],
      ys = ["loss", "val_loss", "val_geo", "val_sem"].map((key) =>
        h.map((r) => Math.log10(Math.max(r[key], 1e-10))),
      );
    $("auditCurve").innerHTML = "<p>" + v + "　0–60 · log₁₀　학습 / 검증 / 검증 기하 / 검증 의미</p>";
    linechart(canvas($("auditCurve"), 760, 158), ys, Math.min(...ys.flat()), Math.max(...ys.flat()), [
      ...colors,
      "#b68e00",
    ]);
    const f = (x) => fmt(x, 4),
      name = (r) => (r.family === "E8-96" && ["GST", "normalizedT"].includes(r.stage) ? "E8-112" : r.family);
    $("auditRows").innerHTML = table(
      ["모델", "단계", "Linear", "Δ", "MLP", "Δ", "F", "MLP F", "norm", "분산", "rank/d", "3 seed 평균 ± SD"],
      chosen.map((r) => {
        const z = rows
          .filter((x) => x.family === r.family && x.stage === r.stage && x.score != null)
          .map((x) => x.score);
        const m = z.reduce((a, b) => a + b, 0) / z.length;
        return [
          name(r),
          r.stage,
          ...[
            r.score,
            r.delta_score,
            r.score_mlp,
            r.delta_score_mlp,
            r.fourier,
            r.scaled,
            r.norm,
            r.variance,
            r.ratio,
          ].map(f),
          z.length ? f(m) + " ± " + f(Math.sqrt(z.reduce((s, x) => s + (x - m) ** 2, 0) / 2)) : "—",
        ];
      }),
    );
    const candidates = chosen.filter((r) => !["semantic", "geometry"].includes(r.stage));
    $("paretoRows").innerHTML =
      table(
        ["모델", "단계", "바이트", "Encoder¹", "오차", "일치", "Δ일치", "축 차이", "효율 경계"],
        candidates.map((r) => {
          const dominated = candidates.some(
            (t) =>
              t.dim <= r.dim &&
              t.score >= r.score &&
              (k === "P" || t.fourier >= r.fourier) &&
              (t.dim < r.dim || t.score > r.score || (k !== "P" && t.fourier > r.fourier)),
          );
          const c = a.cost.find((x) => x.kind === k && x.model === r.model);
          return [
            name(r),
            r.stage,
            r.dim * 4,
            c.encoder,
            f(r.shape),
            f(r.agreement),
            f(r.delta_agreement),
            f(r.axis),
            dominated ? "" : "●",
          ];
        }),
      ) + "<small>¹ 전체 원 모델의 학습 가능 Encoder 파라미터 기준. 고정 Type 48개 제외.</small>";
  }
  for (const key of ["sourcePart", "entityPart", "statePart", "seedPart", "runPart"])
    $(key).onchange = display;
  display();
};
$("auditControls").insertAdjacentHTML(
  "beforeend",
  '<button id="buildingCase">건물 사례</button><button id="roadCase">도로 사례</button>',
);
for (const [id, k, row] of [
  ["buildingCase", "B", 686197],
  ["roadCase", "R", 17271],
]) {
  $(id).onclick = () => {
    $("k").value = k;
    $("auditModel").value = "E7-96";
    resetStage("GS");
    $("mode").value = "auditFlow";
    $("count").value = "5";
    $("epoch").value = "best";
    $("seed").value = "152973715";
    $("scale").value = "metric";
    load({ row });
  };
}
