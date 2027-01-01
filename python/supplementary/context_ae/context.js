(() => {
  const el = (id) => document.getElementById("cx" + id),
    val = (id) => el(id).value,
    esc = (s) =>
      String(s)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;"),
    opt = (arr, v) =>
      arr
        .map(
          (i) =>
            "<option " +
            (i == v ? "selected" : "") +
            ">" +
            esc(i) +
            "</option>",
        )
        .join(""),
    sel = (id, arr, v) =>
      '<select id="cx' + id + '">' + opt(arr, v) + "</select>",
    inp = (id, v, w = 80) =>
      '<input id="cx' + id + '" value="' + v + '" style="width:' + w + 'px">',
    checks = {
      masked: "M1 검색",
      norm: "블록별 L2",
      mixed: "유형 통합",
      exclude: "동일 원천 제외",
      solo: "개체만",
      all: "이웃 전체",
      B: "건물",
      R: "도로",
      P: "POI",
    },
    presets = [
      "A 문맥화 전후",
      "B 초기와 학습",
      "C 구조",
      "D 그래프",
      "E 층별",
      "F E8 사전학습",
      "G 직접 구성",
    ],
    model = (a = "C5-3L", g = 4, pre = 1) =>
      a + "_" + g + "_3_" + pre + "_152973715_all",
    best = model(),
    start = "init",
    end = "best",
    c = "c",
    z = "z",
    e = "e",
    views = [
      [
        [best, end, e],
        [best, start, c],
        [best, end, c],
        [best, end, z],
      ],
      [
        [best, end, e],
        [best, start, c],
        [best, end, c],
        [best, start, z],
        [best, end, z],
      ],
      ["C0", "C1b", "C3", "C4", "C5-3L"].map((a) => [model(a, 7), end, c]),
      [0, 4, 7, 8].map((g) => [model("C5-3L", g), end, c]),
      [e, "l1", "l2", "l3"].map((r) => [best, end, r]),
      [start, end].flatMap((x) =>
        [0, 1].map((i) => [model("C5-3L", 4, i), x, c]),
      ),
    ],
    auditPresets = [
      "2.1-C A 초기와 학습",
      "2.1-C B G4 구조",
      "2.1-C C 독립 학습 깊이",
      "2.1-C D 관계 입력",
      "2.1-C E 자기 의미",
      "2.1-C F 방향 민감도",
      "2.1-C G 거리 동점",
      "2.1-C H 직접 구성",
    ],
    epochs = [
      "init",
      "best",
      "final",
      ...Array.from({ length: 61 }, (_, i) => i),
    ],
    fields = [
      "split",
      "scene",
      "entity",
      "kind",
      "radius",
      "bg",
      "hop",
      "policy",
      "top",
      "distance",
      "mode",
      "drop",
      "second",
      "layer",
      "head",
      "preset",
      ...Object.keys(checks),
    ];
  const panel = (stage = c, mode = "U", ep = end, run = best) => [
    run,
    ep,
    stage,
    mode,
    "global",
  ];
  views.push(
    null,
    [panel(e), panel(c, "U", start), panel(), panel(z, "U", start), panel(z)],
    ["C1a", "C3", "C4", "C5-1L", "C5", "C5-3L"].map((a) =>
      panel(c, "U", end, model(a)),
    ),
    [
      panel(e),
      ...["C5-1L", "C5", "C5-3L"].map((a) => panel(c, "U", end, model(a))),
    ],
    [0, 1, 2, 3].map((l) =>
      panel(c, "U", end, best.replace("_4_3_", "_4_" + l + "_")),
    ),
    [
      panel(e),
      panel(),
      panel(c, "LOO"),
      panel(c, "Z"),
      panel(z),
      panel(z, "LOO"),
    ],
    ["U", "X", "Y", "90", "180", "zeroD"].map((m) => panel(c, m)),
    ["U", "T1", "T2", "T3", "Tall"].map((m) => panel(c, m)),
    [panel(), panel(c, "LOO")],
  );
  const audit = () => specs[0].length == 5;
  let specs = views[0],
    runs = [],
    result,
    seq = 0,
    stats;
  document
    .querySelector("nav")
    .insertAdjacentHTML(
      "beforeend",
      '<button data-tab="context" id="cxTab">문맥화</button>',
    );
  document.querySelector("main").insertAdjacentHTML(
    "beforeend",
    `<section hidden id="cxView">
<style>
#cxView{font-size:13px;color:#18353c} #cxView .line{display:flex;gap:7px;align-items:center;flex-wrap:wrap;margin:8px 0} #cxView :is(input,select,button){padding:6px;font-size:13px}
#cxView .card,#cxView details{padding:10px;border-radius:10px;border:1px solid #d2dedf;background:white;margin:6px 0;min-width:0}
main:has(#cxView:not([hidden])){max-width:1920px}
#cxCards{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(266px,1fr);overflow:auto;gap:10px}
#cxView canvas{width:100%;cursor:crosshair;display:block} #cxView h3{margin:4px 0} #cxView .mini{font-size:12px;overflow-wrap:anywhere;margin:5px 0}
#cxView .tray{overflow:auto;max-height:440px} #cxView th,#cxView td{padding:5px;white-space:nowrap;text-align:left} #cxView summary{font-weight:700;cursor:pointer}
#cxMsg{background:#113f48;border-radius:9px;padding:12px;color:white} #cxView .score{color:#007263;font-weight:700}
#cxView .hit{padding:6px;border-top:1px solid #d1dfdf;margin-top:8px} #cxView .query{background:#eaf5f3;padding:6px}
#cxCards .hit canvas,#cxCards .query canvas{height:auto;aspect-ratio:1} #cxCards .hit button{float:none}
#cxCards .cxTies{display:flex;gap:5px;flex-wrap:wrap;margin:4px 0;font-size:12px}
#cxCards .cxTies b{padding:2px 5px;border-radius:4px;background:#dcf3f2;color:#066164}
#cxCards .cxTies .added{background:#e3f6e8;color:#136537}
#cxCards .cxTies .lost{background:#ffe6ec;color:#a11a36}
#cxCards .modeNote{font-weight:600;color:#214c65;margin:4px 0}
</style>
<div class="card">
<div class="line">${sel("split", ["training", "validation", "evaluation"], "evaluation")} 장면 ${inp("scene", "1127", 206)} Entity ${inp("entity", "", 50)} ${sel("kind", ["B", "R", "P"], "P")} 원천 ID ${inp("source", "", 175)} <button id="cxGo">조회</button><button id="cxRandom">무작위</button></div>
<div class="line">분류명 ${inp("word", "", 105)}<button id="cxFind">탐색</button><span id="cxExamples"></span> 두 번째 장면,ID ${inp("second", "", 102)} <button id="cxPair">나란히</button></div>
<div class="line">${sel("preset", presets)} ${sel("policy", ["any", "same", "other"])} Top ${sel("top", [1, 3, 5, 10, 20], 3)} 최소 거리(m) ${inp("distance", 0, 55)} 반경(m) ${sel("radius", [25, 50, 100, 250], 50)} Hop ${sel("hop", [1, 2, 3], 1)} 배경 ${sel("bg", ["off", "lc", "dem"])}</div>
<div class="line">${Object.entries(checks)
      .map(
        ([id, title]) =>
          '<label><input type="checkbox" id="cx' +
          id +
          '" ' +
          (["B", "R", "P", "exclude"].includes(id) ? "checked" : "") +
          ">" +
          title +
          "</label>",
      )
      .join(" ")}</div>
<div class="line">예측 ${sel("mode", ["M1", "M2", "M3"])} 제거할 이웃 ID ${inp("drop", "", 60)} <button id="cxRerun">재추론</button> Attention 층 ${sel("layer", [1, 2, 3])} Head ${sel("head", [1, 2, 3, 4])}
<button id="cxUrl">URL 복사</button><button id="cxPng">PNG</button><button id="cxCsv">CSV</button></div>
<details id="cxSettings"><summary>패널별 구조 · 그래프 · R · E8 학습 여부 · seed · Epoch · 표현</summary><div id="cxSpec"></div><button id="cxAdd">패널 추가</button><button id="cxApply">비교 적용</button></details>
<div class="mini">e = Entity 96 · c = Context 32 · z = 연결 128 · l = 층 출력. same / other는 용도·도로 등급·POI L5 경로 기준입니다. M1 검색은 대상과 M1 후보의 의미를 제거합니다. 예측은 항상 마스킹합니다. 지도 위 점을 클릭하거나 결과를 새 기준으로 선택하세요.</div>
<div id="cxGuide" hidden class="mini"><b>2.1-C</b> · 기본 C5는 독립 학습 2층, l1–l3은 내부 출력입니다. 직접 구성에서 패널별 조건을 변경하세요.<br>
U 자기 의미 제공 · LOO 한 대상만 마스킹 · Z 자기 의미만 0, flag 0 · M1 고정 마스크와 기준 객체 · 결합 시 원래 Entity 유지(M1 제외). X/Y는 해당 성분 부호 반전, 90/180은 반시계 회전, zeroD는 변위 제거입니다. 지도는 실제 위치입니다.<br>
T1–T5는 난수 시드, Tall은 경계 동점 전체입니다. 청록 공통 · 초록 추가 · 빨강 제외. 특수 진단은 학습 E8 및 G4에서 패널 필터당 최대 512개를 재추론합니다. 예측 상세와 Attention·제거는 선택한 M1–M3 조건입니다.
<div id="cxCases" class="line"></div></div>
</div><div id="cxMsg"></div><div id="cxCards"></div>
<details id="cxStats"><summary>정량 대시보드 · 검증 / 평가</summary><div id="cxChart"></div></details></section>`,
  );
  function state() {
    const p = new URLSearchParams({
      tab: "context",
      panels: JSON.stringify(specs),
    });
    for (let id of fields)
      if (id in checks) {
        if (el(id).checked) p.set(id, "1");
      } else if (val(id) !== "") p.set(id, val(id));
    return p;
  }
  function save() {
    if (tab == "context") history.replaceState(null, "", "?" + state());
  }
  function settings() {
    el("Spec").innerHTML = specs
      .map(
        ([v, ep, r, mode, policy], i) =>
          '<div class="line">' +
          (i + 1) +
          sel("run" + i, runs, v) +
          sel("ep" + i, epochs, ep) +
          sel("rep" + i, [e, c, z, "l1", "l2", "l3"], r) +
          (mode
            ? sel(
                "condition" + i,
                [
                  "U",
                  "LOO",
                  "Z",
                  "M1",
                  "X",
                  "Y",
                  "90",
                  "180",
                  "random",
                  "zeroD",
                  "T1",
                  "T2",
                  "T3",
                  "T4",
                  "T5",
                  "Tall",
                ],
                mode,
              ) +
              sel("criterion" + i, ["global", "any", "same", "other"], policy)
            : "") +
          '<button data-remove="' +
          i +
          '">삭제</button></div>',
      )
      .join("");
    el("Spec")
      .querySelectorAll("button")
      .forEach(
        (b) =>
          (b.onclick = () => {
            read();
            if (specs.length > 1) specs.splice(+b.dataset.remove, 1);
            settings();
          }),
      );
  }
  function read() {
    specs = specs.map((v, i) => [
      val("run" + i),
      val("ep" + i),
      val("rep" + i),
      ...(v.length == 5 ? [val("condition" + i), val("criterion" + i)] : []),
    ]);
  }
  el("Add").onclick = () => {
    read();
    if (specs.length < 8) specs.push(audit() ? panel() : [best, end, c]);
    settings();
  };
  el("Apply").onclick = () => {
    read();
    el("preset").selectedIndex = audit() ? 14 : 6;
    run();
  };
  el("preset").onchange = () => {
    let i = el("preset").selectedIndex;
    if (i == 6) {
      el("Settings").open = true;
      return;
    }
    if (i == 14) el("Settings").open = true;
    el("masked").checked = false;
    specs = views[i].map((a) => [...a]);
    settings();
    run();
  };
  function reset() {
    el("drop").value = "";
    el("second").value = "";
  }
  el("Go").onclick = () => {
    reset();
    run({ source: val("source") });
  };
  el("Pair").onclick = el("Rerun").onclick = () => run();
  el("Random").onclick = () => {
    reset();
    run({ random: "1" });
  };
  function find(word) {
    reset();
    run({ word });
  }
  el("Find").onclick = () => find(val("word"));
  for (const x of ["편의점", "카페", "음식점", "은행", "서점", "학교"]) {
    let b = document.createElement("button");
    b.textContent = x.split("|")[0];
    b.onclick = () => find(x);
    el("Examples").append(b);
  }
  for (let id of [
    "split",
    "kind",
    "radius",
    "bg",
    "top",
    "policy",
    "mode",
    ...Object.keys(checks),
  ])
    el(id).onchange = () => {
      if (["kind", "split"].includes(id)) {
        reset();
        el("entity").value = "";
        if (id == "split") el("scene").value = "0";
        return run({ random: "1" });
      }
      if (["all", "B", "R", "P", "solo"].includes(id)) {
        show();
        return;
      }
      run();
    };
  for (let id of ["hop", "head", "layer"]) el(id).onchange = () => show();
  el("Url").onclick = () => navigator.clipboard.writeText(location.href);
  async function fetchData(u) {
    let r = await fetch("/context?" + u);
    if (!r.ok) throw Error(await r.text());
    return r.json();
  }
  async function run(extra = {}) {
    const no = ++seq;
    el("Msg").textContent = "공통 후보군 검색 · 마스킹 및 이웃 제거 추론 중…";
    try {
      if (!runs.length) {
        runs = await fetchData("list=1");
        if (runs.includes(model("C5-1L"))) {
          for (const label of auditPresets)
            el("preset").add(new Option(label, label));
          if (params.has("preset")) el("preset").value = params.get("preset");
          el("Guide").hidden = false;
          for (const item of await fetchData("cases=1")) {
            const btn = document.createElement("button");
            btn.textContent = item.title;
            btn.onclick = () => {
              reset();
              el("split").value = "evaluation";
              el("scene").value = item.scene;
              el("entity").value = item.local;
              el("second").value = item.second || "";
              el("policy").value = item.second ? "same" : "any";
              el("preset").selectedIndex = item.view;
              if (item.second) {
                el("preset").selectedIndex = 14;
                specs = [
                  panel(e),
                  panel(c, "U", start),
                  panel(),
                  panel(c, "LOO", start),
                  panel(c, "LOO"),
                  panel(z),
                ];
                settings();
                run();
              } else el("preset").onchange();
            };
            el("Cases").append(btn);
          }
        }
        settings();
      }
      el("masked").disabled = audit();
      let p = state();
      for (let [a, b] of Object.entries(extra)) if (b) p.set(a, b);
      let v = await fetchData(p);
      if (no != seq || tab != "context") return;
      result = v;
      el("scene").value = v.scene;
      el("entity").value = v.entity;
      el("kind").value = v.kind;
      el("source").value = "";
      show();
    } catch (err) {
      if (no == seq) {
        el("Msg").textContent = "확인 필요 · " + err;
        el("Cards").innerHTML = "";
      }
    }
  }
  function jump(m, a = m.entity) {
    reset();
    el("scene").value = m.scene;
    el("entity").value = a;
    run();
  }
  const fmt = (v) => (typeof v == "number" ? Number(v.toFixed(4)) : v);
  function paint(cv, m, pred) {
    let g = cv.getContext("2d"),
      r = +val("radius"),
      f = 300 / r,
      x = (a) => 300 + a * f,
      y = (b) => 300 - b * f,
      points = new Map(m.points.map((q) => [q[0], q])),
      layer = +val("layer") - 1,
      h = +val("head") - 1,
      weights = pred?.weights[layer],
      on = (i) => el("BRP"[i]).checked;
    g.fillStyle = "#cdd7d9";
    g.fillRect(0, 0, 600, 600);
    g.save();
    g.beginPath();
    g.rect(x(m.center[0] - 250), y(m.center[1] + 250), 500 * f, 500 * f);
    g.clip();
    g.fillStyle = "#f7faf8";
    g.fillRect(0, 0, 600, 600);
    if (m.raster) {
      let [u, v, d, z] = m.raster;
      g.globalAlpha = 0.32;
      z.forEach((a, i) =>
        a.forEach((b, j) => {
          if (b != null) {
            g.fillStyle =
              val("bg") == "lc"
                ? "hsl(" + b * 77 + " 55% 50%)"
                : "hsl(145 25% " + Math.max(10, 90 - b / 3) + "%)";
            g.fillRect(x(u + j * d), y(v - i * d), f * d + 0.6, f * d + 0.6);
          }
        }),
      );
      g.globalAlpha = 1;
    }
    function draw(q) {
      let [a, u, v, t, l, parts] = q,
        own = a == m.entity;
      if (!own && (!on(t) || el("solo").checked)) return;
      let active = l > 0 && l <= +val("hop"),
        color = own
          ? "#e04412"
          : active
            ? ["", "#00787b", "#6770ce", "#af66a6"][l]
            : ["#c8d4d4", "#8297a2", "#b8a487"][t];
      if (m.added?.includes(a)) color = "#10a440";
      if (m.removed?.includes(a)) {
        color = "#dc274b";
        active = true;
      }
      g.fillStyle = g.strokeStyle = color;
      g.lineWidth = own ? 6 : active ? 4 : 2;
      if (t == 2) {
        g.beginPath();
        g.arc(x(u), y(v), own ? 11 : active ? 7 : 3, 0, 2 * Math.PI);
        g.fill();
        return;
      }
      g.beginPath();
      parts.forEach((part) =>
        part.forEach(([a, b], i) =>
          i ? g.lineTo(x(a), y(b)) : g.moveTo(x(a), y(b)),
        ),
      );
      if (!t) {
        g.globalAlpha = 0.65;
        g.fill("evenodd");
        g.globalAlpha = 1;
      }
      g.stroke();
    }
    m.points.filter((q) => !q[4]).forEach(draw);
    m.points.filter((q) => q[4] > 0).forEach(draw);
    const samePoint = [0, 0, 0];
    if (!el("solo").checked)
      for (let [i, j, b, l] of m.links) {
        let a = points.get(i),
          q = points.get(j);
        if (!a || !q || l > +val("hop") || !on(q[3]) || !on(a[3])) continue;
        let w = l == 1 && weights ? weights[pred.neighbors.indexOf(j)]?.[h] : 0;
        let X = x(q[1]),
          Y = y(q[2]),
          dx = x(a[1]) - X,
          dy = y(a[2]) - Y,
          ang = Math.atan2(dy, dx);
        // Coincident representatives have no arrow direction.
        if (!dx && !dy) {
          if (l == 1) samePoint[m.added?.includes(j) ? 1 : 0]++;
          continue;
        }
        g.strokeStyle = ["", "#167477", "#6558a2", "#944877"][l];
        if (l == 1 && m.added?.includes(j)) g.strokeStyle = "#10a440";
        g.lineWidth = 1 + 11 * (w || 0);
        g.globalAlpha = l == 1 ? 0.9 : 0.42;
        g.beginPath();
        g.moveTo(X, Y);
        g.lineTo(X + dx, Y + dy);
        g.stroke();
        g.save();
        g.translate(X + dx * 0.45, Y + dy * 0.45);
        g.rotate(ang);
        g.beginPath();
        g.moveTo(-10, -6);
        g.lineTo(0, 0);
        g.lineTo(-10, 6);
        g.stroke();
        g.restore();
        g.globalAlpha = 1;
        if (l == 1) {
          g.fillStyle = "#113445";
          g.font = "bold 16px sans-serif";
          g.fillText("#" + j + " " + rel(b), X + 6, Y - 5);
        }
      }
    if (!el("solo").checked)
      for (const i of m.removed || []) {
        const q = points.get(i);
        if (!q || !on(q[3])) continue;
        draw(q);
        if (!q[1] && !q[2]) samePoint[2]++;
      }
    draw(points.get(m.entity));
    g.restore();
    const n = samePoint.reduce((a, b) => a + b, 0);
    cv.dataset.coincident = samePoint.join(",");
    if (n) {
      // Keep the true coordinate. Count retained, added and excluded direct neighbors.
      let phase = -Math.PI / 2;
      const colors = ["#00787b", "#158144", "#cf264a"];
      samePoint.forEach((v, k) => {
        if (!v) return;
        const end = phase + 2 * Math.PI * v / n;
        g.beginPath();
        g.arc(300, 300, 21, phase, end);
        g.strokeStyle = colors[k];
        g.lineWidth = 9;
        g.stroke();
        phase = end;
      });
      g.fillStyle = "rgba(255,255,255,.94)";
      g.fillRect(106, 335, 388, 39);
      g.font = "bold 22px sans-serif";
      g.textAlign = "center";
      g.fillStyle = "#173947";
      g.fillText("동일 좌표", 168, 363);
      samePoint.forEach((v, k) => {
        g.fillStyle = colors[k];
        g.fillText(["공통 ", "+", "−"][k] + v, [285, 380, 456][k], 363, 84);
      });
      g.textAlign = "left";
    }
    g.fillStyle = "#132f40";
    g.font = "bold 20px sans-serif";
    g.fillText("↑ N   ±" + r + " m", 13, 27);
    cv.onclick = (ev) => {
      let b = cv.getBoundingClientRect(),
        i = ((ev.clientX - b.left) * 600) / b.width,
        j = ((ev.clientY - b.top) * 600) / b.height;
      let a = m.points
        .filter((q) => on(q[3]))
        .map((q) => [Math.hypot(x(q[1]) - i, y(q[2]) - j), q[0]])
        .sort((a, b) => a[0] - b[0])[0];
      if (a && a[0] < 32) jump(m, a[1]);
    };
  }
  function rel(b) {
    return ["SN", "CNT", "WIT", "INT", "CON"]
      .filter((_, i) => b & (1 << i))
      .join("+");
  }
  function show() {
    if (!result) return;
    save();
    let { panels, maps, pred, n, full } = result;
    const base = maps[panels[0].map],
      templates = [],
      ties = panels.some(q => /^T([1-5]|all)$/.test(q.condition)),
      self = result.control;
    el("Msg").textContent =
      base.scene_id +
      " · " +
      base.kind +
      " #" +
      base.entity +
      " · " +
      base.source +
      " · " +
      base.title +
      " | " +
      n +
      "개 공통 후보 · " +
      (result.audit
        ? "2.1-C 실시간 · 공통 원천 고유 표본"
        : full
          ? "원천 고유 패널"
          : "실시간 계산 · 최대 1,024개") +
      " | 주황 기준 · 청록/보라/자주 1/2/3홉 · 화살표는 정보 흐름 · 회색은 관측창 밖" +
      (ties ? " · 동일 좌표의 고리는 공통 / 추가(+) / 제외(−) 이웃" : "");
    function thumb(ref, title, p, sim) {
      const a = maps[ref],
        id = templates.length;
      templates.push([a, p]);
      return (
        '<div class="' +
        (p ? "query" : "hit") +
        '"><h3>' +
        title +
        ' <span class="score">' +
        (sim == null ? "" : fmt(sim)) +
        '</span></h3><canvas id="cxMap' +
        id +
        '" width="600" height="600"></canvas><div class="mini">' +
        a.kind +
        " " +
        a.scene +
        " #" +
        a.entity +
        " · " +
        esc(a.title) +
        "<br>" +
        esc(a.source) +
        '</div><button data-jump="' +
        id +
        '">새 기준</button> <button data-pair="' +
        id +
        '">동일 의미 비교</button></div>'
      );
    }
    function scores(v) {
      return v
        .map((x) => {
          const ref = self?.pred.find((y) => y.key == x.key);
          return (
            '<div class="mini"><b>' +
            esc(x.key) +
            " · " +
            esc(x.truth ?? fmt(x.value)) +
            "</b> " +
            (x.rank ? "정답 " + x.rank + "위 · p " + fmt(x.prob) : "") +
            " · 손실 " +
            fmt(x.loss) +
            (ref ? " · ΔC0(Best) " + fmt(x.loss - ref.loss) : "") +
            (x.top
              ? "<ol>" +
                x.top
                  .map(([l, v]) => "<li>" + esc(l) + " " + fmt(v) + "</li>")
                  .join("") +
                "</ol>"
              : "") +
            "</div>"
          );
        })
        .join("");
    }
    el("Cards").innerHTML = panels
      .map((q) => {
        let d = pred[q.id],
          m = maps[q.map],
          w = d.weights[+val("layer") - 1],
          summary = m.kind == "P" ? q.predicted?.at(-1) : q.predicted?.[0],
          note = {
            U: "자기 의미 제공", LOO: "자기 의미만 마스킹", Z: "자기 의미 0 · 표시 꺼짐",
            M1: "20% 의미 마스킹", X: "입력 Δx 반전", Y: "입력 Δy 반전",
            90: "입력 변위 90° 회전", 180: "입력 변위 180° 회전",
            random: "간선별 변위 회전", zeroD: "입력 변위 제거",
          }[q.condition],
          list = d.neighbors.map((a, i) => [
            a,
            w?.[i]?.[+val("head") - 1],
            d.sensitivity.find((v) => v[0] == a),
            m.points.find((v) => v[0] == a),
          ]);
        list.sort((a, b) => (b[2]?.[1] ?? -1) - (a[2]?.[1] ?? -1));
        return (
          '<article class="card"><h3>' +
          esc(q.name.split("_")[0].replace(/^C5$/, "C5-2L")) +
          " · G" +
          q.name.split("_")[1] +
          (/^(C0|C1a|C1b)_/.test(q.name) ? "" : " R" + q.name.split("_")[2]) +
          " · " +
          q.stage +
          " · E" +
          q.epoch +
          '</h3><div class="mini">' +
          esc(q.name) +
          "</div>" +
          (q.condition
            ? '<div class="mini"><b>' +
              esc(q.condition) +
              " · " +
              esc(q.policy) +
              "</b> · Init 중복 " +
              fmt(q.overlap) +
              (ties
                ? '<div class="cxTies"><b>공통 ' + (d.neighbors.length - m.added.length) +
                  '</b><b class="added">추가 ' + m.added.length +
                  '</b><b class="lost">제외 ' + m.removed.length + '</b></div>'
                : '<div class="modeNote">' + esc(note ?? q.condition) + '</div>') +
              (summary?.top
                ? esc(summary.key) + " · " + esc(summary.truth) +
                  " → " +
                  esc(summary.top[0][0])
                : "") +
              "</div>"
            : "") +
          thumb(q.map, "기준", d) +
          "<details><summary>마스킹 예측 · " +
          val("mode") +
          " · " +
          d.masked +
          "개</summary>Semantic 32 → 0 · flag 1<br>속성 평균 손실 " +
          (d.pred.length
            ? fmt(d.pred.reduce((a, b) => a + b.loss, 0) / d.pred.length)
            : "유효 정답 없음") +
          scores(d.pred) +
          (d.after.length
            ? "제거 #" + d.removed + " · ΔL2 " + fmt(d.delta) + scores(d.after)
            : "") +
          "<b>독립 판독 · 평가 M1 F1</b>" +
          d.probe
            .map(
              (x) =>
                "<div>" +
                x.method +
                " E" +
                x.ep +
                " · " +
                fmt(Object.values(x)[2]) +
                "</div>",
            )
            .join("") +
          "</details>" +
          "<details><summary>직접 이웃 " +
          d.neighbors.length +
          ' · 가중치 / 제거 효과</summary><div class="mini">이웃과 연결된 모든 간선을 제거합니다. 첫 16개와 지정 ID를 직접 재계산한 뒤 ΔL2 순으로 정렬. Δp는 위 속성 순서, 차로는 예측값 차이. ' +
          (w ? "선 두께는 예측 시 가중치" : "선택한 층의 Attention 없음") +
          '</div><div class="tray">' +
          (m.removed || []).map(a => '<p style="color:#a11a36">제외 #' + a + ' · ' +
              esc(m.points.find(v => v[0] == a)?.[6]) + '</p>').join("") +
          list
            .slice(0, el("all").checked ? list.length : 5)
            .map(
              ([a, w, r, j]) =>
                '<p>' + (m.added?.includes(a) ? '<b style="color:#136537">추가 </b>' : '') +
                '<button data-removeid="' +
                a +
                '">#' +
                a +
                " 제거</button> " +
                esc(j[6]) +
                " · " +
                rel(m.links.find((x) => x[1] == a && x[3] == 1)?.[2]) +
                " · w " +
                (fmt(w) ?? "—") +
                "<br>" +
                (r
                  ? "ΔL2 " + fmt(r[1]) + " · Δp " + r[2].map(fmt).join(" / ")
                  : "선택 시 계산") +
                "</p>",
            )
            .join("") +
          "</div></details>" +
          (q.second ? thumb(q.second.map, "두 번째 · cos", null, q.cos) : "") +
          q.hits
            .map(
              ([r, s, ce, cc, cz, dr], i) =>
                thumb(r, "#" + (i + 1), null, s) +
                (ce == null
                  ? ""
                  : '<div class="mini">E ' +
                    fmt(ce) +
                    " · C " +
                    fmt(cc) +
                    " · E+C " +
                    fmt(cz) +
                    " · 순위 상승 " +
                    dr +
                    "</div>") +
                (q.second?.hits[i]
                  ? thumb(
                      q.second.hits[i][0],
                      "두 번째 #" + (i + 1),
                      null,
                      q.second.hits[i][1],
                    )
                  : ""),
            )
            .join("") +
          "</article>"
        );
      })
      .join("");
    templates.forEach(([m, d], i) => paint(el("Map" + i), m, d));
    el("Cards")
      .querySelectorAll("button")
      .forEach(
        (b) =>
          (b.onclick = () => {
            let x = b.dataset;
            if (x.jump != null) return jump(templates[x.jump][0]);
            if (x.pair != null) {
              let a = templates[x.pair][0];
              el("second").value = a.scene + "," + a.entity;
            }
            if (x.removeid != null) el("drop").value = x.removeid;
            run();
          }),
      );
  }
  function download(blob, ext) {
    let a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "context-" + val("scene") + "-" + val("entity") + "." + ext;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  el("Csv").onclick = () => {
    let rows = [
      [
        "model",
        "epoch",
        "stage",
        "condition",
        "policy",
        "entity cosine",
        "context cosine",
        "combined cosine",
        "rank gain",
        "overlap",
        "anchor",
        "rank",
        "cos",
        "scene",
        "local",
        "source",
        "attributes",
      ],
    ];
    for (let v of result.panels)
      for (let item of [v, v.second].filter(Boolean))
        item.hits.forEach(([id, sim], j) => {
          let a = result.maps[id];
          rows.push([
            v.name,
            v.epoch,
            v.stage,
            v.condition || "",
            v.policy || "",
            ...(item.hits[j].length == 6
              ? item.hits[j].slice(2)
              : ["", "", "", ""]),
            item.overlap ?? "",
            item.map,
            j + 1,
            sim,
            a.scene,
            a.entity,
            a.source,
            a.title,
          ]);
        });
    download(
      new Blob(
        [
          "\ufeff" +
            rows
              .map((row) =>
                row
                  .map((a) => '"' + String(a).replaceAll('"', '""') + '"')
                  .join(","),
              )
              .join("\n"),
        ],
        { type: "text/csv" },
      ),
      "csv",
    );
  };
  el("Png").onclick = () => {
    let cards = [...el("Cards").querySelectorAll("article")],
      cv = document.createElement("canvas"),
      g = cv.getContext("2d");
    cv.width = 440 * cards.length;
    cv.height =
      70 +
      Math.max(...cards.map((x) => x.querySelectorAll("canvas").length)) * 482;
    g.fillStyle = "white";
    g.fillRect(0, 0, cv.width, cv.height);
    g.fillStyle = "#153e47";
    g.font = "18px sans-serif";
    cards.forEach((x, i) => {
      g.fillText(x.firstChild.innerText, i * 440 + 8, 28);
      g.fillText(result.panels[i].name, i * 440 + 8, 50);
      x.querySelectorAll("canvas").forEach((v, j) => {
        g.drawImage(v, i * 440 + 8, j * 482 + 65, 420, 420);
        g.fillText(
          v.previousSibling.innerText +
            " " +
            v.nextSibling.innerText.split("\n")[0],
          i * 440 + 8,
          j * 482 + 509,
          420,
        );
      });
    });
    cv.toBlob((b) => download(b, "png"));
  };
  el("Stats").ontoggle = async () => {
    if (!el("Stats").open) return;
    stats = await fetchData("stats=1");
    el("Chart").innerHTML =
      "<p>loss · CE · MAE · 시간은 낮을수록, Accuracy · F1 · rank는 높을수록 큽니다. cos는 유사도, entropy는 가중치 분산 정도입니다. 변화량은 학습 후 − 초기입니다.</p>" +
      sel("Which", runs, best) +
      sel(
        "Metric",
        Object.keys(stats.history[best][0]).filter((k) => k.startsWith("val_")),
        "val_loss",
      ) +
      '<canvas width="1100" height="235" id="cxCurve"></canvas><div id="cxNumbers"></div>';
    function plot() {
      let h = stats.history[val("Which")],
        k = val("Metric"),
        v = h.map((x) => x[k]),
        u = h.map((x) => x[k.slice(4)]),
        max = Math.max(...v, ...u),
        g = el("Curve").getContext("2d");
      g.clearRect(0, 0, 1100, 235);
      g.font = "15px sans-serif";
      [v, u].forEach((a, i) => {
        g.strokeStyle = g.fillStyle = ["#126d7e", "#bc5929"][i];
        g.lineWidth = 2;
        g.beginPath();
        a.forEach((y, j) => g.lineTo(55 + j * 17, 202 - (165 * y) / max));
        g.stroke();
        g.fillText(
          ["Validation", "Training"][i] +
            " 0 → 60  " +
            fmt(a[0]) +
            " → " +
            fmt(a[60]),
          50 + 480 * i,
          18,
        );
      });
      for (let j = 0; j <= 60; j += 10) g.fillText(j, 55 + j * 17, 223);
      el("Numbers").innerHTML = Object.entries(stats.summary)
        .map(
          ([name, a]) =>
            "<h3>" +
            esc(name) +
            '</h3><div class="tray">' +
            (a.length
              ? table(
                  Object.keys(a[0]),
                  a.map((x) => Object.values(x).map(fmt)),
                )
              : "") +
            "</div>",
        )
        .join("");
    }
    el("Which").onchange = el("Metric").onchange = plot;
    plot();
  };
  let old = switchTo,
    draw = render,
    url = updateURL;
  render = () => {
    if (tab != "context") draw();
  };
  updateURL = () => {
    if (tab != "context") url();
  };
  switchTo = (t) => {
    el("View").hidden = t != "context";
    if (t != "context") {
      const lazy =
        tab == "context" && !result && ["search", "recon"].includes(t);
      old(t);
      if (lazy) load();
      return;
    }
    tab = t;
    $("srView").hidden = true;
    $("work").style.display = "none";
    for (let id of ["controls", "dashboard", "status"]) $(id).hidden = true;
    document.querySelector("header span").textContent =
      "Context · 12,421장면 · EPSG:5186";
    document
      .querySelectorAll("nav button")
      .forEach((x) => x.classList.toggle("active", x.dataset.tab == t));
    run();
  };
  el("Tab").onclick = () => switchTo("context");
  if (params.has("panels") && tab == "context") {
    specs = JSON.parse(params.get("panels"));
    for (let id of fields)
      if (id in checks) el(id).checked = params.has(id);
      else if (params.has(id)) el(id).value = params.get(id);
  }
})();
