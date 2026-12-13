(() => {
  "use strict";
  const { report: P, thresholds: limits } = JSON.parse(document.getElementById("payload").textContent);
  const {
    window: period,
    axes,
    hygiene,
    agents = [],
    sub_dimensions: dims = [],
    models = {},
    skills = {},
    evidence = [],
  } = P;
  const $ = (id) => document.getElementById(id);
  const inline = document.documentElement.classList.contains("inline");
  const num = (n) => (n == null ? "—" : n.toLocaleString("en-US"));
  const score = (n) => (n == null ? "—" : n.toFixed(1));
  const pct = (n) => Number(n.toFixed(1)) + "%";
  const add = (parent, tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  };
  function svg(parent, tag, attrs, text) {
    const item = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attrs)) item.setAttribute(name, value);
    if (text != null) item.textContent = text;
    parent.append(item);
    return item;
  }
  function line(parent, x1, y1, x2, y2, stroke, extra = {}) {
    return svg(parent, "line", { x1, y1, x2, y2, stroke, ...extra });
  }
  function label(parent, x, y, text, cls, anchor = "middle") {
    return svg(
      parent,
      "text",
      { x, y, class: cls, "text-anchor": anchor, "dominant-baseline": "central" },
      text,
    );
  }
  function fact(parent, name, value, unit = "", cls = "") {
    const box = add(parent, "div", "fact");
    add(box, "span", "", name);
    const b = add(box, "b", cls, num(value));
    if (unit && value != null) add(b, "small", "", unit);
  }
  function bar(parent, value, cls = "") {
    const track = add(parent, "div", "track " + cls);
    track.setAttribute("aria-hidden", "true");
    add(track, "i").style.width = Math.min(100, Math.max(0, value)) + "%";
  }
  function button(parent, text, onClick) {
    const btn = add(parent, "button", "", text);
    btn.type = "button";
    btn.addEventListener("click", onClick);
    return btn;
  }
  function press(group, active) {
    for (const btn of group.querySelectorAll("button"))
      btn.setAttribute("aria-pressed", String(btn === active));
  }
  function watchSize(target, render) {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width && height) render();
    });
    observer.observe(target);
  }
  const alias = P.user_alias || "个人";
  const dateText = period.since.replaceAll("-", ".") + " — " + period.until.replaceAll("-", ".");
  $("title").textContent = alias + " 的 AI 协作报告";
  $("period").textContent = dateText;
  document.title = alias + " · AI 协作报告 · ThinkIntensity";
  const isV6 = P.rubric_version === "6.0";
  const yAxisTitle = isV6 ? "理解与把关" : "思考强度";
  const xAxisTitle = isV6 ? "AI 杠杆与沉淀" : "AI 熟练度";
  if ($("yAxisLabel")?.querySelector("span")) $("yAxisLabel").querySelector("span").textContent = yAxisTitle;
  if ($("xAxisLabel")?.querySelector("span")) $("xAxisLabel").querySelector("span").textContent = xAxisTitle;
  const dimNames = isV6
    ? {
        Y1: "先定规矩",
        Y2: "追问道理",
        Y3: "纠偏把关",
        Y4: "验收把关",
        X1: "按规交办",
        X2: "多线托管",
        X3: "技能沉淀",
        X4: "自动流程",
      }
    : {
        Y1: "问题拆解",
        Y2: "结果核验",
        X1: "工具调用",
        X2: "模型选择",
        X3: "任务并行",
        X4: "执行节奏",
        X5: "技能积累",
      };
  const plainDescFallback = {
    Y1: "派活前把目标、范围和“不能动什么”先说清，话短也没关系。",
    Y2: "AI 给出复杂方案后，会多问一句为什么这么做、依据是什么，不稀里糊涂照单全收。",
    Y3: "能看出 AI 在概念、范围或前提上想偏了，而不是只把报错原样贴回去喊“修一下”。",
    Y4: "AI 改完后用测试、diff、日志或实际效果核对确认，不没看结果就撒手不管。",
    X1: "用现成技能或明确步骤让 AI 自己跑完一件事，不用一步一盯，也不是盲目撒手。",
    X2: "敢把耗时更长的完整任务交给 AI 独立推进，或同时开多个会话/子代理一起干活。",
    X3: "把常用做法整理、修改成自己的技能并反复复用，而不是光在网上下载从不打理。",
    X4: "把每天/每周重复要做的事做成定时任务或自动流程，让 AI 后台静默跑完、少打扰自己。",
  };
  const zones = {
    frontier: "前沿区",
    practitioner: "深度协作",
    solo_thinker: "独立思考",
    info_seeker: "信息查询",
    tool_operator: "工具执行",
  };
  const commits =
    period.commits_total ?? (P.weekly?.length ? P.weekly.reduce((a, w) => a + w.commits, 0) : null);
  const scoredTurns = P.scored_turns ?? hygiene.valid_turns;
  const scheduled = hygiene.valid_turns - scoredTurns;
  const personal = { ...axes, name: alias, valid_turns: scoredTurns, quadrant_id: P.quadrant.id };
  // The old sample team remains opt-in. It never contributes to scores or history.
  const demo = [
    [38, 42, 120],
    [48, 74, 260],
    [76, 49, 310],
    [72, 71, 420],
    [84, 82, 580],
    [54, 66, 210],
    [31, 55, 95],
    [67, 58, 340],
  ].map(([x, y, n], i) => ({
    name: "示例 " + "ABCDEFGH"[i],
    ai_proficiency: x,
    think_intensity: y,
    valid_turns: n,
    composite: y * 0.55 + x * 0.45,
  }));
  const trajPoints = (P.trajectory && P.trajectory.points) || [];
  if (P.trajectory && P.trajectory.stage_label) {
    const sb = $("stageBadge");
    sb.hidden = false;
    sb.textContent = P.trajectory.stage_label;
    sb.dataset.stage = P.trajectory.current_stage || "";
    sb.title = P.trajectory.summary || "";
  }
  let mode = "personal",
    points = [personal],
    selected = 0;
  const modeButtons = $("mapMode").querySelectorAll("button");
  const trajBtn = $("mapMode").querySelector('[data-q-mode="trajectory"]');
  const agentsBtn = $("mapMode").querySelector('[data-q-mode="agents"]');
  if (trajBtn) trajBtn.hidden = trajPoints.length < 2;
  if (agentsBtn) agentsBtn.hidden = agents.length <= 1;
  let trajTimer = null;
  function syncPlayBtn() {
    const btn = $("playTrajBtn");
    if (!btn) return;
    btn.hidden = mode !== "trajectory" || points.length < 2;
    btn.textContent = trajTimer ? "⏸ 暂停" : selected >= points.length - 1 ? "▶ 重播" : "▶ 播放";
  }
  function stopPlay() {
    if (trajTimer) {
      clearInterval(trajTimer);
      trajTimer = null;
    }
    syncPlayBtn();
  }
  function startPlay() {
    if (mode !== "trajectory" || points.length < 2) return;
    stopPlay();
    if (selected >= points.length - 1) selectPoint(0);
    trajTimer = setInterval(() => {
      if (mode !== "trajectory") {
        stopPlay();
        return;
      }
      if (selected + 1 >= points.length) {
        stopPlay();
        return;
      }
      selectPoint(selected + 1);
      syncPlayBtn();
    }, 1050);
    syncPlayBtn();
  }
  function switchMode(next, index) {
    stopPlay();
    mode = next;
    if (mode === "trajectory") {
      points = trajPoints.map((pt, idx) => ({
        ...pt,
        name: `${pt.name} (${pt.range}) · ${pt.stage_label}`,
        short: pt.range,
        stepNum: idx + 1,
      }));
      selected = index ?? 0;
    } else {
      points = [personal, ...(mode === "agents" ? agents : mode === "team" ? demo : [])];
      selected = index ?? (mode === "agents" ? 1 : 0);
    }
    press(
      $("mapMode"),
      Array.from(modeButtons).find((b) => b.dataset.qMode === mode),
    );
    const isPersonal = mode === "personal";
    for (const id of ["scoreLabel", "zone"]) $(id).hidden = !isPersonal;
    if ($("stageBadge") && P.trajectory?.stage_label) $("stageBadge").hidden = !isPersonal;
    $("compare").hidden = isPersonal;
    $("pointSelect").replaceChildren(
      ...points.map((p, i) => {
        const name = mode === "trajectory" ? p.name : i ? p.name : "个人综合";
        return new Option(name.replace(/^GitHub Copilot/, "Copilot"), String(i));
      }),
    );
    $("mapNote").textContent =
      mode === "trajectory"
        ? P.trajectory?.summary || "按阶段展示四象限演进路径"
        : mode === "team"
          ? "示例点为模拟数据"
          : mode === "agents"
            ? "圆点大小表示对话量"
            : "";
    selectPoint(selected);
    syncPlayBtn();
    if (mode === "trajectory" && index === undefined && points.length >= 2) startPlay();
  }
  modeButtons.forEach((b) => b.addEventListener("click", () => switchMode(b.dataset.qMode)));
  if ($("playTrajBtn")) $("playTrajBtn").onclick = () => (trajTimer ? stopPlay() : startPlay());
  $("pointSelect").onchange = (e) => {
    stopPlay();
    selectPoint(e.target.selectedIndex);
  };
  $("prevPoint").onclick = () => {
    stopPlay();
    selectPoint((selected + points.length - 1) % points.length);
  };
  $("nextPoint").onclick = () => {
    stopPlay();
    selectPoint((selected + 1) % points.length);
  };
  function selectPoint(i) {
    selected = i;
    const p = points[i],
      box = $("counts");
    $("pointSelect").selectedIndex = i;
    $("zone").textContent = zones[p.quadrant_id] || P.quadrant.label;
    $("composite").textContent = score(p.composite);
    $("axes").replaceChildren();
    for (const [name, value] of [
      [yAxisTitle, p.think_intensity],
      [xAxisTitle, p.ai_proficiency],
    ]) {
      const cell = add($("axes"), "div");
      add(cell, "span", "", name);
      add(cell, "b", "", score(value));
      bar(cell, value, "gauge");
    }
    box.replaceChildren();
    if (mode === "trajectory") {
      fact(box, "所处阶段", p.stage_label || "—", "", "word");
      fact(box, "阶段对话", p.valid_turns, "轮");
      fact(box, "纠偏摩擦", p.metrics ? pct(p.metrics.rework_rate * 100) : "—", "", "word");
      if (p.commits != null && P.role_profile?.id !== "pm") fact(box, "代码提交", p.commits, "次");
    } else {
      fact(box, scheduled && mode !== "team" ? "计分对话" : "有效对话", p.valid_turns, "轮");
      if (i === 0) {
        fact(box, "活跃天数", period.active_days, "天");
        if (commits != null && P.role_profile?.id !== "pm") fact(box, "代码提交", commits, "次");
        else fact(box, "按流程授权", hygiene.contractual_delegation_turns, "轮");
      } else {
        if (mode === "agents") fact(box, "调用技能", p.skills_triggered, "轮");
        fact(box, "所在象限", zones[p.quadrant_id] || zoneAt(p), "", "word");
      }
    }
    if (P.understanding && $("understandingBox")) {
      const u = P.understanding;
      const ub = $("understandingBox");
      ub.hidden = mode !== "personal" || u.verdict === "insufficient";
      if (!ub.hidden) {
        ub.replaceChildren();
        const hd = add(ub, "div", "u-head");
        add(hd, "span", "", "理解与问责体检" + (u.overall_anchor_label ? " · " + u.overall_anchor_label : ""));
        const bd = add(hd, "span", "u-badge", u.verdict_label);
        bd.dataset.verdict = u.verdict || "";
        add(ub, "p", "u-summary", u.summary);
        const st = add(ub, "div", "u-stats");
        const s1 = add(st, "span");
        s1.append("追问道理 ");
        add(s1, "b", "", `${num(u.unbox_turns)} 次`);
        const s2 = add(st, "span");
        s2.append("纠偏:搬运报错 ");
        add(s2, "b", "", `${num(u.premise_fix_turns)}:${num(u.error_paste_turns)}`);
        const s3 = add(st, "span");
        s3.append("安全边界 ");
        add(s3, "b", "", `${num(u.risk_guard_turns || 0)} 轮`);
        const s4 = add(st, "span");
        if ((u.user_secret_pastes || 0) > 0) {
          s4.append("明文凭据提醒 ");
          add(s4, "b", "warn", `${num(u.user_secret_pastes)} 处已脱敏`);
        } else {
          s4.append("脱敏检查 ");
          add(s4, "b", "", "0 处明文凭据");
        }
      }
    }
    drawMap();
  }
  function zoneAt(p) {
    if (!limits) return "—";
    const high = p.think_intensity >= limits.y_mid;
    return p.ai_proficiency >= limits.x_mid ? (high ? "深度协作" : "工具执行") : high ? "独立思考" : "信息查询";
  }

  // Contours follow the selected coordinate. Only the marker and its guides encode values.
  function contours(chart, x, y, W, H) {
    const defs = svg(chart, "defs", {});
    const light = svg(defs, "radialGradient", { id: "pool" });
    for (const [offset, opacity] of [
      [0, 0.68],
      [0.25, 0.32],
      [0.6, 0.07],
      [1, 0],
    ]) {
      svg(light, "stop", { offset, "stop-color": "#2cdcb6", "stop-opacity": opacity });
    }
    svg(chart, "ellipse", { cx: x, cy: y, rx: W * 0.42, ry: H * 0.66, fill: "url(#pool)" });
    const dots = svg(defs, "pattern", { id: "dots", width: 15, height: 15, patternUnits: "userSpaceOnUse" });
    svg(dots, "circle", { cx: 2, cy: 2, r: 0.78, fill: "#b1ebef", opacity: 0.21 });
    svg(chart, "rect", { x: -60, y: -85, width: W + 120, height: H + 170, fill: "url(#dots)" });
    const rings = svg(chart, "g", { fill: "none", stroke: "#62ecdb", "stroke-width": 0.85 });
    const count = W < 480 ? 20 : 31;
    for (let i = 1; i <= count; i++) {
      const t = i / count;
      const r = 12 + 0.78 * W * Math.pow(t, 1.5);
      let path = "";
      for (let k = 0; k <= 120; k++) {
        const a = (k * Math.PI) / 60;
        const ripple =
          1 +
          (0.036 + 0.07 * t) * Math.sin(a * 3 + 3 * t) +
          0.085 * Math.cos(4 * a - 3 * t) +
          0.02 * Math.sin(6 * a + 2 * t);
        const dx = Math.cos(a) * r * ripple,
          dy = Math.sin(a) * r * ripple;
        const px = x + dx - 0.14 * dy,
          py = y + (dy * 0.73 - 0.15 * dx) * Math.min(1, (H * 1.85) / W);
        path += (k ? "L" : "M") + px.toFixed(1) + " " + py.toFixed(1);
      }
      svg(rings, "path", { d: path + "Z", opacity: 0.38 * (1 - t) ** 2 + 0.018 });
    }
  }
  function drawMap() {
    const chart = $("quadChart"),
      W = chart.clientWidth,
      H = chart.clientHeight;
    if (!W || !H) return;
    const p = points[selected],
      small = W < 460,
      left = small ? 27 : 38,
      right = W - (small ? 12 : 22),
      top = small ? 23 : 27,
      bottom = H - 32;
    const sx = (v) => left + ((right - left) * v) / 100,
      sy = (v) => bottom - ((bottom - top) * v) / 100;
    const x = sx(p.ai_proficiency),
      y = sy(p.think_intensity);
    const map = chart.closest(".map");
    map.style.setProperty("--px", (100 * x) / W + "%");
    map.style.setProperty("--py", (100 * y) / H + "%");
    chart.replaceChildren();
    chart.setAttribute("viewBox", `0 0 ${W} ${H}`);
    chart.setAttribute(
      "aria-label",
      `${p.name}，思考强度 ${score(p.think_intensity)}，AI 熟练度 ${score(p.ai_proficiency)}，${zones[p.quadrant_id] || zoneAt(p)}`,
    );
    contours(chart, x, y, W, H);
    const grid = svg(chart, "g", { "shape-rendering": "geometricPrecision" });
    for (const n of [0, 20, 40, 60, 80, 100]) {
      const color = n === 0 ? "#bdedf666" : "#c2e8f017";
      line(grid, left, sy(n), right, sy(n), color);
      line(grid, sx(n), top, sx(n), bottom, color);
      label(grid, left - 9, sy(n), n, "tick", "end");
      label(grid, sx(n), bottom + 17, n, "tick");
    }
    if (limits) {
      const mx = limits.x_mid,
        my = limits.y_mid;
      line(grid, sx(mx), top, sx(mx), bottom, "#c8eff68c", { "stroke-dasharray": "4 5" });
      line(grid, left, sy(my), right, sy(my), "#c8eff68c", { "stroke-dasharray": "4 5" });
      const cross = { stroke: "var(--snow)", "stroke-width": 1.6 };
      svg(grid, "path", { d: `M${sx(mx) - 4} ${sy(my)}h8m-4 -4v8`, ...cross });
      const fields = [
        [0, mx, my, 100, "独立思考"],
        [mx, 100, my, 100, "深度协作"],
        [0, mx, 0, my, "信息查询"],
        [mx, 100, 0, my, "工具执行"],
      ];
      for (const [x0, x1, y0, y1, name] of fields) {
        const active = zoneAt(p) === name;
        const tx = sx((x0 + x1) / 2);
        // Try the other edge of a quadrant before dropping a label in a cluster.
        const positions = y0 === 0 ? [0.27, 0.74, 0.5] : [0.23, 0.78, 0.5, 0.16];
        const ty = positions
          .map((k) => sy(y0 + (y1 - y0) * k))
          .find(
            (py) =>
              !(tx < x && Math.abs(y - py) < 10) &&
              !points.some(
                (d) =>
                  Math.abs(sx(d.ai_proficiency) - tx) < (small ? 41 : 51) &&
                  Math.abs(sy(d.think_intensity) - py) < (small ? 18 : 22),
              ),
          );
        if (ty !== undefined) label(chart, tx, ty, name, "quad-label" + (active ? " current" : ""));
      }
    }
    const guide = { "stroke-dasharray": "3 4", "stroke-width": 1.15 };
    line(chart, left, y, x, y, "#8cf5ddac", guide);
    line(chart, x, y, x, bottom, "#8cf5ddac", guide);
    for (const [cx, cy] of [
      [left, y],
      [x, bottom],
    ])
      svg(chart, "circle", { cx, cy, r: 2.8, fill: "var(--foam)" });
    const maxTurns = Math.max(1, ...points.slice(1).map((d) => d.valid_turns));
    // Trajectory directional arrows (P1 -> P2 -> P3)
    if (mode === "trajectory" && points.length >= 2) {
      const defs = chart.querySelector("defs") || svg(chart, "defs", {});
      const mk = svg(defs, "marker", {
        id: "trajArrow", viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto",
      });
      svg(mk, "path", { d: "M1 1.5 L8.5 5 L1 8.5 z", fill: "var(--foam)" });
      for (let k = 0; k < points.length - 1; k++) {
        const ax = sx(points[k].ai_proficiency), ay = sy(points[k].think_intensity);
        const bx = sx(points[k + 1].ai_proficiency), by = sy(points[k + 1].think_intensity);
        const dist = Math.hypot(bx - ax, by - ay);
        if (dist > 14) {
          const shrink = 11 / dist;
          const x1 = ax + (bx - ax) * shrink, y1 = ay + (by - ay) * shrink;
          const x2 = bx - (bx - ax) * shrink, y2 = by - (by - ay) * shrink;
          const reached = k < selected;
          line(chart, x1, y1, x2, y2, "var(--foam)", {
            "stroke-width": reached ? 2.2 : 1.3,
            "marker-end": reached ? "url(#trajArrow)" : "",
            "stroke-dasharray": reached ? "" : "4 4",
            opacity: reached ? 0.94 : 0.28,
          });
        }
      }
    }
    // The select and arrow controls can also reach points sharing the same coordinates.
    const locations = points.map((d) => [sx(d.ai_proficiency), sy(d.think_intensity)]);
    points.forEach((d, i) => {
      if (i === selected) return;
      const cx = sx(d.ai_proficiency),
        cy = sy(d.think_intensity);
      const g = svg(chart, "g", { class: "plot-point" });
      svg(g, "title", {}, `${d.name} · ${score(d.think_intensity)} / ${score(d.ai_proficiency)}`);
      svg(g, "circle", { cx, cy, r: 12, fill: "transparent", class: "focus-ring" });
      const radius = mode === "trajectory" ? 8.5 : i === 0 ? 6 : 3 + 6 * Math.sqrt(d.valid_turns / maxTurns);
      const reachedPt = mode !== "trajectory" || i <= selected;
      svg(g, "circle", {
        cx,
        cy,
        r: radius * (small ? 0.78 : 1),
        fill: mode === "trajectory" ? (reachedPt ? "#bdf8e8" : "#6ea8b8") : i === 0 ? "var(--foam)" : "#d9e9ff",
        stroke: "#102e42",
        "stroke-width": 1.4,
        opacity: reachedPt ? 0.94 : 0.42,
      });
      if (mode === "trajectory") {
        label(g, cx, cy, String(d.stepNum), "traj-num");
        if (i === 0 || i === points.length - 1) label(g, cx, cy + 16, d.short || d.id, "traj-tag");
      }
      g.onclick = (e) => {
        stopPlay();
        const rect = chart.getBoundingClientRect();
        const distances = locations.map(([u, v], j) =>
          j === selected ? Infinity : Math.hypot(e.clientX - rect.left - u, e.clientY - rect.top - v),
        );
        const nearest = Math.min(...distances);
        selectPoint(nearest <= 12 ? distances.indexOf(nearest) : i);
      };
    });
    const marker = svg(chart, "g", { "pointer-events": "none" });
    for (const [r, fill, stroke] of [
      [19, "#75ffd322", "#acffe254"],
      [12, "#7affdd40", "#c9fff5bf"],
      [mode === "trajectory" ? 9.5 : 6.8, "#ffffff", "#2eddbd"],
    ]) {
      svg(marker, "circle", { cx: x, cy: y, r: r * (small ? 0.82 : 1), fill, stroke, "stroke-width": 1.4 });
    }
    if (mode === "trajectory") {
      label(marker, x, y, String(p.stepNum), "traj-num");
      label(marker, x, Math.max(12, y - 24), `${p.short || p.id} · ${p.stage_label}`, "quad-label current");
    } else if (!selected && mode !== "personal") {
      label(marker, x, Math.max(6, y - 26), "个人", "quad-label current");
    }
    const description = svg(chart, "title", {}, chart.getAttribute("aria-label"));
    chart.prepend(description);
  }
  watchSize($("quadChart"), drawMap);
  switchMode("personal");

  // Summaries are drawn from the same items as their expanded views.
  function preview(id, caption, values = [], type = "bars") {
    const row = $(id);
    row.replaceChildren();
    if (values.length && values.some((v) => v > 0)) {
      const w = 78,
        h = 22,
        n = values.length,
        step = w / n,
        max = Math.max(...values);
      const g = svg(row, "svg", { width: w, height: h, viewBox: `0 0 ${w} ${h}`, "aria-hidden": "true" });
      const sy = (v) => h - (v * h) / max;
      if (type === "line" && n > 1) {
        const path = values.map((v, i) => [(i * w) / (n - 1), sy(v)].join(",")).join(" ");
        svg(g, "polyline", {
          points: path,
          fill: "none",
          stroke: "var(--teal)",
          "stroke-width": 1.8,
          "stroke-linejoin": "round",
        });
        svg(g, "circle", { cx: w, cy: sy(values[n - 1]), r: 2.6, fill: "var(--teal)" });
      } else {
        values.forEach((v, i) =>
          svg(g, "rect", {
            x: i * step,
            y: sy(v),
            width: step * 0.66,
            height: h - sy(v),
            rx: 1.6,
            fill: type === "scores" ? (dims[i].axis === "Y" ? "var(--teal)" : "var(--blue)") : "var(--blue)",
          }),
        );
      }
    }
    add(row, "span", "", caption);
  }
  const x2 = dims.find((d) => d.code === "X2");
  const modelCount = x2?.raw_metrics?.unique_models;
  preview(
    "scorePreview",
    dims.length + " 项计分" + (P.pending?.length ? " · " + P.pending.length + " 项待验证" : ""),
    dims.map((d) => d.score),
    "scores",
  );
  preview(
    "toolPreview",
    agents.length + " 款工具" + (modelCount != null ? " · " + num(modelCount) + " 个模型" : ""),
    agents.map((d) => d.valid_turns),
  );
  preview(
    "activityPreview",
    period.days + " 天",
    (P.weekly || []).map((w) => w.total),
    "line",
  );

  function drawRadar(dims) {
    const radar = $("radarSvg");
    radar.replaceChildren();
    radar.style.display = "";
    if (dims.length >= 3) {
      const xy = (i, r) => {
        const a = (2 * Math.PI * i) / dims.length - Math.PI / 2;
        return [160 + Math.cos(a) * r, 140 + Math.sin(a) * r];
      };
      const polygon = (radius, attrs) =>
        svg(radar, "polygon", {
          points: dims.map((d, i) => xy(i, radius(d)).join(",")).join(" "),
          ...attrs,
        });
      for (const r of [20, 40, 60, 80, 100]) polygon(() => r, { fill: "none", stroke: "var(--track)" });
      dims.forEach((d, i) => {
        const [x, y] = xy(i, 100);
        line(radar, 160, 140, x, y, "var(--line)");
        label(radar, ...xy(i, 123), dimNames[d.code] || d.name, "radar-label");
      });
      polygon((d) => d.score, {
        fill: "var(--teal)",
        "fill-opacity": 0.13,
        stroke: "var(--teal)",
        "stroke-width": 2,
      });
      dims.forEach((d, i) => {
        const [cx, cy] = xy(i, d.score);
        svg(radar, "circle", {
          cx,
          cy,
          r: 4,
          fill: d.axis === "Y" ? "var(--teal)" : "var(--blue)",
          stroke: "var(--panel)",
          "stroke-width": 1.6,
        });
      });
    } else radar.style.display = "none";
  }
  function drawScores() {
    const panels = $("dimensions");
    if (!dims.length) {
      add(panels, "p", "empty", "没有单项分数");
      drawRadar([]);
    }
    const tabs = $("scoreTabs");
    for (const [id, title, total] of [
      ["Y", yAxisTitle, axes.think_intensity],
      ["X", xAxisTitle, axes.ai_proficiency],
    ]) {
      const group = dims.filter((d) => d.axis === id);
      if (!group.length) continue;
      const list = add(panels, "div", "dim-group");
      add(list, "h3", "", title + "  " + score(total)).hidden = true;
      const tab = button(tabs, title + "  " + score(total), () => {
        press(tabs, tab);
        for (const child of panels.children) child.hidden = child !== list;
        drawRadar(group);
        $("radarSvg").setAttribute("aria-label", title + "各项得分");
      });
      tab.dataset.axis = id;
      tab.setAttribute("aria-pressed", "false");
      list.hidden = true;
      for (const d of group) {
        const row = add(list, "details", "item dimension");
        row.dataset.dimension = d.code;
        const head = add(row, "summary");
        const titleCell = add(head, "span", "dim-head");
        const topRow = add(titleCell, "span", "dim-top");
        add(topRow, "b", "", isV6 ? d.name : dimNames[d.code] || d.name);
        if (d.anchor_level != null && d.anchor_label) {
          const lp = add(topRow, "span", "lvl-pill", `L${d.anchor_level} · ${d.anchor_label.split("· ").pop()}`);
          lp.dataset.lvl = String(d.anchor_level);
        }
        const subDesc = d.plain_desc || (isV6 ? plainDescFallback[d.code] : "");
        if (subDesc) add(titleCell, "small", "", subDesc);
        bar(head, d.score, id === "Y" ? "" : "blue");
        add(head, "b", "value", score(d.score));
        const detail = add(row, "div", "basis muted");
        add(detail, "p", "", `占${title}的 ${pct(d.weight * 100)}。${dimensionNote(d)}`);
        if (d.next_step) {
          add(detail, "p", "dim-next", "行为锚定升级建议：" + d.next_step);
        }
        if (d.example && !inline && !P.strict_privacy) {
          const example = add(detail, "div", "example");
          add(example, "small", "", d.example.date + " · " + d.example.agent);
          add(example, "p", "", d.example.text);
        }
        if ((d.code === "X5" || (isV6 && d.code === "X3")) && skills.library && skills.library.components) {
          row.id = "skillScore";
          for (const [key, caption, limit] of [
            ["maintenance", "个人维护", 40],
            ["organization", "整理程度", 25],
            ["reuse", "跨日复用", 20],
            ["verification", "同轮核验", 15],
          ]) {
            const value = skills.library.components[key];
            const line = add(detail, "div", "skill-score");
            add(line, "span", "", caption);
            bar(line, (100 * value) / limit);
            add(line, "b", "", score(value) + " / " + limit);
          }
          button(detail, "查看技能库依据", () => {
            $("libraryPanel").open = true;
            if (!$("drawer-2").open) toggleChapter($("drawer-2"));
            else focusChapter($("drawer-2"));
          }).className = "button";
        }
      }
      for (const item of P.pending || []) {
        if (!item.code.startsWith(id)) continue;
        const line = add(list, "div", "pending", item.name);
        add(line, "span", "", item.scenes + " 个场景 · 待验证");
      }
      if (id === "X" && skills.library?.score === null) {
        const line = add(list, "div", "pending", "技能积累");
        add(line, "span", "", "记录不足 · 未计分");
      }
    }
    tabs.firstElementChild?.click();
    const rules = $("rules");
    add(rules, "p", "muted", `综合分 = ${yAxisTitle} × 55% + ${xAxisTitle} × 45%。单项权重见各项明细。`);
    if (isV6) {
      add(
        rules,
        "p",
        "muted",
        "每项分数同步映射到 0–4 级行为锚定（0 级无意识使用 → 1 级单轮问答 → 2 级主动把关 → 3 级规范协作 → 4 级系统编排），覆盖问题界定与拆解、上下文引导、幻觉验证、工作流闭环与数据脱敏问责。",
      );
      add(
        rules,
        "p",
        "muted",
        "所有风险提示仅基于对话内可证实证据（搬运式报错、连续返工段、把选择题甩回 AI），不猜测对话框之外的 IDE Diff 核验。",
      );
      add(
        rules,
        "p",
        "muted",
        "证据不足的维度自动转入待验证，不按 0 分拉低总分；其余同轴已测维度按比例重归一。模型档位仅作成本与速度提示。",
      );
    } else if (P.rubric_version === "5.1") {
      add(
        rules,
        "p",
        "muted",
        "新增指标按对话中的行为线索试评。每个会话每天算一个场景，每项只取证据最完整的一次。",
      );
      add(
        rules,
        "p",
        "muted",
        "每个相关场景记 1 分，两种支持线索各加 1 分，按满分 3 分折算。少于 3 个场景或不足 2 天，暂不计分。",
      );
      const libraryScore = dims.find((d) => d.code === "X5");
      add(
        rules,
        "p",
        "muted",
        "缺项的权重按比例分给同轴其他项。" +
          (libraryScore ? "技能积累固定占 AI 熟练度的 " + pct(libraryScore.weight * 100) + "。" : ""),
      );
      if (scheduled)
        add(
          rules,
          "p",
          "muted",
          num(hygiene.valid_turns) + " 轮记录中，" + num(scheduled) + " 轮疑似重复定时指令，只计入活动趋势。",
        );
      add(rules, "p", "muted", "深夜使用和代码提交不计分。不同工具的可用证据不同，分数不宜直接排名。");
    }
    if (limits) {
      add(rules, "p", "muted", `四象限分界为思考强度 ${limits.y_mid} 分、AI 熟练度 ${limits.x_mid} 分。`);
      add(
        rules,
        "p",
        "muted",
        `思考强度 ≥ ${limits.frontier_y}，AI 熟练度 ≥ ${limits.frontier_x}，有效对话 ≥ ${limits.frontier_min_valid_turns ?? 40} 轮，归入前沿区。`,
      );
    }
    add(rules, "p", "muted", "“前沿 10×”是评分类别，报告没有测量实际效率倍数。");
    const suggestions = {
      "rec-model-routing": "试用轻量模型处理简单排查和改写。",
      "rec-switch-tax": "专注时同时处理的项目尽量控制在两个以内。",
      "rec-contract": "交给 AI 执行前，写清验收条件。",
      "rec-skills": "把重复的步骤保存为技能，供下次复用。",
      "rec-rhythm": "合并零散请求，集中验收结果。",
    };
    $("suggestions").hidden = !P.recommendations?.length;
    for (const r of P.recommendations || []) {
      const item = add($("recList"), "div", "recommendation");
      add(item, "b", "", suggestions[r.id] || r.title);
      add(item, "span", "muted", r.target.replace(/^(目标|现状)：/, "").replace("盲目甩手", "缺少验收记录的"));
    }
  }
  function dimensionNote({ code, raw_metrics: m, formula_summary: summary }) {
    if (code === "X2" && m?.modeled_turns < 5) return "有模型信息的对话不足 5 轮，取基准分。";
    const cap = summary.match(/封顶 (\d+(?:\.\d+)?) 分/);
    if (code === "X2" && cap && m?.modeled_turns && m.tiers?.flagship) {
      const share = pct((m.tiers.flagship * 100) / m.modeled_turns);
      return `有模型记录的 ${num(m.modeled_turns)} 轮中，${share} 使用了旗舰模型。本项上限为 ${cap[1]} 分。`;
    }
    return summary
      .replace("盲目甩手", "未见验收记录")
      .replace("契约式授权", "按流程授权")
      .replace("互动批判", "质疑与纠正")
      .replace("子代理派发", "调用子代理")
      .replace("长程托管任务", "长任务")
      .replace("L4 架构占比", "深度分析占")
      .replace("L3+L4 高阶占比", "深度对话占")
      .replace("种 Skill", "种技能")
      .replace("关键工具链动作", "工具操作");
  }
  drawScores();

  function drawOutcomes(items) {
    if (!items?.length) return;
    $("results").hidden = false;
    const measured = items.filter((item) => item.status === "measured").length;
    const reported = items.filter((item) => item.status === "self_reported").length;
    const pendingCnt = items.length - measured - reported;
    const parts = [];
    if (measured) parts.push(measured + " 项实测");
    if (reported) parts.push(reported + " 项自述");
    if (pendingCnt) parts.push(pendingCnt + " 项待验证");
    $("outcomePreview").textContent = parts.join(" · ");
    const list = $("outcomeList");
    for (const item of items) {
      const row = add(list, "div", "outcome-row");
      add(row, "b", "", item.name);
      add(row, "p", "", (item.date ? item.date + " · " : "") + item.note);
      const cls = item.status === "measured" ? "measured" : item.status === "self_reported" ? "reported" : "";
      const txt = item.status === "measured" ? "实测记录" : item.status === "self_reported" ? "本人自述" : "待验证";
      add(row, "span", cls, txt);
      if (item.observation) add(row, "p", "observation", item.observation);
    }
    add(list, "p", "muted", "成果单独记录，不重复计入综合分。");
  }
  drawOutcomes(P.outcomes);

  function drawLibrary(lib) {
    $("libraryPanel").hidden = false;
    $("libraryCount").textContent = lib.score == null ? "证据不足，未计分" : "技能积累 " + score(lib.score);
    const box = $("libraryInfo");
    const facts = add(box, "div", "facts");
    for (const [name, value] of [
      ["有维护记录", lib.maintained],
      ["跨日修改", lib.iterated],
      ["修改后复用", lib.reused_after_edit],
    ])
      fact(facts, name, value, "项");
    const receipts = add(box, "details", "more");
    add(receipts, "summary", "", "维护记录");
    add(
      receipts,
      "p",
      "muted",
      `Git 修改涉及 ${lib.git_edited} 项，按要求调整涉及 ${lib.requested} 项。相同技能只计一次。`,
    );
    add(receipts, "p", "muted", `自动整理涉及 ${lib.automatic} 项。仅有自动记录不计个人维护分。`);
    const sourceNames = {
      external: "外部安装",
      generated: "助手生成",
      bundled: "工具自带",
      user: "用户创建",
      unknown: "来源未知",
    };
    if (lib.examples?.length) {
      const scroll = add(receipts, "div", "scroll");
      scroll.tabIndex = 0;
      const table = add(scroll, "table");
      const heading = add(add(table, "thead"), "tr");
      for (const s of ["技能", "修改依据", "首次修改", "修改天数", "后续使用天数"])
        add(heading, "th", "", s).scope = "col";
      const body = add(table, "tbody");
      const signals = { git: "Git 提交", requested: "要求助手修改", user: "本人操作" };
      for (const example of lib.examples) {
        const tr = add(body, "tr");
        add(tr, "th", "", example.skill).scope = "row";
        for (const value of [
          [
            example.source !== "unknown" ? sourceNames[example.source] : "",
            ...example.signals.map((k) => signals[k]),
          ]
            .filter(Boolean)
            .join(" · "),
          example.first_edit,
          example.edit_days,
          example.reuse_days,
        ])
          add(tr, "td", "", value);
      }
    } else if (inline && lib.maintained) add(receipts, "p", "muted", "具体技能名称仅在本地完整版显示。");

    const sources = add(box, "details", "more");
    add(sources, "summary", "", "来源与整理");
    add(sources, "p", "muted", `截至 ${lib.as_of}，本机按名称去重后有 ${num(lib.total)} 项技能。`);
    const strip = add(sources, "div", "tier-bar");
    const inventory = add(sources, "table", "inventory");
    const head = add(add(inventory, "thead"), "tr");
    for (const s of ["来源", "总数", "用过", "复用", "维护"]) add(head, "th", "", s).scope = "col";
    const tbody = add(inventory, "tbody");
    Object.entries(sourceNames).forEach(([id, title], i) => {
      const counts = lib.by_source[id],
        color = ["var(--blue)", "var(--teal)", "var(--gold)", "var(--soft)", "var(--dim)"][i];
      const band = add(strip, "i");
      band.style.width = (100 * counts.total) / Math.max(1, lib.total) + "%";
      band.style.background = color;
      const tr = add(tbody, "tr");
      const origin = add(tr, "th", "", title);
      origin.style.setProperty("--key", color);
      origin.scope = "row";
      if (id === "user" && !counts.total) {
        add(tr, "td", "muted", "未找到明确创建记录").colSpan = 4;
        return;
      }
      for (const k of ["total", "used", "reused", "maintained"]) add(tr, "td", "", num(counts[k]));
    });
    add(
      sources,
      "p",
      "muted",
      "“用户创建”只统计有明确创建记录的技能。来源未知也可能包含自建技能。下载后改过的技能同样计入维护。",
    );
    const usage = add(sources, "div", "facts");
    for (const [s, n] of [
      ["匹配到技能库", lib.matched],
      ["有使用说明", lib.documented],
      ["有分类或索引", lib.organized],
      ["跨日复用", lib.reused],
      ["同轮有核验", lib.verified],
    ])
      fact(usage, s, n, "项");
    add(
      sources,
      "p",
      "muted",
      `评估期识别出 ${lib.seen} 个技能名，其中 ${lib.seen - lib.matched} 个未匹配到本机文件，未参与比例计算。`,
    );
    const method = add(box, "details", "more");
    add(method, "summary", "", "计分方法");
    const reasons = {
      no_library: "没有可读取的本机技能库",
      sparse: "使用天数或次数不足",
      low_coverage: "匹配到的技能不足一半",
      unknown_origin: "缺少可核对的来源和维护记录",
      no_history: "没有可核对的变更历史",
    };
    if (lib.status !== "rated") add(box, "p", "muted", reasons[lib.status] + "，本次沿用原有评分。");
    for (const s of [
      "个人维护占 40 分。每项维护、跨日修改、修改后跨日复用各计 5 分，分别最多算 3、2、3 项。",
      "整理占 25 分。使用说明占 15 分，分类或索引占 10 分。跨日复用占 20 分，同轮有测试或核验记录占 15 分。按匹配到的技能比例计算。",
      "核验记录只能说明当轮出现了检查，无法证明技能有效。技能积累只计入个人评分。",
      "同名技能合并统计。修改后复用指之后的日期出现了同名调用，无法核实调用的是哪个版本。",
    ])
      add(method, "p", "muted", s);
  }
  if (skills.library) drawLibrary(skills.library);

  function drawWorkflows(wf) {
    if (!wf || (!wf.defined_total && !wf.runs_total)) return;
    $("workflowPanel").hidden = false;
    $("workflowCount").textContent =
      wf.runs_total > 0
        ? `${num(wf.defined_total)} 项 · 静默完成 ${num(wf.silent_runs)} 次`
        : `${num(wf.defined_total)} 项资产`;
    const box = $("workflowInfo");
    const facts = add(box, "div", "facts");
    fact(facts, "工作流资产", wf.defined_total, "项");
    fact(facts, "实跑次数", wf.runs_total, "次");
    fact(facts, "静默完成", wf.silent_runs, "次");
    fact(facts, "人工介入", wf.human_interventions, "次");
    if (wf.silent_rate != null) fact(facts, "免打扰率", pct(wf.silent_rate), "", "word");
    add(box, "p", "muted", wf.summary);
    if (wf.sources?.length) {
      const scroll = add(box, "div", "scroll");
      scroll.tabIndex = 0;
      const tbl = add(scroll, "table");
      const h = add(add(tbl, "thead"), "tr");
      for (const col of ["来源", "资产数", "实跑", "静默完成", "人工介入", "活跃天"]) add(h, "th", "", col).scope = "col";
      const tb = add(tbl, "tbody");
      for (const s of wf.sources) {
        const tr = add(tb, "tr");
        add(tr, "th", "", s.name).scope = "row";
        for (const v of [s.defined, s.runs, s.silent_runs, s.human_interventions, s.active_days])
          add(tr, "td", "", num(v));
      }
    }
  }
  if (P.workflows) drawWorkflows(P.workflows);

  function drawTools() {
    const list = $("agentTbody");
    if (!agents.length) add(list, "p", "empty", "没有分工具记录");
    else {
      const headings = add(list, "div", "tool-grid tool-head");
      for (const text of ["工具", "对话轮数", "思考强度", "AI 熟练度", "综合分"])
        add(headings, "span", "", text);
    }
    agents.forEach((a, i) => {
      const item = add(list, "details", "item");
      const row = add(item, "summary", "tool-grid");
      row.setAttribute(
        "aria-label",
        `${a.name}，${a.valid_turns} 轮，思考强度 ${score(a.think_intensity)}，AI 熟练度 ${score(a.ai_proficiency)}，综合分 ${score(a.composite)}`,
      );
      add(row, "span", "", a.name);
      add(row, "span", "", num(a.valid_turns));
      for (const [v, cls] of [
        [a.think_intensity, ""],
        [a.ai_proficiency, "blue"],
      ]) {
        const cell = add(row, "span", "cell");
        bar(cell, v, cls);
        add(cell, "span", "", score(v));
      }
      add(row, "b", "value", score(a.composite));
      const extra = add(item, "div", "tool-extra");
      const desc = [zones[a.quadrant_id] || a.quadrant_label];
      if (a.rated_count != null) desc.push(a.rated_count + " 项计分");
      if (a.skills_triggered != null) desc.push("调用技能 " + num(a.skills_triggered) + " 轮");
      if (a.models_used?.length) desc.push("常用模型 " + a.models_used.join("、"));
      add(extra, "p", "muted", desc.filter(Boolean).join(" · "));
      button(extra, "在图中查看", () => {
        switchMode("agents", i + 1);
        $("pointSelect").focus({ preventScroll: true });
        window.scrollTo({ top: 0, behavior: "instant" });
      }).className = "button";
    });
    const tierNames = { flagship: "旗舰", mid: "均衡", light: "轻量", unknown: "其他" };
    const total = models.total_modeled || 0;
    $("modelCount").textContent = "已识别 " + num(total) + " 轮";
    if (total) {
      const colors = {
        flagship: "var(--teal)",
        mid: "var(--blue)",
        light: "var(--gold)",
        unknown: "var(--dim)",
      };
      const bands = add($("tierComp"), "div", "tier-bar");
      const key = add($("tierComp"), "div", "tier-key");
      for (const [k, v] of Object.entries(models.tiers || {})) {
        const color = colors[k] || colors.unknown;
        const band = add(bands, "i");
        band.style.width = (v / total) * 100 + "%";
        band.style.background = color;
        const info = add(
          key,
          "span",
          "",
          `${tierNames[k] || k}  ${num(v)} 轮 · ${((100 * v) / total).toFixed(1)}%`,
        );
        info.style.setProperty("--key", color);
      }
      const missing = scoredTurns - total;
      if (missing > 0) add($("tierComp"), "p", "muted", `另有 ${num(missing)} 轮缺少模型记录，未计入占比。`);
    }
    $("skillCount").textContent = `${num(skills.unique_count)} 种 · ${num(skills.total_triggered)} 轮`;
    for (const [container, entries, field] of [
      [$("modelList"), models.top || [], "model"],
      [$("skillList"), skills.top || [], "skill"],
    ]) {
      if (!entries.length) {
        add(
          container,
          "p",
          "empty",
          inline && field === "skill" && skills.unique_count ? "在本地报告中查看技能排行。" : "没有用量排行",
        );
        continue;
      }
      add(container, "h3", "", `使用最多的 ${entries.length} ${field === "model" ? "个模型" : "种技能"}`);
      const max = Math.max(1, ...entries.map((v) => v.turns));
      for (const entry of entries) {
        const row = add(container, "div", "rank");
        add(row, "span", "", entry[field]);
        bar(row, (entry.turns * 100) / max);
        add(row, "b", "", num(entry.turns) + " 轮");
        if (field === "model") add(row, "span", "muted", tierNames[entry.tier] || entry.tier);
      }
    }
  }
  drawTools();

  // Keep the units separate and make every interval readable without a hover.
  const groups = [
    ["weekly", "每周"],
    ["daily", "每天"],
    ["hourly", "时段"],
  ].filter(([key]) => P[key]?.length);
  let group = groups[0]?.[0],
    metric = "total",
    index = 0;
  const timeText = (row) =>
    group === "hourly" ? String(row.hour).padStart(2, "0") + ":00" : group === "daily" ? row.date : row.range;
  const series = [
    ["total", "对话"],
    ["commits", "提交"],
    ["switches", "项目切换"],
    ["contractual", "按流程授权"],
  ];
  const levels = [
    ["L4", "深度分析", "var(--teal)"],
    ["L3", "讨论方案", "var(--blue)"],
    ["L2", "具体任务", "var(--soft)"],
    ["L1", "简单问答", "var(--track)"],
  ];
  function trendParts(row) {
    if (metric !== "total") return [[row[metric], "var(--blue)"]];
    if (group === "hourly")
      return [
        [row.l34, "var(--teal)"],
        [row.total - row.l34, "var(--track)"],
      ];
    return levels.map(([id, , color]) => [row[id], color]);
  }
  function drawTimeline() {
    const chart = $("tlChart"),
      W = chart.clientWidth,
      H = chart.clientHeight;
    if (!W || !H || !group) return;
    const rows = P[group],
      step = (W - 56) / rows.length;
    const width = Math.min(50, step * 0.65),
      base = H - 28;
    const max = Math.max(1, ...rows.map((r) => r[metric]));
    const magnitude = 10 ** Math.max(0, Math.floor(Math.log10(max / 4)));
    const tick = Math.ceil(max / 4 / magnitude) * magnitude;
    const scale = (base - 12) / (4 * tick);
    const cx = (i) => 40 + (i + 0.5) * step;
    chart.replaceChildren();
    chart.setAttribute("viewBox", `0 0 ${W} ${H}`);
    for (let i = 0; i <= 4; i++) {
      const y = base - tick * i * scale;
      line(chart, 36, y, W - 8, y, "var(--line)");
      label(chart, 30, y, num(tick * i), "trend-label", "end");
    }
    svg(chart, "rect", {
      id: "cursor",
      y: 5,
      x: cx(index) - step / 2,
      width: step,
      height: base - 5,
      rx: 4,
      fill: "var(--teal)",
      opacity: 0.09,
    });
    const skip = Math.max(1, Math.ceil((group === "daily" ? 65 : 38) / step));
    rows.forEach((row, i) => {
      const x = cx(i);
      let y = base;
      for (const [v, fill] of trendParts(row)) {
        if (!(v > 0)) continue;
        y -= v * scale;
        svg(chart, "rect", { x: x - width / 2, y, width, height: v * scale, fill });
      }
      if (i % skip === 0 && (x < W - 25 || group !== "daily")) {
        const name = group === "weekly" ? row.week : group === "daily" ? row.date.slice(5) : row.hour + "时";
        label(chart, x, base + 16, name, "trend-label");
      }
      if (row.cross_device_gap) svg(chart, "circle", { cx: x, cy: base + 4, r: 2, fill: "var(--gold)" });
    });
    chart.setAttribute(
      "aria-label",
      groups.find((g) => g[0] === group)[1] + series.find((m) => m[0] === metric)[1] + "，可用下方按钮逐项查看",
    );
    const inspect = (e) => {
      const x = e.clientX - chart.getBoundingClientRect().left;
      const slot = Math.max(0, Math.min(rows.length - 1, Math.floor((x - 40) / step)));
      if (slot !== index) showTime(slot);
    };
    chart.onpointermove = (e) => {
      if (e.pointerType === "mouse") inspect(e);
    };
    chart.onclick = inspect;
  }
  function showTime(i) {
    const rows = P[group],
      row = rows[i];
    index = i;
    $("prevDate").disabled = i === 0;
    $("nextDate").disabled = i === rows.length - 1;
    $("dateLabel").textContent = timeText(row);
    const slot = ($("tlChart").clientWidth - 56) / rows.length;
    $("cursor")?.setAttribute("x", 40 + i * slot);
    const report = $("dateStats");
    report.replaceChildren();
    fact(report, "有效对话", row.total, "轮");
    fact(report, "深度对话", row.l34 ?? row.L3 + row.L4, "轮");
    if (group !== "hourly") {
      fact(report, "代码提交", row.commits, "次");
      fact(report, "项目切换", row.switches, "次");
      fact(report, "按流程授权", row.contractual, "轮");
    }
  }
  function setMetric(key) {
    metric = key;
    press($("metrics"), $("metrics").querySelector(`[data-tl-mode="${key}"]`));
    const keyRow = $("legend");
    keyRow.replaceChildren();
    if (metric === "total") {
      const items =
        group === "hourly"
          ? [
              ["", "深度对话", "var(--teal)"],
              ["", "其他对话", "var(--track)"],
            ]
          : levels;
      for (const [, name, color] of items) add(keyRow, "span", "", name).style.setProperty("--key", color);
    }
    if (group === "daily" && period.cross_device_gap_days?.length)
      add(keyRow, "span", "", "可能缺记录").style.setProperty("--key", "var(--gold)");
    drawTimeline();
  }
  function setGroup(key) {
    group = key;
    press($("granularity"), $("granularity").querySelector(`[data-range="${key}"]`));
    const hours = group === "hourly";
    $("metrics").hidden = hours;
    setMetric(hours ? "total" : metric);
    showTime(P[group].length - 1);
    $("timeTable").replaceChildren();
    const table = add($("timeTable"), "table");
    const head = add(add(table, "thead"), "tr");
    const headings = hours
      ? ["时段", "对话", "深度对话"]
      : ["日期", "对话", "简单问答", "具体任务", "讨论方案", "深度分析", "深度占比", "提交", "切换", "授权"];
    for (const title of headings) add(head, "th", "", title).scope = "col";
    const body = add(table, "tbody");
    for (const r of P[group]) {
      const row = add(body, "tr");
      add(row, "th", "", timeText(r) + (r.cross_device_gap ? " *" : "")).scope = "row";
      const fields = hours
        ? [r.total, r.l34]
        : [r.total, r.L1, r.L2, r.L3, r.L4, pct(r.l34_pct), r.commits, r.switches, r.contractual];
      for (const v of fields) add(row, "td", "", num(v));
    }
    if (!hours)
      add(
        $("timeTable"),
        "p",
        "muted",
        "深度对话包括讨论方案和深度分析。" +
          (group === "daily" && period.cross_device_gap_days?.length ? "星号表示本机记录可能不完整。" : ""),
      );
  }
  if (groups.length) {
    for (const [key, name] of groups) button($("granularity"), name, () => setGroup(key)).dataset.range = key;
    for (const [key, name] of series) button($("metrics"), name, () => setMetric(key)).dataset.tlMode = key;
    $("prevDate").onclick = () => showTime(index - 1);
    $("nextDate").onclick = () => showTime(index + 1);
    setGroup(group);
    watchSize($("tlChart"), drawTimeline);
  } else add($("timeline").parentElement, "p", "empty", "没有分时段记录");
  $("timeline").hidden = !groups.length;
  $("removed").textContent = "未计分 " + num(hygiene.raw_turns - scoredTurns) + " 轮";
  const filterList = add($("filters"), "div", "facts");
  for (const [title, key] of [
    ["原始记录", "raw_turns"],
    ["中断重试", "dropped_infra_retry"],
    ["测试或系统消息", "dropped_probe_noise"],
    ["跨端重复", "dropped_cross_client_dup"],
    ["计入趋势", "valid_turns"],
  ])
    fact(filterList, title, hygiene[key], "轮");
  if (scheduled)
    add(
      $("filters"),
      "p",
      "muted",
      "其中 " + num(scheduled) + " 轮疑似重复定时指令。实际计分 " + num(scoredTurns) + " 轮。",
    );
  const allocation = add($("filters"), "div", "facts");
  for (const [title, key] of [
    ["按流程授权", "contractual_delegation_turns"],
    ["互动协作", "interactive_collab_turns"],
    ["未见核验", "blind_handover_turns"],
    ["常规对话", "routine_turns"],
  ])
    if (hygiene[key] != null) fact(allocation, title, hygiene[key], "轮");
  if (P.execution_stats?.long_runs != null) {
    add(
      $("filters"),
      "p",
      "muted",
      "计分对话中，运行至少 60 秒的有 " +
        num(P.execution_stats.long_runs) +
        " 轮，深夜对话占 " +
        pct(100 * P.execution_stats.late_rate) +
        "。",
    );
  }
  if (period.cross_device_gap_days?.length) {
    add($("filters"), "p", "muted", "以下日期有代码提交，但本机对话很少，记录可能不完整。");
    add($("filters"), "p", "muted", period.cross_device_gap_days.join("、"));
  }

  // The local evidence reader shows one excerpt at a time alongside its scoring rationale.
  let page = 0;
  function showCase(i) {
    page = i;
    $("prevCase").disabled = i === 0;
    $("nextCase").disabled = i === evidence.length - 1;
    $("casePage").textContent = `${i + 1} / ${evidence.length}`;
    Array.from($("evList").children).forEach((item, index) => (item.hidden = index !== page));
  }
  function renderEvidence() {
    const count = inline ? P.case_count : evidence.length;
    $("calPreviewStat").textContent = num(count) + " 条";
    const kinds = {
      unbox_inquiry: "理解留存 · 机制追问",
      premise_fix: "理解留存 · 前提纠偏",
      contractual_delegation: "可控杠杆 · 契约授权",
      highlight: "深度对话",
      error_paste: "改进样本 · 搬运式报错",
      rework_streak: "改进样本 · 连续返工",
      choice_punt: "改进样本 · 选择题甩回 AI",
      gap: "未见验收记录",
      excluded: "未计入评分",
    };
    if (!evidence.length) {
      $("reviewPane").hidden = true;
      add(
        $("reviewPane").parentElement,
        "p",
        "empty",
        inline && P.case_count ? "在本地完整报告中可逐条查看脱敏原话与判定依据。" : "本次没有可查看的案例。",
      );
      return;
    }
    const impactOf = {
      unbox_inquiry: "正向计入：追问原理与假设，拉升「机制追问（Y2）」",
      premise_fix: "正向计入：指出概念/范围前提错，拉升「前提纠偏（Y3）」",
      contractual_delegation: "正向计入：规则授权与验收闭环，拉升 X1 与 Y4",
      highlight: "正向计入：拉升 Y 轴得分",
      error_paste: "风险提示：仅丢现象/报错片段，未追问根因（影响 Y3）",
      rework_streak: "风险提示：连续多轮返工拉扯，缺少硬证据核验（影响 Y4）",
      choice_punt: "风险提示：AI 提出方案取舍后直接甩回拍板（影响 Y2）",
      gap: "负向提示：缺少验收或约束记录",
      excluded: "已移出分母：不影响任何维度得分",
    };
    const warnKinds = new Set(["error_paste", "rework_streak", "choice_punt", "gap"]);
    for (const v of evidence) {
      const item = add($("evList"), "article");
      const left = add(item, "div", "ev-left");
      add(left, "h3", "", v.tag || kinds[v.kind] || "");
      add(left, "p", "muted", [v.date, v.agent, P.strict_privacy ? "" : v.project].filter(Boolean).join(" · "));
      if (v.prev_context && !P.strict_privacy) {
        add(left, "p", "ev-prev", "上轮 AI：" + v.prev_context);
      }
      add(left, "blockquote", "", P.strict_privacy ? "本报告已隐藏原话。" : v.quote);

      const right = add(item, "div", "ev-right");
      add(right, "h4", "", "系统判定与评分影响");
      add(right, "p", warnKinds.has(v.kind) ? "ev-impact warn" : "ev-impact", impactOf[v.kind] || "");
      add(right, "p", "muted", v.explanation);
      const chips = [v.model, ...(v.skills || []).slice(0, 4)].filter(Boolean);
      if (chips.length) {
        const tagBox = add(right, "div", "ev-tags");
        for (const c of chips) add(tagBox, "span", "ev-tag", c);
        if ((v.skills_total || 0) > 4) add(tagBox, "span", "ev-tag", `+${v.skills_total - 4} 项技能`);
      }
    }
    showCase(0);
  }
  renderEvidence();
  $("prevCase").onclick = () => showCase(page - 1);
  $("nextCase").onclick = () => showCase(page + 1);

  const drawers = Array.from(document.querySelectorAll(".chapter:not([hidden])"));
  function syncAll() {
    $("toggleAllBtn").textContent = drawers.every((d) => d.open) ? "收起全部" : "展开全部";
  }
  function toggleAll() {
    const expand = !drawers.every((d) => d.open);
    drawers.forEach((d) => (d.open = expand));
    syncAll();
  }
  function focusChapter(item) {
    const head = item.querySelector("summary");
    head.focus({ preventScroll: true });
    const y = head.getBoundingClientRect().top;
    if (y < 0 || y + Math.min(420, item.offsetHeight) > window.innerHeight)
      window.scrollBy({ top: y - 16, behavior: "instant" });
  }
  function toggleChapter(item) {
    const expand = !item.open;
    if (expand) drawers.forEach((d) => (d.open = false));
    item.open = expand;
    syncAll();
    focusChapter(item);
  }
  for (const drawer of drawers) {
    const head = drawer.querySelector("summary");
    head.setAttribute("aria-keyshortcuts", drawer.dataset.key);
    head.addEventListener("click", (e) => {
      e.preventDefault();
      toggleChapter(drawer);
    });
    drawer.addEventListener("toggle", syncAll);
  }
  $("toggleAllBtn").onclick = toggleAll;
  for (const list of [$("dimensions"), $("agentTbody")]) {
    list.addEventListener(
      "toggle",
      (e) => {
        if (e.target.open && !printing)
          for (const item of list.querySelectorAll("details[open]")) if (item !== e.target) item.open = false;
      },
      true,
    );
  }
  const root = document.documentElement;
  const systemTheme = matchMedia("(prefers-color-scheme: dark)");
  function syncTheme() {
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : systemTheme.matches;
    root.classList.toggle("is-dark", dark);
    $("themeBtn").setAttribute("aria-label", dark ? "切换为浅色" : "切换为深色");
  }
  function toggleTheme() {
    if (inline) return;
    root.classList.add("switching");
    root.dataset.theme = root.classList.contains("is-dark") ? "light" : "dark";
    syncTheme();
    void root.offsetWidth;
    requestAnimationFrame(() => root.classList.remove("switching"));
  }
  systemTheme.addEventListener("change", syncTheme);
  syncTheme();
  $("themeBtn").onclick = toggleTheme;
  window.addEventListener("keydown", (e) => {
    if (
      e.metaKey ||
      e.altKey ||
      e.ctrlKey ||
      e.isComposing ||
      e.repeat ||
      /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) ||
      e.target.isContentEditable
    )
      return;
    const item = drawers.find((d) => d.dataset.key === e.key);
    if (item) toggleChapter(item);
    else if (e.key.toLowerCase() === "e") toggleAll();
    else if (e.key.toLowerCase() === "t") toggleTheme();
    else return;
    e.preventDefault();
  });
  add($("meta"), "p", "", alias + " · " + dateText + " · " + period.days + " 天");
  add(
    $("meta"),
    "p",
    "",
    [P.role_profile?.name, "v" + (P.rubric_version || P.schema_version), P.generated_at]
      .filter(Boolean)
      .join(" · "),
  );
  add(
    $("meta"),
    "p",
    "",
    P.strict_privacy ? "已隐藏原话和项目名。" : "案例包含本机对话摘录，分享前请检查内容。",
  );
  add(
    $("meta"),
    "p",
    "",
    "按 1–4 查看明细，" + (P.outcomes?.length ? "5 查看成果，" : "") + "E 展开或收起全部，T 切换配色。",
  );
  let printing = null;
  $("printBtn").onclick = () => window.print();
  window.addEventListener("beforeprint", () => {
    if (printing) return;
    const sections = Array.from(document.querySelectorAll(".deck details")).filter(
      (d) => !d.closest("#drawer-4"),
    );
    printing = { sections: sections.map((d) => [d, d.open]), mode, selected };
    switchMode("personal");
    for (const d of sections) d.open = true;
    drawTimeline();
  });
  window.addEventListener("afterprint", () => {
    if (!printing) return;
    for (const [d, open] of printing.sections) d.open = open;
    switchMode(printing.mode, printing.selected);
    printing = null;
    syncAll();
  });
})();
