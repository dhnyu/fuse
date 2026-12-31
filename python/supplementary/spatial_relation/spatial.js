(() => {
  const el = (id) => document.getElementById("sr" + id),
    val = (id) => el(id).value,
    esc = (s) =>
      String(s)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;"),
    opts = (a, i) =>
      a
        .map(
          (x, j) =>
            '<option value="' +
            j +
            '" ' +
            (i === j ? "selected" : "") +
            ">" +
            x +
            "</option>",
        )
        .join(""),
    names = ["SN", "CNT", "WIT", "INT", "CON"],
    colors = ["#0d7b82", "#d77800", "#b24577", "#8650d3", "#2554bb"],
    rel = (m) => names.filter((_, i) => m & (1 << i)).join("+") || "—",
    defaults = [
      [100, 16],
      [100, 16],
      [100, 16],
      [50, 16],
      [50, 8],
      [25, 8],
      [25, 4],
      [50, 8],
      [25, 8],
    ],
    titles = [
      "FM",
      "대칭",
      "방향",
      "방향",
      "방향",
      "방향",
      "방향",
      "유형",
      "유형",
    ].map((v, i) => "G" + i + " " + v),
    preset = [
      [0, 4, 7, 8],
      [5, 4, 2],
      [6, 4, 3],
      [4, 7, 5, 8],
      [1, 2],
      [0, 1],
      [7, 7, 7],
    ],
    specs = (p) =>
      preset[p].map((g, j) =>
        [
          g,
          defaults[g][0],
          p == 1 ? 8 : defaults[g][1],
          p == 6 ? j + 1 : 1,
        ].map((v, i) => (p == 2 && i == 1 ? 50 : v)),
      );
  let spec =
      JSON.parse(params.get("spec") || "null") ||
      specs(+(params.get("srPreset") || 0) % 7),
    data,
    stats,
    token = 0,
    zoom = 1,
    pan = [0, 0],
    drag;
  document
    .querySelector("nav")
    .insertAdjacentHTML(
      "beforeend",
      '<button data-tab="relation" id="srTab">공간관계</button>',
    );
  document.querySelector("main").insertAdjacentHTML(
    "beforeend",
    `<section hidden id="srView">
<style>
#srView {font-size:13px;color:#18353c} #srView .line{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin:8px 0}
#srView input,#srView select,#srView button{padding:6px 8px;font-size:13px}
#srView canvas{width:100%;display:block;touch-action:none;cursor:crosshair}
#srCards{display:grid;gap:10px;overflow:auto} #srView .box{background:white;border:1px solid #d5e1df;padding:12px;border-radius:10px;min-width:0}
#srView h3{margin:0 0 6px} #srAnchor{background:#143c45;color:white;padding:12px;border-radius:8px;margin:10px 0}
#srView .scroll{max-height:310px;overflow:auto} #srView td,#srView th{white-space:nowrap;padding:5px;text-align:right}
#srView tr:hover{background:#e2f6ef;cursor:pointer} #srView .label{font-weight:700;color:#0e7375} #srView .sub{font-size:12px;color:#4e6872}
</style>
<div class="line"><b>STAGE 2.1-A　서울 500 m</b>
<select id="srSplit"><option value="training">Training · 0–2420</option><option value="evaluation">기존 평가 1127</option></select>
<input id="srScene" aria-label="장면 번호 또는 Scene ID" placeholder="번호 / Scene ID" size="20">
<select id="srKind"><option value="">모든 유형</option><option value="B">건물</option><option value="R">도로</option><option value="P">POI</option></select>
<input id="srEntity" placeholder="local ID / 원천 ID" size="22"><button id="srGo">찾기</button><button id="srRand">무작위 장면</button><button id="srChoice">무작위 객체</button>
<button id="srLink">URL 복사</button><button id="srPng">PNG</button><button id="srCsv">CSV</button></div>
<div class="line"><select id="srPreset">${opts(["FM과 후보", "반경 25 / 50 / 100", "K 4 / 8 / 16", "Global / 유형별", "대칭 / 방향", "내부 POI 전후", "1 / 2 / 3 hop", "직접 설정"], 0)}</select>
<button id="srAdd">＋ 패널</button><button id="srRemove">− 패널</button>
<select id="srBits"><option value="31">전체 관계</option>${names.map((n, i) => '<option value="' + (1 << i) + '">' + n + "</option>").join("")}</select>
<select id="srBg"><option>벡터</option><option>LC</option><option>DEM</option></select>
${["건물", "도로", "POI", "제외 후보", "화살표", "탐색 영역"].map((n, i) => '<label><input type="checkbox" id="srL' + i + '" checked>' + n + "</label>").join("")}
<button id="srZoom">객체 확대</button><button id="srReset">전체</button></div>
<div class="sub">주황색 기준 객체 · 실선은 관측 기하 버퍼, 점선은 대표점 반경 · 회색 × 제외 · 화살표는 수신 객체를 향함 · 휠로 확대, 드래그로 이동, 클릭으로 재선택</div>
<div class="line">${names.map((n, i) => '<b style="color:' + colors[i] + '">● ' + n + "</b>").join(" ")}　<span style="color:#8054bf">● 2-hop</span> <span style="color:#418ad8">● 3-hop</span>　유형별 상한 B3 R2 P3 · K 0은 무제한 · 수치는 변경 시 사용자 조건</div>
<div id="srAnchor"></div><div id="srCards"></div>
<div class="box" style="margin-top:12px"><div class="line"><b>관계 상세</b><select id="srWhich"></select><span>Δ = 이웃 − 기준 · 동쪽 0° 반시계 · 거리는 m · 행 클릭으로 기준 전환</span></div><div id="srList" class="scroll"></div></div>
<div id="srStats" style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin-top:12px"></div></section>`,
  );
  const prior = switchTo,
    priorURL = updateURL,
    priorRender = render;
  updateURL = () => {
    if (tab !== "relation") priorURL();
  };
  render = () => {
    if (tab !== "relation") priorRender();
  };
  switchTo = (t) => {
    el("View").hidden = t !== "relation";
    if (t !== "relation") {
      document.querySelector("header span").textContent =
        "500 m · 평가 9,000장면 · EPSG 5186";
      return prior(t);
    }
    tab = t;
    document.querySelector("header span").textContent = "공간관계 · EPSG 5186";
    document
      .querySelectorAll("nav button")
      .forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
    $("work").style.display = "none";
    for (const id of ["controls", "dashboard", "status"]) $(id).hidden = true;
    run();
    dashboardSpatial();
  };
  el("Tab").onclick = () => switchTo("relation");
  for (const [k, v] of Object.entries({
    Scene: "1127",
    Entity: "",
    Split: "training",
    Bits: "31",
    Bg: "벡터",
    Preset: "0",
    Kind: "",
  }))
    el(k).value = params.get("sr" + k) ?? v;
  for (let i = 0; i < 6; i++) {
    el("L" + i).checked = params.get("srL" + i) !== "0";
    el("L" + i).onchange = () => {
      draw();
      share();
    };
  }
  function share() {
    if (tab !== "relation") return;
    const u = new URLSearchParams({
      tab: "relation",
      spec: JSON.stringify(spec),
    });
    for (const k of [
      "Scene",
      "Entity",
      "Split",
      "Bits",
      "Bg",
      "Preset",
      "Kind",
    ])
      u.set("sr" + k, val(k));
    for (let i = 0; i < 6; i++) u.set("srL" + i, +el("L" + i).checked);
    history.replaceState(null, "", "?" + u);
  }
  function jump(scene, id = "") {
    el("Split").value = "training";
    el("Scene").value = scene;
    el("Entity").value = id;
    el("Kind").value = "";
    run();
  }
  function pick(id) {
    el("Entity").value = id;
    el("Kind").value = "";
    run();
  }
  el("Scene").oninput = () => (el("Entity").value = "");
  el("Go").onclick = () => run();
  for (const k of ["Scene", "Entity"])
    el(k).onkeydown = (e) => {
      if (e.key === "Enter") run();
    };
  el("Rand").onclick = () => jump(Math.floor(Math.random() * 2421));
  el("Choice").onclick = () => {
    el("Entity").value = "";
    run(true);
  };
  el("Split").onchange = () => {
    el("Scene").value = 1127;
    el("Entity").value = "";
    el("Kind").value = "";
    run();
  };
  el("Kind").onchange = el("Choice").onclick;
  el("Preset").onchange = () => {
    if (+val("Preset") < 7) spec = specs(+val("Preset"));
    run();
  };
  el("Bits").onchange = () => run();
  el("Bg").onchange = () => {
    draw();
    share();
  };
  el("Zoom").onclick = () => {
    zoom = Math.min(24, zoom * 2);
    if (data?.n)
      pan = [
        -1.6 * zoom * data.features[data.idx][4],
        1.6 * zoom * data.features[data.idx][5],
      ];
    draw();
  };
  el("Reset").onclick = () => {
    zoom = 1;
    pan = [0, 0];
    draw();
  };
  el("Add").onclick = () => {
    if (spec.length < 4) {
      spec.push([4, 50, 8, 1]);
      custom();
    }
  };
  el("Remove").onclick = () => {
    if (spec.length > 1) {
      spec.pop();
      custom();
    }
  };
  function custom() {
    el("Preset").value = 7;
    run();
  }
  const feature = (i) => {
    const [k, id, name, , , , host, clip] = data.features[i];
    return (
      k +
      " #" +
      i +
      " · " +
      id +
      " · " +
      name +
      (host >= 0 ? " · 포함 건물 #" + host : "") +
      (clip ? " · 절단" : "")
    );
  };
  async function run(random = false) {
    const seq = ++token,
      anchor = el("Anchor");
    anchor.textContent = "기하와 관계를 계산하는 중…";
    try {
      const q = new URLSearchParams({
        scene: val("Split") === "training" ? val("Scene").trim() : 2421,
        entity: val("Entity").trim(),
        kind: val("Kind"),
        bits: val("Bits"),
        spec: JSON.stringify(spec),
      });
      if (random) q.set("random", 1);
      const res = await fetch("/spatial?" + q);
      if (!res.ok) throw Error(await res.text());
      const d = await res.json();
      if (seq !== token) return;
      if (data?.num !== d.num) {
        zoom = 1;
        pan = [0, 0];
      }
      data = d;
      el("Scene").value = d.num === 2421 ? 1127 : d.num;
      el("Split").value = d.num === 2421 ? "evaluation" : "training";
      el("Entity").value = d.n ? d.idx : "";
      anchor.textContent =
        d.id +
        "　·　" +
        d.n.toLocaleString() +
        "개　│　" +
        (d.n ? feature(d.idx) : "관측 객체가 없는 장면");
      el("Cards").innerHTML = el("List").innerHTML = el("Which").innerHTML = "";
      share();
      if (!d.n) return;
      el("Cards").style.gridTemplateColumns =
        "repeat(" + spec.length + ",minmax(300px,1fr))";
      d.panels.forEach((p, i) => {
        const [g, r, k, h] = spec[i];
        const card = document.createElement("div");
        card.className = "box";
        card.innerHTML = `<div class="line"><select>${opts(titles, g)}</select><input title="반경 m" type="number" min="1" max="150" value="${r}" style="width:60px">m K<input type="number" title="K" min="0" max="128" value="${k}" style="width:52px" ${g >= 7 ? "disabled" : ""}><select>${[1, 2, 3].map((n) => '<option value="' + n + '" ' + (h == n ? "selected" : "") + ">" + n + " hop</option>").join("")}</select></div>
<canvas width="840" height="840"></canvas><div class="line"><b class="label">도달 ${p.reach.join(" + ")}개</b>　장면 ${p.edge.toLocaleString()}행</div>
<div class="sub">${Object.entries(p.counts)
          .map(([n, v]) => n + " " + v)
          .join(
            " · ",
          )}<br>수신 차수 최소 / P50 / P90 / 최대　${p.degree.map((v) => +v.toFixed(1)).join(" / ")}<br>거리 0 · ≤5 · ≤10 · ≤25 · ≤50 · ≤100 · 초과</div>
<div style="display:flex;align-items:end;gap:2px;height:47px">${p.hist.map((n) => '<div title="' + n + '" style="flex:1;text-align:center;font-size:10px;border-bottom:' + Math.round((28 * n) / Math.max(1, ...p.hist)) + 'px solid #458b87">' + n + "</div>").join("")}</div><details><summary>수신 차수별 빈도　0 · 1–4 · 5–8 · 9–16 · 17–32 · 33–64 · 65+</summary><div style="display:flex;align-items:end;gap:2px;height:47px">${p.bins.map((n) => '<div title="' + n + '" style="flex:1;text-align:center;font-size:10px;border-bottom:' + Math.round((28 * n) / Math.max(1, ...p.bins)) + 'px solid #458b87">' + n + "</div>").join("")}</div></details>`;
        card.querySelectorAll("input,select").forEach(
          (b, j) =>
            (b.onchange = () => {
              if (!b.checkValidity()) return b.reportValidity();
              if (j === 0) spec[i] = [+b.value, ...defaults[b.value], h];
              else spec[i][j] = +b.value;
              custom();
            }),
        );
        el("Cards").append(card);
        bind(card.querySelector("canvas"));
        el("Which").add(new Option(i + 1 + " · " + titles[g], i));
      });
      draw();
      list();
    } catch (e) {
      anchor.textContent = "검색 오류 · " + e.message;
    }
  }
  function list() {
    if (!data?.n) return;
    const p = data.panels[+val("Which")];
    el("List").innerHTML =
      "<table><thead><tr>" +
      [
        "객체",
        "최초 Hop",
        "관계",
        "자격 순위",
        "유형 순위",
        "최소",
        "대표",
        "Δx",
        "Δy",
        "방향°",
        "사유",
        "원천 및 속성",
      ]
        .map((x) => "<th>" + x + "</th>")
        .join("") +
      "</tr></thead><tbody>" +
      p.info
        .map(
          ([i, h, m, r, t, ...rest]) =>
            '<tr data-id="' +
            i +
            '">' +
            [i, h || "—", rel(m), r || "—", t || "—", ...rest, feature(i)]
              .map((v) => "<td>" + esc(v ?? "미정") + "</td>")
              .join("") +
            "</tr>",
        )
        .join("") +
      "</tbody></table>";
  }
  el("List").onclick = (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (tr) pick(tr.dataset.id);
  };
  el("Which").onchange = list;
  function draw() {
    if (!data?.n) return;
    const f = data.features,
      A = f[data.idx],
      scale = 1.6 * zoom;
    el("Cards")
      .querySelectorAll("canvas")
      .forEach((canvas, j) => {
        const c = canvas.getContext("2d"),
          p = data.panels[j],
          r = spec[j][1];
        c.fillStyle = "#f4f7f5";
        c.fillRect(0, 0, 840, 840);
        c.save();
        c.translate(420 + pan[0], 420 + pan[1]);
        c.scale(scale, -scale);
        const bg = val("Bg");
        if (bg !== "벡터") {
          const [x, y, res, a] = data[bg.toLowerCase()];
          c.globalAlpha = 0.56;
          a.forEach((row, i) =>
            row.forEach((v, k) => {
              if (v === null) return;
              c.fillStyle =
                bg === "LC"
                  ? [
                      "#d7b49c",
                      "#bd9eb9",
                      "#cb7777",
                      "#c09081",
                      "#b2b5b7",
                      "#bca190",
                      "#dac676",
                      "#f9d38c",
                      "#f5dc90",
                      "#e2b540",
                      "#a2bd63",
                      "#418765",
                      "#75a869",
                      "#649559",
                      "#b8d991",
                      "#d4da8a",
                      "#97c5ab",
                      "#95c5cb",
                      "#d4c4a6",
                      "#d0cbc0",
                      "#69b4df",
                      "#6296b9",
                    ][v - 1] || "#889e8d"
                  : "hsl(169 33% " + (90 - Math.min(65, v / 5)) + "%)";
              c.fillRect(
                x + k * res,
                y - (i + 1) * res,
                res + 0.06,
                res + 0.06,
              );
            }),
          );
          c.globalAlpha = 1;
        }
        function path(lines, color, width, fill) {
          c.beginPath();
          for (const line of lines)
            line.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
          if (fill) {
            c.fillStyle = fill;
            c.fill("evenodd");
          }
          c.strokeStyle = color;
          c.lineWidth = width / scale;
          c.stroke();
        }
        function dot(x, y, r, color) {
          c.beginPath();
          c.arc(x, y, r / scale, 0, Math.PI * 2);
          c.fillStyle = color;
          c.fill();
        }
        function shown(k) {
          return el("L" + "BRP".indexOf(k)).checked;
        }
        function shape(i, color, w) {
          const [k, , , lines, x, y] = f[i];
          if (!shown(k) && i !== data.idx) return;
          if (k === "P") dot(x, y, w ? 6 : 2.2, color || "#65778699");
          else
            path(
              lines,
              color || (k === "B" ? "#b0c2bf" : "#899a9f"),
              w || (k === "B" ? 1 : 2),
              k === "B" ? (color ? color + "47" : "#dde6e590") : null,
            );
        }
        f.forEach((_, i) => shape(i));
        if (el("L5").checked) {
          path(p.buffer, "#008f8a", 2, "#00b5940d");
          c.beginPath();
          c.setLineDash([5 / scale, 6 / scale]);
          c.arc(A[4], A[5], r, 0, Math.PI * 2);
          c.strokeStyle = "#374760";
          c.stroke();
          c.setLineDash([]);
        }
        for (const [i, h, m] of [...p.info].reverse()) {
          const [k, , , , x, y] = f[i];
          if (!shown(k)) continue;
          if (!h) {
            if (el("L3").checked) {
              const a = 4 / scale;
              path(
                [
                  [
                    [x - a, y - a],
                    [x + a, y + a],
                  ],
                  [
                    [x - a, y + a],
                    [x + a, y - a],
                  ],
                ],
                "#72767c",
                1.7,
              );
            }
            continue;
          }
          const color =
            h === 2
              ? "#8054bf"
              : h === 3
                ? "#418ad8"
                : colors[Math.floor(Math.log2(m))];
          shape(i, color, h === 1 ? 4 : 2.6);
          if (h === 1 && el("L4").checked) {
            const u = A[4] - x,
              v = A[5] - y,
              len = Math.hypot(u, v);
            if (!len) continue;
            c.globalAlpha = 0.73;
            path(
              [
                [
                  [x, y],
                  [A[4], A[5]],
                ],
              ],
              color,
              2,
            );
            c.save();
            c.translate(x + 0.64 * u, y + 0.64 * v);
            c.rotate(Math.atan2(v, u));
            path(
              [
                [
                  [-10 / scale, 5 / scale],
                  [0, 0],
                  [-10 / scale, -5 / scale],
                ],
              ],
              color,
              3,
            );
            c.restore();
            c.globalAlpha = 1;
          }
        }
        shape(data.idx, "#ed551c", 6);
        dot(A[4], A[5], 8, "#ed551c");
        c.restore();
        c.fillStyle = "#153440";
        c.font = "bold 23px sans-serif";
        c.fillText("↑ N", 24, 42);
        const bar = zoom < 3 ? 50 : zoom < 9 ? 20 : 5;
        c.fillRect(27, 806, bar * scale, 5);
        c.fillText(bar + " m", 27, 798);
      });
  }
  function bind(c) {
    const point = (e) => {
      const b = c.getBoundingClientRect();
      return [
        ((e.clientX - b.left) * 840) / b.width - 420,
        ((e.clientY - b.top) * 840) / b.height - 420,
      ];
    };
    c.onwheel = (e) => {
      e.preventDefault();
      const z = Math.min(
        24,
        Math.max(1, zoom * (e.deltaY < 0 ? 1.35 : 1 / 1.35)),
      );
      pan = point(e).map((a, i) => a - ((a - pan[i]) * z) / zoom);
      zoom = z;
      draw();
    };
    c.onpointerdown = (e) => {
      c.setPointerCapture(e.pointerId);
      drag = [point(e), pan];
    };
    c.onpointermove = (e) => {
      if (drag) {
        pan = point(e).map((a, i) => a - drag[0][i] + drag[1][i]);
        draw();
      }
    };
    c.onpointerup = (e) => {
      if (!drag) return;
      const xy = point(e);
      const d = Math.hypot(...xy.map((v, i) => v - drag[0][i]));
      drag = null;
      if (d > 5) return;
      const [x, y] = xy.map(
        (v, i) => (v - pan[i]) / (1.6 * zoom * (i ? -1 : 1)),
      );
      let best = Infinity,
        index = -1;
      data.features.forEach(([k, , , lines, u, v], i) => {
        if (
          !el("L" + "BRP".indexOf(k)).checked ||
          (val("Kind") && val("Kind") !== k)
        )
          return;
        let dist = Math.hypot(u - x, v - y),
          inside = false;
        for (const line of lines)
          for (let j = 1; j < line.length; j++) {
            const [a, b] = line[j - 1],
              [m, n] = line[j],
              dx = m - a,
              dy = n - b;
            const t = Math.max(
              0,
              Math.min(
                1,
                ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1),
              ),
            );
            dist = Math.min(dist, Math.hypot(x - a - t * dx, y - b - t * dy));
            if (b > y !== n > y && x < a + (dx * (y - b)) / dy)
              inside = !inside;
          }
        if (k === "B" && inside) dist = Math.min(dist, 1 / zoom);
        if (dist < best) {
          best = dist;
          index = i;
        }
      });
      if (index >= 0) pick(index);
    };
  }
  function download(blob, name) {
    const a = document.createElement("a");
    a.download = "relations-" + data.num + "-" + data.idx + "." + name;
    a.href = URL.createObjectURL(blob);
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  }
  el("Link").onclick = () => navigator.clipboard.writeText(location.href);
  el("Csv").onclick = () => {
    if (!data?.n) return;
    const rows = [
      [
        "scene",
        "anchor",
        "graph",
        "radius",
        "K",
        "hopLimit",
        "local",
        "hop",
        "mask",
        "rank",
        "typeRank",
        "distance",
        "rep",
        "dx",
        "dy",
        "angle",
        "reason",
        "attributes",
      ],
    ];
    data.panels.forEach((p, i) =>
      p.info.forEach((r) =>
        rows.push([data.id, data.idx, ...spec[i], ...r, feature(r[0])]),
      ),
    );
    download(
      new Blob(
        [
          "\ufeff" +
            rows
              .map((r) =>
                r
                  .map((v) => '"' + String(v ?? "").replaceAll('"', '""') + '"')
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
    if (!data?.n) return;
    const c = document.createElement("canvas");
    c.width = 840 * spec.length;
    c.height = 932;
    const g = c.getContext("2d");
    g.fillStyle = "white";
    g.fillRect(0, 0, c.width, c.height);
    g.font = "24px sans-serif";
    g.fillStyle = "#16434c";
    el("Cards")
      .querySelectorAll("canvas")
      .forEach((p, j) => {
        g.drawImage(p, 840 * j, 92);
        g.fillText(data.id + "  #" + data.idx, 840 * j + 22, 34);
        g.fillText(
          "G" +
            spec[j].join(" / ") +
            "   ·   " +
            data.panels[j].reach.join(" + "),
          840 * j + 22,
          73,
        );
      });
    c.toBlob((b) => download(b, "png"));
  };
  async function dashboardSpatial() {
    if (stats) return;
    stats = await (await fetch("/spatial?stats=1")).json();
    const grid = stats.grid;
    el("Stats").innerHTML =
      `<div class="box"><h3>서울 · G0 수신 차수</h3><canvas width="610" height="440" id="srCity"></canvas>옅음 0 → 진함 24 이상 · 점 클릭으로 장면 선택</div>
 <div class="box"><h3>방향성 Global · 반경 × K</h3><select id="srMetric">${["평균 이웃 수", "고립률 %", "유형 수", "최대거리 평균 m", "관계 백만 행", "저장 MB", "감소율 %"].map((n, j) => '<option value="' + j + '">' + n + "</option>").join("")}</select><div id="srHeat"></div><p>위상 포함 · 진한 칸일수록 큰 값</p><div id="srExamples"></div></div>
 <div class="box"><h3>전체 Training 비용</h3><table><tr><th>그래프</th><th>행</th><th>평균/장면</th><th>MB</th></tr>${stats.cost.map((d) => "<tr><td>G" + d.graph + "</td><td>" + d.edges.toLocaleString() + "</td><td>" + Math.round(d.average) + "</td><td>" + d.MB.toFixed(1) + "</td></tr>").join("")}</table>저장 추정 · 한 행 9 byte</div>`;
    function heat() {
      let m = +val("Metric"),
        field = [
          "degree",
          "isolate",
          "diversity",
          "maxmean",
          "edges",
          "MB",
          "reduction",
        ][m],
        v = (d) => d[field] * [1, 100, 1, 1, 1e-6, 1, 100][m],
        vals = grid.map(v),
        lo = Math.min(...vals),
        hi = Math.max(...vals);
      el("Heat").innerHTML =
        "<table><tr><th>m</th><th>4</th><th>8</th><th>16</th><th>32</th><th>∞</th></tr>" +
        [10, 25, 50, 75, 100, 150]
          .map(
            (r) =>
              "<tr><th>" +
              r +
              "</th>" +
              [4, 8, 16, 32, 0]
                .map((k) => {
                  const a = v(grid.find((d) => d.k === k && d.r === r));
                  return (
                    '<td style="background:rgba(13,154,145,' +
                    (0.06 + (0.6 * (a - lo)) / (hi - lo)) +
                    ')">' +
                    a.toFixed(2) +
                    "</td>"
                  );
                })
                .join("") +
              "</tr>",
          )
          .join("") +
        "</table>";
    }
    el("Metric").onchange = heat;
    heat();
    for (const [key, name] of [
      ["hubs", "허브"],
      ["isolates", "고립"],
    ])
      for (const d of stats[key].slice(0, 2)) {
        let b = document.createElement("button");
        b.textContent = name + " " + d.scene + " #" + d.local;
        b.onclick = () => jump(d.scene, d.local);
        el("Examples").append(b);
      }
    const city = el("City"),
      g = city.getContext("2d"),
      pts = stats.city;
    const minX = Math.min(...pts.map((d) => d.center_x)),
      maxY = Math.max(...pts.map((d) => d.center_y)),
      s = Math.min(
        580 / (Math.max(...pts.map((d) => d.center_x)) - minX),
        410 / (maxY - Math.min(...pts.map((d) => d.center_y))),
      );
    pts.forEach((d) => {
      d.x = 15 + (d.center_x - minX) * s;
      d.y = 15 + (maxY - d.center_y) * s;
      g.fillStyle = d.n
        ? "hsl(176 51% " + (94 - 69 * Math.min(1, d.edges / d.n / 24)) + "%)"
        : "#ddd";
      g.fillRect(d.x - 3, d.y - 3, 6, 6);
    });
    city.onclick = (e) => {
      const r = city.getBoundingClientRect(),
        ds = pts.map((d) =>
          Math.hypot(
            d.x - (e.offsetX * 610) / r.width,
            d.y - (e.offsetY * 440) / r.height,
          ),
        );
      jump(ds.indexOf(Math.min(...ds)));
    };
  }
})();
