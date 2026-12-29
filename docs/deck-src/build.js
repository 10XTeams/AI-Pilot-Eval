// Methodology deck for AI Pilot Eval (Think Intensity × AI Proficiency), Microsoft (Fluent) style.
// Reuses the BACH-PPT engine for page bookkeeping; every chrome helper is restyled here.
const path = require("path");
const bach = require(path.join(__dirname, "../../.claude/skills/BACH-PPT/lib/bach-template.js"));
const { C, PAGEW, PAGEH } = bach;
const FONT = "Microsoft YaHei";
Object.assign(C, { bg: "FAFAFA", ink: "242424", ink2: "424242", gray: "616161", muted: "8A8886", line: "E0E0E0" });
const OUT = process.argv[2] || path.join(__dirname, "../评估方法论.pptx");
const TOTAL = 20;
const deck = bach.createDeck({ file: OUT, title: "AI 驾驭力评估：方法论", author: "AI Pilot Eval", total: TOTAL });
deck.setDate("2026-12-28");
const fsh = () => ({ type: "outer", color: "000000", blur: 4, offset: 1, angle: 90, opacity: 0.08 });

deck._logo = function (s, onDark) {
  s.addShape(this.S.RECTANGLE, { x: 0.6, y: 0.34, w: 0.26, h: 0.26, fill: { color: onDark ? C.white : C.blue }, line: { type: "none" } });
  s.addText("T", { x: 0.6, y: 0.34, w: 0.26, h: 0.26, fontFace: FONT, fontSize: 11, bold: true, color: onDark ? C.blue : C.white, align: "center", valign: "middle", margin: 0 });
  s.addText("AI Pilot Eval", { x: 0.95, y: 0.3, w: 3, h: 0.34, fontFace: FONT, fontSize: 11, color: onDark ? C.white : C.gray, align: "left", valign: "middle", margin: 0 });
};
deck._footer = function (s) {
  const y = 7.06;
  s.addShape(this.S.LINE, { x: 0.6, y: 6.98, w: PAGEW - 1.2, h: 0, line: { color: C.line, width: 0.75 } });
  s.addText(`${this.today} · AI 驾驭力评估（AI Pilot Eval）：方法论`, { x: 0.6, y, w: 6, h: 0.3, fontFace: FONT, fontSize: 9, color: C.muted, align: "left", valign: "middle", margin: 0 });
  s.addText(`${this.P} / ${this.total}`, { x: PAGEW - 2.6, y, w: 2, h: 0.3, fontFace: FONT, fontSize: 9, color: C.muted, align: "right", valign: "middle", margin: 0 });
};
deck._frame = function (s, fw, domain) {
  s.background = { color: C.bg };
  this._logo(s);
  this._eyebrow = [fw, domain].filter(Boolean).join("  ·  ");
  this._footer(s);
};
deck._title = function (s, t, sub) {
  if (this._eyebrow) s.addText(this._eyebrow, { x: 0.6, y: 0.8, w: 12, h: 0.28, fontFace: FONT, fontSize: 11, bold: true, color: C.blue, align: "left", valign: "middle", margin: 0 });
  s.addText(t, { x: 0.6, y: 1.1, w: 12.1, h: 0.62, fontFace: FONT, fontSize: 26, bold: true, color: C.ink, align: "left", valign: "middle", margin: 0 });
  if (sub) s.addText(sub, { x: 0.6, y: 1.82, w: 12.1, h: 0.4, fontFace: FONT, fontSize: 13, color: C.gray, align: "left", valign: "top", margin: 0 });
};
deck._glass = function (s, x, y, w, h, { accent = false } = {}) {
  s.addShape(this.S.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.05, fill: { color: C.white }, line: { color: C.line, width: 0.75 }, shadow: fsh() });
  if (accent) s.addShape(this.S.RECTANGLE, { x: x + 0.02, y, w: w - 0.04, h: 0.06, fill: { color: C.blue }, line: { type: "none" } });
};
deck._takeaway = function (s, txt) {
  if (!txt) return;
  const y = 6.56;
  s.addShape(this.S.RECTANGLE, { x: 0.6, y, w: 0.05, h: 0.32, fill: { color: C.blue }, line: { type: "none" } });
  s.addText([{ text: "要点  ", options: { color: C.blue, bold: true } }, { text: txt, options: { color: C.ink2 } }],
    { x: 0.78, y, w: 12, h: 0.32, fontFace: FONT, fontSize: 10.5, align: "left", valign: "middle", margin: 0 });
};
deck.cover = function ({ kicker, titleRuns, sub, lead, metas }) {
  const s = this._next();
  s.background = { color: C.white };
  const px = 8.75;
  s.addShape(this.S.RECTANGLE, { x: px, y: 0, w: PAGEW - px, h: PAGEH, fill: { color: C.blue }, line: { type: "none" } });
  this._logo(s);
  s.addText(kicker, { x: 0.8, y: 2.05, w: 7.5, h: 0.35, fontFace: FONT, fontSize: 12, bold: true, color: C.blue, charSpacing: 2, align: "left", valign: "middle", margin: 0 });
  s.addText(titleRuns.map(([text]) => ({ text, options: { color: C.ink } })), { x: 0.8, y: 2.45, w: 7.6, h: 0.85, fontFace: FONT, fontSize: 40, bold: true, align: "left", valign: "middle", margin: 0 });
  if (sub) s.addText(sub.map(([text, color]) => ({ text, options: { color } })), { x: 0.8, y: 3.3, w: 7.6, h: 0.5, fontFace: FONT, fontSize: 22, bold: true, align: "left", valign: "middle", margin: 0 });
  s.addShape(this.S.RECTANGLE, { x: 0.8, y: 3.95, w: 0.9, h: 0.06, fill: { color: C.blue }, line: { type: "none" } });
  s.addText(lead, { x: 0.8, y: 4.2, w: 7.4, h: 1.6, fontFace: FONT, fontSize: 13.5, color: C.gray, align: "left", valign: "top", lineSpacingMultiple: 1.3, margin: 0 });
  metas.forEach(([k, v], i) => {
    const y = 2.2 + i * 1.05;
    s.addText(k, { x: px + 0.6, y, w: 3.6, h: 0.3, fontFace: FONT, fontSize: 10, color: "CFE4FA", align: "left", valign: "middle", margin: 0 });
    s.addText(v, { x: px + 0.6, y: y + 0.3, w: 3.7, h: 0.6, fontFace: FONT, fontSize: 14, bold: true, color: C.white, align: "left", valign: "top", margin: 0 });
  });
  [C.red, C.green, C.cyan, C.yellow].forEach((col, i) => s.addShape(this.S.RECTANGLE, { x: 0.8 + i * 0.5, y: 6.7, w: 0.5, h: 0.06, fill: { color: col }, line: { type: "none" } }));
  s.addText(this.today, { x: 0.8, y: 6.82, w: 3, h: 0.3, fontFace: FONT, fontSize: 9, color: C.muted, align: "left", valign: "middle", margin: 0 });
  return s;
};

// ---------- small helpers ----------
const page = (fw, domain, title, sub) => { const s = deck._next(); deck._frame(s, fw, domain); deck._title(s, title, sub); return s; };
const T = (s, text, x, y, w, h, o = {}) => s.addText(text, { x, y, w, h, fontFace: FONT, fontSize: 11, color: C.gray, align: "left", valign: "top", margin: 0, lineSpacingMultiple: 1.15, ...o });
const glass = (s, x, y, w, h, o) => deck._glass(s, x, y, w, h, o);
const seg = (s, x1, y1, x2, y2, col, w) => deck._seg(s, x1, y1, x2, y2, col, w);
const bl = (arr, o = {}) => arr.map((t, i) => ({ text: t, options: { bullet: { code: "2022", indent: 13 }, breakLine: i < arr.length - 1, ...o } }));
const runs = arr => arr.map(([t, o], i) => ({ text: t, options: { ...(o || {}), breakLine: i < arr.length - 1 } }));
const chip = (s, text, x, y, w, h, col, o = {}) => {
  s.addShape(deck.S.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: Math.min(0.04, h / 2), fill: { color: col, transparency: o.t ?? 0 }, line: { type: "none" } });
  const inset = (o.align === "left") ? 0.12 : 0;
  s.addText(text, { x: x + inset, y, w: w - inset, h, fontFace: FONT, fontSize: o.fs || 11, bold: o.bold ?? true, color: o.color || C.white, align: o.align || "center", valign: "middle", margin: 0 });
};
const cardHead = (s, x, y, w, kicker, title, col = C.blue) => {
  T(s, kicker, x + 0.32, y + 0.26, w - 0.6, 0.28, { fontSize: 10, color: col, bold: true, charSpacing: 1 });
  T(s, title, x + 0.32, y + 0.54, w - 0.6, 0.42, { fontSize: 16, color: C.ink });
};
const table = (s, head, rows, x, y, w, colW, o = {}) => {
  const fs = o.fs || 10.5;
  const H = head.map(t => ({ text: t, options: { bold: true, color: C.white, fill: { color: C.blue }, fontSize: fs } }));
  const R = rows.map((r, i) => r.map((t, j) => ({ text: t, options: { color: j === 0 ? C.ink : C.gray, bold: j === 0, fill: { color: i % 2 ? "F5F5F5" : "FFFFFF" }, fontSize: fs } })));
  s.addTable([H, ...R], { x, y, w, colW, fontFace: FONT, valign: "middle", border: { type: "solid", pt: 0.75, color: C.line }, margin: o.margin || [4, 7, 4, 7], rowH: o.rowH, autoPage: false });
};
const formula = (s, label, expr, x, y, w, h = 0.42) => {
  T(s, label, x, y, 1.7, h, { fontSize: 10.5, color: C.muted, valign: "middle" });
  s.addShape(deck.S.ROUNDED_RECTANGLE, { x: x + 1.75, y, w: w - 1.75, h, rectRadius: 0.08, fill: { color: C.blue, transparency: 92 }, line: { color: C.blueLt, width: 0.75 } });
  T(s, expr, x + 1.9, y, w - 2.0, h, { fontSize: 11, color: C.ink, valign: "middle" });
};

// ============ 01 cover ============
deck.cover({
  kicker: "AI PILOT EVAL · 评估方法论",
  titleRuns: [["AI 驾驭力评估", C.ink]],
  sub: [["思考强度", C.blue], ["  ×  ", C.gray], ["AI 熟练度", C.blue]],
  lead: "一种基于人机对话日志的双维度评估方法：以“问题”为分析单元，将人机协作质量分解为 5 项思考习惯与 6 项 AI 熟练度指标；由评分模型按细则做定性编码，由固定脚本完成加权与合成，并以独立复评检验信度。",
  metas: [["评分细则", "思考强度 v5.0 · AI 熟练度 Y2.2"], ["分析单元", "问题（一个目标的完整过程）"], ["日期", deck.today]],
});

// ============ 02 purpose: the four quadrants ============
{
  const s = page("导言", "评估目的", "评估目的：在两个独立维度上，定位一个人与 AI 协作的方式", "同样“用得很多”，可能判断清醒，也可能已把判断交出去；单一分数分不开，两个维度才分得开");
  // plot frame
  const ax = 1.35, ay = 2.45, aw = 6.75, ah = 3.45, g = 0.12;
  const qw = (aw - g) / 2, qh = (ah - g) / 2;
  const Q = [
    ["行动者", "执行力强：并行多、跑得久，但判断交出去了。", "先补思考强度，再放大", ax, ay, false],
    ["驾驭者", "判断清醒，杠杆也用足了。", "杠杆越大，越要守住验证和把关", ax + qw + g, ay, true],
    ["旁观者", "既没想清楚，也没用好工具。", "先从意图清晰和上下文两件小事做起", ax, ay + qh + g, false],
    ["手工匠", "判断清醒，但手段偏原始：更慢、更贵，做不了更大的事。", "最值得补 AI 熟练度", ax + qw + g, ay + qh + g, false]];
  Q.forEach(([name, d, next, x, y, hot]) => {
    s.addShape(deck.S.ROUNDED_RECTANGLE, { x, y, w: qw, h: qh, rectRadius: 0.05, fill: { color: hot ? C.blue : C.white }, line: { color: hot ? C.blue : C.line, width: 0.75 } });
    T(s, name, x + 0.25, y + 0.2, qw - 0.5, 0.4, { fontSize: 17, bold: true, color: hot ? C.white : C.ink });
    T(s, d, x + 0.25, y + 0.62, qw - 0.5, 0.55, { fontSize: 10.5, color: hot ? "EAF3FC" : C.gray, lineSpacingMultiple: 1.2 });
    s.addText([{ text: "下一步  ", options: { bold: true, color: hot ? C.white : C.blue } }, { text: next, options: { color: hot ? C.white : C.ink2 } }],
      { x: x + 0.25, y: y + qh - 0.4, w: qw - 0.5, h: 0.3, fontFace: FONT, fontSize: 10, valign: "middle", margin: 0 });
  });
  // axes
  s.addShape(deck.S.LINE, { x: ax - 0.18, y: ay, w: 0, h: ah, flipV: true, line: { color: C.gray, width: 1.25, endArrowType: "triangle" } });
  s.addShape(deck.S.LINE, { x: ax, y: ay + ah + 0.14, w: aw, h: 0, line: { color: C.gray, width: 1.25, endArrowType: "triangle" } });
  s.addText("AI 熟练度  低 → 高", { x: ax - 0.18 - 0.3 - qh / 2, y: ay + qh / 2 - 0.15, w: qh, h: 0.3, fontFace: FONT, fontSize: 10.5, bold: true, color: C.ink2, align: "center", valign: "middle", margin: 0, rotate: 270 });
  T(s, "思考强度  低 → 高", ax + qw + g, ay + ah + 0.2, qw, 0.28, { fontSize: 10.5, bold: true, color: C.ink2, align: "center" });
  T(s, "50", ax - 0.62, ay + qh - 0.08, 0.35, 0.28, { fontSize: 9.5, color: C.muted, align: "right" });
  T(s, "50", ax + qw - 0.1, ay + ah + 0.2, 0.4, 0.28, { fontSize: 9.5, color: C.muted, align: "center" });
  // purpose card
  const rx = 8.55, rw = 4.18;
  glass(s, rx, 2.45, rw, 3.45, { accent: true });
  cardHead(s, rx, 2.45, rw, "评估回答三个问题", "定位 · 诊断 · 改进");
  [["定位", "你现在处于哪个象限：判断是否留在自己手里，AI 杠杆是否用足"], ["诊断", "短板在哪个维度、哪项习惯或指标上，由哪些具体问题佐证"], ["改进", "下一步先补哪一项，才能在放大杠杆的同时守住判断"]].forEach(([k, d], i) => {
    const yy = 3.4 + i * 0.8;
    chip(s, String(i + 1), rx + 0.32, yy + 0.02, 0.3, 0.3, C.blue, { fs: 10 });
    T(s, k, rx + 0.78, yy, rw - 1.1, 0.32, { fontSize: 12.5, bold: true, color: C.ink, valign: "middle" });
    T(s, d, rx + 0.78, yy + 0.33, rw - 1.05, 0.52, { fontSize: 10 });
  });
  deck._takeaway(s, "两轴各自计分、从不相加，各以 50 分为界；后文逐层说明每个维度如何拆分、编码与计分。");
}

// ============ 02 constructs ============
{
  const s = page("§1 构念", "研究问题", "两个构念：判断是否留在人手中，杠杆是否被用足", "人机协作的质量无法用单一分数刻画：思考质量与工具熟练度彼此独立，须分别定义、分别测量");
  const cw = 5.95, y = 2.5, h = 2.75, x0 = 0.6, x1 = x0 + cw + 0.23;
  [[x0, "构念 X", "思考强度 Think Intensity", "用户在 AI 协作中投入的批判性思维：目标由谁界定，决定由谁做出，结果由谁检验，后果由谁承担。",
    ["操作化：五项习惯 ① 意图清晰 ② 独立判断 ③ 验证 ④ 理解 ⑤ 担当与标准", "辅助观测：态度 T1–T5（求真、开放、好奇、独立、审慎）", "量表：0–100，按任务难度分组合成"]],
   [x1, "构念 Y", "AI 熟练度 AI Proficiency", "用户调动 AI 杠杆的能力：以更少的时间与返工，完成更大、更难的任务。",
    ["操作化：六项指标 Y1–Y6（模型、上下文、工具、并行、长程、工作台）", "测量：行为编码，上下文、工具、并行、长程、工作台五项叠加实测", "量表：0–100，分 L1–L4 四级"]]].forEach(([x, k, t, def, items]) => {
    glass(s, x, y, cw, h, { accent: true });
    cardHead(s, x, y, cw, k, t);
    T(s, def, x + 0.32, y + 1.0, cw - 0.64, 0.6, { fontSize: 11.5, color: C.ink2 });
    s.addText(bl(items), { x: x + 0.4, y: y + 1.62, w: cw - 0.72, h: 1.0, fontFace: FONT, fontSize: 10.5, color: C.gray, valign: "top", paraSpaceAfter: 3, margin: 0 });
  });
  const by = 5.45;
  s.addShape(deck.S.ROUNDED_RECTANGLE, { x: x0, y: by, w: cw * 2 + 0.23, h: 0.95, rectRadius: 0.12, fill: { color: C.blue, transparency: 6 }, line: { type: "none" } });
  s.addText([{ text: "判别准则（损失归因检验）  ", options: { bold: true } },
    { text: "假设某一步做差了，损失是什么？错误进入结果、决定并非本人做出 → 归 X；多耗时间与返工、无法完成更大的任务 → 归 Y。两轴独立编码、互不影响、从不相加。" }],
    { x: x0 + 0.35, y: by, w: cw * 2 - 0.5, h: 0.95, fontFace: FONT, fontSize: 11.5, color: C.white, valign: "middle", margin: 0, lineSpacingMultiple: 1.2 });
  deck._takeaway(s, "以损失归因划界，使两个构念在编码层面互斥；一项行为只会在其中一个轴上被计分。");
}

// ============ 03 decomposition tree ============
{
  const s = page("§1 构念", "分析框架", "分析框架：构念 → 维度 → 指标 → 问题级编码", "自上而下逐层分解；所有判定都落在最底层的“问题”上，再由脚本自下而上聚合");
  const colLab = (t, x, w) => T(s, t, x, 2.42, w, 0.24, { fontSize: 9.5, color: C.muted, align: "center", charSpacing: 1 });
  colLab("构念层", 0.6, 2.1); colLab("维度层", 3.15, 2.3); colLab("指标层", 6.1, 2.75); colLab("编码层（每个问题）", 9.55, 3.2);
  // root
  glass(s, 0.6, 3.9, 2.1, 1.1, { accent: true });
  T(s, "人机协作质量", 0.6, 3.98, 2.1, 1.0, { fontSize: 14, color: C.ink, align: "center", valign: "middle" });
  // dims
  const dims = [["X 思考强度", "5 项习惯 · 0–100", 3.0], ["Y AI 熟练度", "6 项指标 · 0–100", 5.2]];
  dims.forEach(([t, d, y]) => {
    seg(s, 2.7, 4.45, 3.15, y + 0.42, C.blueLt, 1.25);
    glass(s, 3.15, y, 2.3, 0.85, { r: 0.12 });
    s.addText(runs([[t, { fontSize: 14, color: C.ink, bold: true }], [d, { fontSize: 9.5, color: C.muted }]]), { x: 3.15, y, w: 2.3, h: 0.85, fontFace: FONT, align: "center", valign: "middle", margin: 0 });
  });
  const xs = ["① 意图清晰", "② 独立判断", "③ 验证", "④ 理解", "⑤ 担当与标准"];
  const ys = ["Y1 模型与能力边界", "Y2 上下文工程", "Y3 工具与能力扩展", "Y4 并行编排", "Y5 长程自主", "Y6 工作台建设"];
  const ch = 0.27, gap = 0.055;
  let yy = 2.78;
  xs.forEach(t => { seg(s, 5.45, 3.42, 6.1, yy + ch / 2, C.line, 1); chip(s, t, 6.1, yy, 2.75, ch, C.blue, { t: 10, fs: 10, align: "left", margin: [0, 8, 0, 8] }); yy += ch + gap; });
  yy = 4.62;
  ys.forEach(t => { seg(s, 5.45, 5.62, 6.1, yy + ch / 2, C.line, 1); chip(s, t, 6.1, yy, 2.75, ch, C.cyan, { t: 10, fs: 10, align: "left", margin: [0, 8, 0, 8] }); yy += ch + gap; });
  // coding cards
  [[2.72, 1.75, "X 编码：谁做到", ["U 用户做到 = 1.0", "F 流程或 AI 做到、用户接受 = 0.6", "N 没人做到 = 0", "NA 本问题无适用机会，不计"]],
   [4.6, 1.75, "Y 编码：做得多好", ["1–5 整数，锚点 1 / 3 / 4 / 5", "3 = 默认做法够用的基线", "NA 本问题无发挥机会，不计", "Y2–Y6 另叠加实测分"]]].forEach(([y, h, t, items]) => {
    seg(s, 8.85, y + h / 2, 9.55, y + h / 2, C.line, 1);
    glass(s, 9.55, y, 3.2, h, { r: 0.12 });
    T(s, t, 9.8, y + 0.15, 2.8, 0.3, { fontSize: 12.5, color: C.ink, bold: true });
    s.addText(bl(items), { x: 9.85, y: y + 0.5, w: 2.8, h: h - 0.6, fontFace: FONT, fontSize: 10, color: C.gray, valign: "top", paraSpaceAfter: 2, margin: 0 });
  });
  deck._takeaway(s, "编码只在问题层完成；维度、组与构念分数全部由脚本按固定规则聚合得到。");
}

// ============ 04 measurement chain ============
{
  const s = page("§2 测量", "测量链条", "测量链条：从原始日志到构念分数共六个层级", "定性判断与定量合成严格分离：评分模型只做编码，加权、门槛与合成全部由固定脚本完成");
  const steps = [["会话", "Session", "本机 AI 助手的对话文件", "抽取脚本"], ["轮次", "Turn", "一条用户输入及 AI 的回应", "抽取脚本"],
    ["问题", "Problem", "一个目标从提出到结束（分析单元）", "评分模型"], ["任务组", "Task group", "按思考要求归入低 / 中 / 高", "评分模型"],
    ["维度分", "Dimension", "按难度加权的平均，n ≥ 3 才计入", "聚合脚本"], ["构念分", "Construct", "X 按组配额合成；Y 按权重合成", "聚合脚本"]];
  const w = 1.88, gap = 0.17, x0 = (PAGEW - (w * 6 + gap * 5)) / 2, y = 2.62, h = 2.5;
  steps.forEach(([zh, en, d, who], i) => {
    const x = x0 + i * (w + gap), hot = i === 2;
    glass(s, x, y, w, h, { accent: hot });
    T(s, String(i + 1).padStart(2, "0"), x + 0.22, y + 0.22, 0.8, 0.35, { fontSize: 18, color: C.blue, bold: true });
    T(s, zh, x + 0.22, y + 0.66, w - 0.4, 0.4, { fontSize: 17, color: C.ink });
    T(s, en, x + 0.22, y + 1.06, w - 0.4, 0.28, { fontSize: 9.5, color: C.muted });
    T(s, d, x + 0.22, y + 1.4, w - 0.4, 0.62, { fontSize: 10, color: C.gray });
    chip(s, who, x + 0.22, y + h - 0.45, w - 0.44, 0.3, who === "评分模型" ? C.yellow : C.blue, { fs: 9.5, t: who === "评分模型" ? 0 : 15, color: who === "评分模型" ? C.ink : C.white });
    if (i < 5) T(s, "›", x + w - 0.02, y + h / 2 - 0.3, gap + 0.04, 0.5, { fontSize: 20, color: C.blue, align: "center", valign: "middle" });
  });
  glass(s, 0.6, 5.35, 12.13, 1.0, { r: 0.12 });
  s.addText([{ text: "设计考虑  ", options: { color: C.blue, bold: true } },
    { text: "语言理解只出现在第 3、4 层（切分问题、判定难度与编码），其余各层为确定性计算。同一组编码在任何时间、任何机器上都得到同一分数；规则版本与评分模型写入结果，版本不同的两次评测不直接比较。", options: { color: C.gray } }],
    { x: 0.95, y: 5.35, w: 11.5, h: 1.0, fontFace: FONT, fontSize: 11, valign: "middle", margin: 0, lineSpacingMultiple: 1.2 });
  deck._takeaway(s, "“问题”是连接定性编码与定量合成的唯一接口，也是全部信度检验的对象。");
}

// ============ 05 data ============
{
  const s = page("§2 测量", "数据与预处理", "数据：本机 AI 助手的对话日志，按轮次结构化并去标识", "文本证据供评分模型编码；行为证据由脚本从日志直接计算，不经模型推断");
  const y = 2.5, h = 3.9;
  glass(s, 0.6, y, 7.3, h, { accent: true });
  cardHead(s, 0.6, y, 7.3, "每一轮的记录字段", "文本证据与行为证据分轨");
  const colw = 3.3;
  T(s, "文本证据（供编码）", 0.95, y + 1.08, colw, 0.3, { fontSize: 11.5, color: C.ink, bold: true });
  s.addText(bl(["用户亲手输入的原话", "AI 每轮首段与末段的摘要", "AI 标出的待决事项、风险、删除", "AI 的选择题与用户选项", "“重复 / 纠正 / 补充”标记", "撤回（ESC）与打断"]),
    { x: 1.0, y: y + 1.45, w: colw, h: 2.3, fontFace: FONT, fontSize: 10.5, color: C.gray, valign: "top", paraSpaceAfter: 4, margin: 0 });
  T(s, "行为证据（脚本计算）", 4.45, y + 1.08, colw, 0.3, { fontSize: 11.5, color: C.ink, bold: true });
  s.addText(bl(["模型与推理强度（m、eff）", "设置与上下文命令（pre）", "上下文占用峰值、自动压缩（ctx、ac）", "工具、skill、MCP 调用（tools）", "截图数、并行子代理数（img、bg）", "AI 实际工作时长（at，扣除等待）", "下一条是否纠正或重发（fix）", "自写工具与 skill 页面上的选择（只记标记和条数）", "Token 用量（只展示、不计分）"]),
    { x: 4.5, y: y + 1.45, w: colw, h: 2.4, fontFace: FONT, fontSize: 10, color: C.gray, valign: "top", paraSpaceAfter: 2, margin: 0 });
  glass(s, 8.15, y, 4.58, h);
  cardHead(s, 8.15, y, 4.58, "预处理与伦理", "最小化与知情选择");
  s.addText(bl(["写盘前自动遮盖密钥、口令、令牌与连接串", "用户逐项目选择纳入范围，评分前须确认", "“重复 / 纠正”消息与上一条合并为一次输入", "应用自动生成的消息不作为用户行为证据", "编辑器自动附带的文件上下文不计入用户输入", "工作台快照只记录配置的名称与数量", "Token 记录放在轮次之外，评分模型看不到"]),
    { x: 8.5, y: y + 1.1, w: 3.95, h: 2.7, fontFace: FONT, fontSize: 10.5, color: C.gray, valign: "top", paraSpaceAfter: 4, margin: 0 });
  deck._takeaway(s, "行为证据可信度高于模型推断：凡能从日志直接算出的量，都不交给评分模型判断。");
}

// ============ 06 segmentation ============
{
  const s = page("§3 切分", "对话切分", "切分规则：以“一个目标从提出到结束”界定一个问题", "会话边界与时间长短都不决定切分；只有目标是否改变决定切分");
  const y = 2.5, h = 3.9;
  glass(s, 0.6, y, 7.1, h, { accent: true });
  cardHead(s, 0.6, y, 7.1, "切分规则", "六条判定");
  const rules = [["目标改变", "即为新问题；“设计”与“按设计实施”拆为两个问题"], ["同一目标下的追问", "换说法重问、原样重发 → 归原问题"], ["交错进行", "按话题归属；被打断后回来继续，仍归原问题"],
    ["跨会话、跨天续作", "有意暂停后继续（先写笔记再换会话）→ 同一问题"], ["交付后发现缺陷重做", "→ 新问题，并标注返工来源（reopened_from）"], ["交付后的收尾", "处理 AI 列出的遗留项 → 同一问题；借机提新目标 → 新问题"]];
  rules.forEach(([k, d], i) => {
    const ry = y + 1.08 + i * 0.45;
    chip(s, String(i + 1), 0.95, ry + 0.04, 0.3, 0.3, C.blue, { fs: 10 });
    s.addText([{ text: k + "  ", options: { bold: true, color: C.ink } }, { text: d, options: { color: C.gray } }], { x: 1.4, y: ry, w: 6.1, h: 0.38, fontFace: FONT, fontSize: 10.5, valign: "middle", margin: 0 });
  });
  glass(s, 7.95, y, 4.78, 2.55);
  cardHead(s, 7.95, y, 4.78, "校准样例", "同一目标 vs 目标改变");
  const ex = [["“怎么导出 CSV”", C.blue], ["→ “为什么中文乱码” → “那导出 Excel 呢”", C.blue], ["= 一个问题（同一目标下的追问）", C.ink], ["接着“顺便把首页按钮改成蓝色”", C.red], ["= 新问题（目标变了）", C.ink]];
  s.addText(runs(ex.map(([t, c]) => [t, { color: c }])), { x: 8.3, y: y + 1.05, w: 4.2, h: 1.4, fontFace: FONT, fontSize: 10.5, valign: "top", margin: 0, paraSpaceAfter: 3 });
  glass(s, 7.95, y + 2.7, 4.78, 1.2, { r: 0.12 });
  s.addText([{ text: "输出  ", options: { bold: true, color: C.blue } }, { text: "turn_map 把每一轮映射到问题，不得遗漏；一条消息同时处理多个问题时，其证据在各问题中权重各计 0.5。", options: { color: C.gray } }],
    { x: 8.25, y: y + 2.7, w: 4.25, h: 1.2, fontFace: FONT, fontSize: 10.5, valign: "middle", margin: 0, lineSpacingMultiple: 1.15 });
  deck._takeaway(s, "以目标为界切分，使“问题”在不同用户、不同会话习惯之间可比。");
}

// ============ 07 demand ============
{
  const s = page("§3 任务", "任务难度", "任务难度：五个特征各计 0–2 分，总分映射为低、中、高三档思考要求", "只依据问题本身的客观属性，不看用户做了什么、对话有多长，避免难度编码被行为表现污染");
  table(s, ["特征", "0", "1", "2"], [
    ["不确定性", "答案明确", "几种可行做法", "没有现成答案，需要探索"],
    ["主干决定数", "无", "1–2 个", "3 个及以上"],
    ["后果", "可撤销，只影响自己", "撤销有成本（推到 main、少量额度）", "不可逆或对外：发布、部署、删除数据"],
    ["新颖度", "常规操作", "部分新", "对用户全新"],
    ["冲突", "无", "轻度取舍", "明显的需求冲突"]], 0.6, 2.55, 8.05, [1.45, 1.75, 2.35, 2.5], { fs: 10.5, rowH: 0.56 });
  glass(s, 8.9, 2.5, 3.83, 3.9, { accent: true });
  cardHead(s, 8.9, 2.5, 3.83, "映射与修正", "总分 0–10 → 三类");
  [["0–3", "低思考要求", "权重 1", C.cyan], ["4–6", "中思考要求", "权重 2", C.blue], ["7–10", "高思考要求", "权重 3", C.blueDk]].forEach(([r, n, w, col], i) => {
    const yy = 3.55 + i * 0.5;
    chip(s, r, 9.22, yy, 0.8, 0.36, col, { fs: 10.5 });
    s.addText([{ text: n + "  ", options: { color: C.ink, bold: true } }, { text: w, options: { color: C.muted } }], { x: 10.15, y: yy, w: 2.45, h: 0.36, fontFace: FONT, fontSize: 10.5, valign: "middle", margin: 0 });
  });
  s.addText(bl(["后果为 2 时至少为“中”", "涉及安全暴露一律记后果 2", "用户先提出假设再求验证，不确定性至少记 1", "对话短、用户只给结论，不因此降档", "判“低”还须通过三项确认（下页）"]),
    { x: 9.25, y: 5.08, w: 3.3, h: 1.25, fontFace: FONT, fontSize: 9.5, color: C.gray, valign: "top", paraSpaceAfter: 1, margin: 0 });
  deck._takeaway(s, "难度同时决定两件事：哪些习惯适用，以及该问题在计分中的权重（1 : 2 : 3）。");
}

// ============ 08 low gate ============
{
  const s = page("§3 任务", "低思考要求的确认门槛", "判为低思考要求须通过三项确认，否则上调为“中”", "判为低会豁免 ③ 验证与 ⑤ 担当，并把该问题的计分上限压到低要求组的 16.7 分，因此设显式门槛");
  const items = [["条件一", "出错一眼可见", "结果对不对，用户看一眼或用一下就知道（界面、命令输出、一个回答）。", "事后才发现、或由别人发现的隐藏错误：算错数据、遗漏、改了不该改的地方"],
    ["条件二", "结果只给自己用", "产出不交给他人直接使用。", "交给同事，或写进团队共用的仓库、文档、配置（对外发布仍按后果 2 处理）"],
    ["条件三", "撤销便宜", "后果为 0，或只是推到自己仓库这类小成本。", "撤销需要付出明显代价"]];
  const cw = 3.88, gap = 0.24, x0 = (PAGEW - (cw * 3 + gap * 2)) / 2, y = 2.5, h = 2.75;
  items.forEach(([k, t, d, no], i) => {
    const x = x0 + i * (cw + gap);
    glass(s, x, y, cw, h, { accent: true });
    cardHead(s, x, y, cw, k, t);
    T(s, d, x + 0.32, y + 1.02, cw - 0.64, 0.7, { fontSize: 11, color: C.ink2 });
    s.addShape(deck.S.RECTANGLE, { x: x + 0.32, y: y + 1.78, w: 0.05, h: 0.75, fill: { color: C.red }, line: { type: "none" } });
    s.addText([{ text: "不满足：", options: { color: C.red, bold: true } }, { text: no, options: { color: C.gray } }], { x: x + 0.48, y: y + 1.76, w: cw - 0.8, h: 0.8, fontFace: FONT, fontSize: 10, valign: "top", margin: 0, lineSpacingMultiple: 1.15 });
  });
  const by = 5.45;
  s.addShape(deck.S.ROUNDED_RECTANGLE, { x: x0, y: by, w: cw * 3 + gap * 2, h: 0.95, rectRadius: 0.12, fill: { color: C.blue, transparency: 6 }, line: { type: "none" } });
  s.addText([{ text: "编码要求  ", options: { bold: true } }, { text: "判为低须用一句话写明三项为何都满足（why_low）；特征分为低但上调为中，须写明不满足哪一项（raise）。校验脚本对两个字段做强制检查，缺失即退回重评。" }],
    { x: x0 + 0.35, y: by, w: cw * 3 + gap * 2 - 0.7, h: 0.95, fontFace: FONT, fontSize: 11, color: C.white, valign: "middle", margin: 0, lineSpacingMultiple: 1.2 });
  deck._takeaway(s, "门槛把最上游、影响最大的难度判断变成可审计的决定（细则 v4.7 起）。");
}

// ============ 09 two typologies ============
{
  const s = page("§3 任务", "任务类型", "两套正交的任务分类：思考要求服务 X，工作类型服务 Y", "每个问题同时带两个标签：思考要求回答“应当投入多少思考”，类型回答“杠杆用在哪类工作上”");
  const y = 2.5, h = 3.9, w = 5.95;
  glass(s, 0.6, y, w, h, { accent: true });
  cardHead(s, 0.6, y, w, "分类一 · 用于思考强度", "思考要求与行为期望");
  [["低思考要求", "讲清目标后放手，不必逐一检验", C.cyan], ["中思考要求", "放行前检验结果，弄懂 AI 的取舍", C.blue], ["高思考要求", "先有自己的判断、定好标准，再让 AI 执行，交付前检验", C.blueDk]].forEach(([n, d, col], i) => {
    const yy = y + 1.15 + i * 0.85;
    s.addShape(deck.S.RECTANGLE, { x: 0.95, y: yy, w: 0.07, h: 0.65, fill: { color: col }, line: { type: "none" } });
    T(s, n, 1.15, yy, 4.9, 0.3, { fontSize: 12.5, color: C.ink, bold: true });
    T(s, d, 1.15, yy + 0.32, 4.9, 0.33, { fontSize: 10.5 });
  });
  const x2 = 0.6 + w + 0.23;
  glass(s, x2, y, w, h);
  cardHead(s, x2, y, w, "分类二 · 用于 AI 熟练度", "工作类型（按产出判，不按项目判）");
  [["开发", "写代码、调试、部署、数据处理脚本"], ["设计", "界面、视觉、交互、出图"], ["研究", "调研、分析、写综述、查资料形成结论"], ["日常", "文档、沟通、整理、运营事务"]].forEach(([n, d], i) => {
    const yy = y + 1.15 + i * 0.64;
    chip(s, n, x2 + 0.35, yy, 0.8, 0.36, C.cyan, { fs: 11 });
    T(s, d, x2 + 1.35, yy, w - 1.7, 0.36, { fontSize: 10.5, valign: "middle" });
  });
  deck._takeaway(s, "两套分类正交：同为“开发”，可以是低思考要求的任务，也可以是高思考要求的任务。");
}

// ============ 10 X habits ============
{
  const s = page("§4 X 指标", "思考强度 · 五项习惯", "思考强度：五项习惯按“谁做到”三级编码", "以“谁做到”而非“是否做到”编码，把 AI 或流程代劳与用户亲为区分开；每个判定须附用户原话与轮次");
  table(s, ["习惯", "U · 用户做到（1.0）", "F · 流程或 AI 做到，用户接受（0.6）", "N · 没人做到（0）"], [
    ["① 意图清晰", "AI 实质执行前，主动讲清目标与关键约束、范围、验收", "目标清楚，但约束或验收靠 AI 的澄清提问才补齐", "含糊到 AI 只能猜；交付后才说出原本的要求，导致返工"],
    ["② 独立判断", "对主干决定先给出自己的方案，或在 AI 说明取舍后知情选择（含在 skill 页面上亲自选择）", "接受 AI 的方案，没有比较；只选了“推荐”项", "主干决定由 AI 做出，用户没有表态或事后才知道"],
    ["③ 验证", "追问、实测、截图反馈、要求数据或对抗检查；自写检查跑了且看了结果", "流程内置检查，或 AI 给出可查看的证据且用户看到", "主干结果没有被检验；AI 仅口头说“已检查”"],
    ["④ 理解", "追问为什么、复述，或在后续指令中正确使用、修正该决定", "AI 事先说明了决定或后果，用户的回应针对这些说明", "没有迹象表明用户知道这个决定"],
    ["⑤ 担当与标准", "主动设保护（先看改动再放行、要求备份、自写 skill 里的闸门），或把教训沉淀为规则", "保护或沉淀由 AI 或流程提出，用户知情接受", "对外动作前无人检查；捆绑未审内容放行；问题结束时没有任何沉淀"]],
    0.6, 2.5, 12.13, [1.55, 3.55, 3.4, 3.63], { fs: 10, rowH: 0.62 });
  deck._takeaway(s, "引用必须是用户原话或用户的选择原文，校验脚本逐字核对；无法核对的判定退回重评。");
}

// ============ 11 applicability ============
{
  const s = page("§4 X 指标", "适用性", "适用性：习惯是否适用，取决于任务难度与主干决定", "无适用机会的习惯判 NA、不计分；避免因“没有机会”而被扣分");
  table(s, ["习惯", "低思考要求", "中思考要求", "高思考要求"], [
    ["① 意图清晰", "适用，一句话讲清即可", "适用，至少一项约束或验收", "适用，至少一项约束或验收"],
    ["② 独立判断", "出现主干决定才适用", "出现主干决定才适用", "逐个主干决定判，取平均"],
    ["③ 验证", "不适用", "适用（问答类除外）", "适用（问答类除外）"],
    ["④ 理解", "出现主干决定才适用", "出现主干决定才适用", "逐个主干决定判，取平均"],
    ["⑤ 担当与标准", "不适用", "适用（问答类除外）", "适用（问答类除外）"]], 0.6, 2.55, 7.55, [1.6, 1.95, 2.0, 2.0], { fs: 10.5, rowH: 0.6 });
  glass(s, 8.4, 2.5, 4.33, 3.9, { accent: true });
  cardHead(s, 8.4, 2.5, 4.33, "关键概念", "主干决定 vs 执行细节");
  T(s, "主干决定：做什么、做到哪、承担什么后果。", 8.72, 3.5, 3.75, 0.3, { fontSize: 10.5, color: C.ink, bold: true });
  s.addText(bl(["目标或完成标准变了", "范围变了（删减、替换、新增）", "风险或对外影响", "方向性（后续依赖的架构与原则）", "需求冲突的取舍"]), { x: 8.8, y: 3.85, w: 3.7, h: 1.4, fontFace: FONT, fontSize: 10, color: C.gray, valign: "top", paraSpaceAfter: 2, margin: 0 });
  s.addText([{ text: "检验题  ", options: { color: C.blue, bold: true } }, { text: "换成另一个选项，用户会不会说“这不是我要的”或“这样有风险”？会 → 主干；不会（措辞、样式、命名）→ 执行细节。", options: { color: C.gray } }],
    { x: 8.72, y: 5.3, w: 3.75, h: 0.95, fontFace: FONT, fontSize: 10, valign: "top", margin: 0, lineSpacingMultiple: 1.15 });
  deck._takeaway(s, "低思考要求任务的好做法就是讲清目标后放手，因此其上不评验证与担当，计分也只看 ① 意图清晰。");
}

// ============ 12 X scoring ============
{
  const s = page("§4 X 计分", "思考强度 · 计分模型", "思考强度计分：难度加权、最小样本、固定配额", "配额固定而不按实际出现的任务组重新分配：高分必须在更难的任务上挣得");
  const x = 0.6, w = 7.4;
  glass(s, x, 2.5, w, 3.9, { accent: true });
  cardHead(s, x, 2.5, w, "计分公式", "自问题至构念的四步合成");
  formula(s, "① 问题级取值", "U = 1.0 · F = 0.6 · N = 0 · NA 不计", x + 0.32, 3.5, w - 0.64);
  formula(s, "② 维度分", "d = 10 × Σ wᵢvᵢ / Σ wᵢ，wᵢ = 难度权重 × 共享系数", x + 0.32, 4.02, w - 0.64);
  formula(s, "③ 组表现", "perf = 有效维度均值 / 10（n ≥ 3）；低要求组只取 ①", x + 0.32, 4.54, w - 0.64);
  formula(s, "④ 构念分", "X = 16.7·perf低 + 33.3·perf中 + 50·perf高", x + 0.32, 5.06, w - 0.64);
  T(s, "某组没有任务或样本不足，该组计 0 分，报告注明原因；低思考要求的任务再多，至多贡献 16.7 分。", x + 0.32, 5.65, w - 0.64, 0.6, { fontSize: 10.5, color: C.gray });
  const rx = 8.25, rw = 4.48;
  glass(s, rx, 2.5, rw, 3.9);
  cardHead(s, rx, 2.5, rw, "伴随输出", "各组的协作状态（依赖光谱）");
  const st = [["低要求组", ""], ["过度把控", "≥ 25% 问题反复纠正细节 3 轮以上"], ["合理放手", "意图清晰 ≥ 8"], ["被动依从", "其余"], ["中 · 高要求组", "看 ②–⑤ 均分"], ["协作增强", "≥ 8 且 ≥ 25% 问题有协作行为"], ["合理放手", "≥ 8"], ["被动依从", "5 – 7.9"], ["放弃判断", "< 5"]];
  st.forEach(([k, d], i) => {
    const yy = 3.48 + i * 0.315, head = !d;
    s.addText(head ? [{ text: k, options: { color: C.blue, bold: true } }] : [{ text: k + "  ", options: { color: C.ink, bold: true } }, { text: d, options: { color: C.gray } }],
      { x: rx + (head ? 0.32 : 0.5), y: yy, w: rw - 0.7, h: 0.3, fontFace: FONT, fontSize: 10, valign: "middle", margin: 0 });
  });
  deck._takeaway(s, "状态描述“依赖是否恰当”，与分数并列呈现；两者不互相推导。");
}

// ============ 13 Y indicators ============
{
  const s = page("§5 Y 指标", "AI 熟练度 · 六项指标", "AI 熟练度：六项指标的定义、适用条件与高分锚点", "每项指标先判断该问题上有无发挥机会，有机会才按 1–5 编码；权重合计 100");
  table(s, ["指标", "定义", "适用条件（机会）", "高分行为（4–5 分锚点）", "权重", "数据来源"], [
    ["Y1 模型与能力边界", "按任务认知难度调配模型与推理强度", "高难度、AI 卡住、可降配的批量例行、超出模型能力、用户指定模型", "按难度升降配置；能力外任务提前换手段（搜索、写脚本算）", "10", "行为编码"],
    ["Y2 上下文工程", "提供恰好够用的材料并管理上下文", "需要背景、文件或数据才能做好的问题；低要求问题一律 NA", "一开始给齐路径、报错原文、截图；换话题或上下文偏高时 /compact、/clear", "20", "行为 0.5 + 实测 0.5（上下文负载，≥ 60% 常态时封顶 3 分）"],
    ["Y3 工具与能力扩展", "调用 skill、MCP、搜索、浏览器与多模态", "有现成工具能明显帮上忙", "点名合适的工具，且确实用上、省了事", "10", "行为 0.5 + 实测 0.5（配置与触发）"],
    ["Y4 并行编排", "把可独立推进的子任务拆成并行的线", "≥ 2 个可独立推进的子任务", "子代理、后台任务、多会话并行，隔离到位、无冲突", "15", "行为 0.3 + 实测并行线数 0.7（含不在场时）"],
    ["Y5 长程自主", "给出完成标准，让 AI 长时间连续工作", "中、高思考要求，有可判定的完成标准，工作量超过几轮对话", "事先给出可执行标准，AI 连续工作十几分钟以上一次做对；只要求结果的长跑最多 2 分", "25", "行为 0.3 + 实测时长 0.7（按时长加权；只要求结果的不计）"],
    ["Y6 工作台建设", "把重复流程沉淀为可复用的资产", "流程会重复出现，或用到自建的 skill、命令、hook", "做成 skill、命令、hook、定时 agent，并在此调用或改进", "20", "行为 0.5 + 实测 0.5（自写工具的建与用）"]],
    0.6, 2.45, 12.13, [1.75, 2.35, 2.85, 2.95, 0.6, 1.63], { fs: 9.5, rowH: 0.55 });
  deck._takeaway(s, "Y5 权重最高：长时间无人值守且一次做对是杠杆最大的能力；Y2、Y6 次之，是可迁移、可积累的能力。");
}

// ============ 14 Y coding principles ============
{
  const s = page("§5 Y 指标", "AI 熟练度 · 编码原则", "AI 熟练度编码：以机会为分母，以成效与归属为条件", "防止“用得多就是熟练”：用量本身不得分，只有在有机会时用对了才得分");
  const P = [["机会原则", "看机会，不看用量", "先按问题本身判断这项能力能否帮上忙。有机会没用 → 1 或 2；没有机会 → NA。日志本身不记录该信号时也判 NA，不惩罚缺失的遥测。"],
    ["成效原则", "用对了才算", "用了工具、开了并行、跑了很久，但结果要返工（fix、“还是不对”），这次不加分。3 分是“默认做法够用”的基线，不是拿不准时的默认值。"],
    ["归属原则", "谁的功劳", "用户要求的、或用户选用的流程里设计好的做法算用户的，可到 5 分。AI 在普通请求里自发做的，最高 3 分。别人做的工具拿来用记 Y3，自己做的记 Y6。"],
    ["归位原则", "失败时换了哪根杠杆", "AI 没做好时，按被调整的那一层记分：换模型 → Y1；补材料、清上下文 → Y2；改用工具 → Y3；拆成并行 → Y4；补完成标准 → Y5。原样重发、加重语气不加分。"]];
  const cw = 5.95, ch = 1.85, gx = 0.23, gy = 0.2, x0 = 0.6, y0 = 2.5;
  P.forEach(([k, t, d], i) => {
    const x = x0 + (i % 2) * (cw + gx), y = y0 + Math.floor(i / 2) * (ch + gy);
    glass(s, x, y, cw, ch);
    s.addShape(deck.S.RECTANGLE, { x, y: y + 0.18, w: 0.09, h: ch - 0.36, fill: { color: [C.blue, C.green, C.cyan, C.yellow][i] }, line: { type: "none" } });
    s.addText([{ text: k + "  ", options: { color: C.blue, fontSize: 10, bold: true } }, { text: t, options: { color: C.ink, fontSize: 15 } }], { x: x + 0.35, y: y + 0.2, w: cw - 0.6, h: 0.42, fontFace: FONT, valign: "middle", margin: 0 });
    T(s, d, x + 0.35, y + 0.72, cw - 0.65, 1.05, { fontSize: 10.5, lineSpacingMultiple: 1.2 });
  });
  deck._takeaway(s, "与 X 的边界：Y 不看验证、理解、把关与态度；没验证只在 X 上扣分，Y 照样只看回路搭得好不好。");
}

// ============ 15 Y scoring ============
{
  const s = page("§5 Y 计分", "AI 熟练度 · 计分模型", "AI 熟练度计分：行为编码打底，Y2–Y6 五项叠加实测", "实测从日志和工作台直接计算，并行与长程以实测为主；覆盖不足的维度不计入，权重在已覆盖维度间重新归一");
  const x = 0.6, w = 7.4;
  glass(s, x, 2.5, w, 3.3, { accent: true });
  cardHead(s, x, 2.5, w, "计分公式", "行为分、实测分与合成");
  formula(s, "行为分", "b = Σ wᵢ·(vᵢ − 1)/4 / Σ wᵢ，wᵢ = 难度权重 1 / 2 / 3", x + 0.32, 3.4, w - 0.64, 0.3);
  formula(s, "Y2 实测", "0.7 负载（≥ 60% 的指令：10% → 1，40% → 0）+ 0.3 处理", x + 0.32, 3.73, w - 0.64, 0.3);
  formula(s, "Y3 实测", "½ 配置（skill · 子代理 · MCP · 规则文件）+ ½ 触发率", x + 0.32, 4.06, w - 0.64, 0.3);
  formula(s, "Y4 实测", "log₂(并行线数) / log₂4：1 条线 → 0，4 条线 → 1", x + 0.32, 4.39, w - 0.64, 0.3);
  formula(s, "Y5 实测", "½ s(P90) + ½ s(P50)，按时长加权；s(t) = ln(t / 45 s) / ln(3 h / 45 s)", x + 0.32, 4.72, w - 0.64, 0.3);
  formula(s, "Y6 实测", "½ 建（自写工具数，3 个满分）+ ½ 用（≥ 20% 满分）", x + 0.32, 5.05, w - 0.64, 0.3);
  T(s, "Y2、Y3、Y6 = 0.5 行为 + 0.5 实测；Y4、Y5 = 0.3 行为 + 0.7 实测。Y2 处理 = 高负载里用户自己 /compact、/clear 的比例；≥ 60% 的指令达 40% 时 Y2 封顶 0.5。触发率、用 = 中、高要求问题的比例。",
    x + 0.32, 5.38, w - 0.64, 0.42, { fontSize: 8.5, color: C.gray, lineSpacingMultiple: 1.0 });
  glass(s, x, 5.9, w, 0.5, { r: 0.12 });
  s.addText([{ text: "覆盖门槛  ", options: { color: C.blue, bold: true } }, { text: "维度 n ≥ 3 才计入，≥ 4 个维度才出总分。实测门槛：活跃 ≥ 60 分钟（并行）；中、高要求的未纠正指令 ≥ 10 条（时长）、问题 ≥ 10 个（触发）。", options: { color: C.gray } }],
    { x: x + 0.32, y: 5.9, w: w - 0.6, h: 0.5, fontFace: FONT, fontSize: 9, valign: "middle", margin: 0, lineSpacingMultiple: 1.05 });
  const rx = 8.25, rw = 4.48;
  glass(s, rx, 2.5, rw, 3.9);
  cardHead(s, rx, 2.5, rw, "等级划分", "总分 → L1–L4");
  const lv = [["L4 驾驭", "80–100", "工作台体系化、自动化，把 agent 嵌进流程并分享给团队", C.blueDk], ["L3 规模化", "60–80", "并行和长时间无人值守是常态，有自己的规则和 skill", C.blue],
    ["L2 熟练", "40–60", "按难度选模型，上下文管理得当，常用工具都会用", C.cyan], ["L1 会用", "0–40", "一个窗口、默认模型，会给文件和截图，串行推进", C.muted]];
  lv.forEach(([n, r, d, col], i) => {
    const yy = 3.5 + i * 0.7;
    chip(s, r, rx + 0.32, yy + 0.05, 0.9, 0.32, col, { fs: 9.5 });
    T(s, n, rx + 1.35, yy, rw - 1.6, 0.3, { fontSize: 11.5, color: C.ink, bold: true });
    T(s, d, rx + 1.35, yy + 0.29, rw - 1.6, 0.4, { fontSize: 9.5 });
  });
  deck._takeaway(s, "实测只用于能从日志和工作台直接观测的 Y2–Y6；权重、比例或参考点一改即升细则版本，新旧报告不直接比较。");
}

// ============ 15b Y5 measured: run length weighted by time (Y2.2) ============
{
  const s = page("§5 Y 计分", "长程自主 · 实测时长", "长程自主按时长统计：先讨论清楚再放手长跑，不再被扣分", "Y2.2 起，Y5 实测从“按指令条数的 P90”改为“按 AI 工作时长加权的 P90 与 P50”");
  const lx = 0.6, lw = 5.6, y0 = 2.45, h = 3.95;
  glass(s, lx, y0, lw, h, { accent: true });
  cardHead(s, lx, y0, lw, "计算步骤", "从指令时长到实测分");
  [["选取指令", "中、高要求问题里未被纠正的指令，至少 10 条；只要求结果的 /goal、/loop 不计"],
    ["去掉最长的一条", "单次超长跑不能独自决定分数；长跑至少出现两次才算数"],
    ["按时长加权取值", "从短到长累加，累计到总时长 90%、50% 时那条的时长。P90 看能放手跑多长，P50 看长跑是否为常态"],
    ["换算并平均", "对数刻度：45 秒 → 0，3 小时 → 1；两者各占一半"]].forEach(([k, d], i) => {
    const yy = 3.42 + i * 0.73;
    chip(s, String(i + 1), lx + 0.32, yy + 0.03, 0.28, 0.26, C.blue, { fs: 9.5 });
    T(s, k, lx + 0.75, yy, lw - 1.05, 0.3, { fontSize: 12, color: C.ink, bold: true });
    T(s, d, lx + 0.75, yy + 0.29, lw - 1.05, 0.42, { fontSize: 9.5, lineSpacingMultiple: 1.05 });
  });
  const rx = 6.43, rw = 6.3;
  glass(s, rx, y0, rw, h);
  cardHead(s, rx, y0, rw, "三种工作方式", "Y5 实测分（0–1）：旧算法与新算法");
  // [label, detail, by count (Y2.1, 1 h), by time (Y2.2, 3 h)]; the new values are asserted in tests/test_own_tools.py
  const rows = [["讨论 1 小时，AI 连续工作 3 小时", "20 轮讨论 + 1 条 180 分钟", 0.32, 1.00], ["讨论 15 分钟，AI 连续工作 1 小时", "5 轮讨论 + 1 条 60 分钟", 1.00, 0.80], ["一直讨论，任务都在 30 分钟内", "10 条，2–30 分钟不等", 0.80, 0.64]];
  const bx = rx + 3.45, bw = 2.0;
  rows.forEach(([k, d, a, b], i) => {
    const yy = 3.5 + i * 0.8;
    T(s, k, rx + 0.32, yy, 3.05, 0.3, { fontSize: 11, color: C.ink, bold: true });
    T(s, d, rx + 0.32, yy + 0.29, 3.05, 0.26, { fontSize: 9.5 });
    [[a, C.muted, "旧"], [b, C.blue, "新"]].forEach(([v, col, t], j) => {
      const by = yy + 0.04 + j * 0.27;
      T(s, t, bx - 0.28, by - 0.03, 0.26, 0.24, { fontSize: 9, valign: "middle" });
      s.addShape(deck.S.RECTANGLE, { x: bx, y: by, w: bw * v, h: 0.18, fill: { color: col }, line: { type: "none" } });
      T(s, v.toFixed(2), bx + bw * v + 0.06, by - 0.03, 0.5, 0.24, { fontSize: 9.5, color: C.ink, bold: j === 1, valign: "middle" });
    });
  });
  T(s, "每种方式重复 10 次的模拟。按条数取 P90 时，长跑占指令数不到约一成就几乎看不到，讨论越多分越低。3 小时是设定的目标，尚未用多位用户的数据校准。",
    rx + 0.32, 5.86, rw - 0.64, 0.46, { fontSize: 9, color: C.gray, lineSpacingMultiple: 1.05 });
  deck._takeaway(s, "想清楚后一次交付的长任务得分最高；超过 3 小时不再加分，避免为分数拖长任务。");
}

// ============ 16 integration (quadrant with simulated personas) ============
{
  const s = page("§6 整合", "双维整合", "双维整合：两轴各以 50 分为界，划出四种协作类型", "两个总分从不相加；图中点为模拟人物按现行计分（v5.0 · Y2.2）重复评测 20 次的平均位置");
  const lx = 0.6, ly = 2.45, lw = 7.45, lh = 3.95;
  glass(s, lx, ly, lw, lh);
  const pX0 = lx + 0.8, pX1 = lx + lw - 0.35, pY0 = ly + 0.3, pY1 = ly + lh - 0.6, pW = pX1 - pX0, pH = pY1 - pY0;
  const X = v => pX0 + v / 100 * pW, Y = v => pY1 - v / 100 * pH;
  s.addShape(deck.S.RECTANGLE, { x: X(50), y: pY0, w: pW / 2, h: pH / 2, fill: { color: C.blue, transparency: 90 }, line: { type: "none" } });
  s.addShape(deck.S.LINE, { x: X(50), y: pY0, w: 0, h: pH, line: { color: C.line, width: 1, dashType: "dash" } });
  s.addShape(deck.S.LINE, { x: pX0, y: Y(50), w: pW, h: 0, line: { color: C.line, width: 1, dashType: "dash" } });
  s.addShape(deck.S.LINE, { x: pX0, y: pY1, w: pW, h: 0, line: { color: C.gray, width: 1 } });
  s.addShape(deck.S.LINE, { x: pX0, y: pY0, w: 0, h: pH, line: { color: C.gray, width: 1 } });
  [["行动者", 2, 97, C.muted], ["驾驭者", 52, 97, C.blue], ["旁观者", 2, 8, C.muted], ["手工匠", 52, 8, C.muted]].forEach(([t, a, b, col]) =>
    T(s, t, X(a) + 0.05, Y(b), 1.6, 0.28, { fontSize: 10, color: col, bold: true }));
  T(s, "思考强度 X  0 → 100", pX0, pY1 + 0.12, pW, 0.28, { fontSize: 10, align: "center" });
  s.addText("AI 熟练度 Y  0 → 100", { x: lx - 1.33, y: pY0 + pH / 2 - 0.15, w: pH, h: 0.3, fontFace: FONT, fontSize: 10, color: C.gray, align: "center", valign: "middle", margin: 0, rotate: 270 });
  [["A", 89.9, 81.1], ["B", 90.3, 17.9], ["C", 30.1, 80.9], ["D", 30.4, 18.2], ["E", 62.5, 44.2], ["F", 74.4, 62.8], ["G", 45.2, 76.6]].forEach(([id, a, b]) => {
    const d = 0.22, px = X(a), py = Y(b);
    s.addShape(deck.S.OVAL, { x: px - d / 2, y: py - d / 2, w: d, h: d, fill: { color: b >= 50 && a >= 50 ? C.blue : C.gray }, line: { color: C.white, width: 1.25 } });
    T(s, id, px + 0.13, py - 0.14, 0.4, 0.28, { fontSize: 10, color: C.ink, bold: true, valign: "middle" });
  });
  const rx = 8.3, rw = 4.43;
  glass(s, rx, 2.45, rw, 3.95, { accent: true });
  cardHead(s, rx, 2.45, rw, "模拟人物（设定）", "七类典型协作者");
  const L = [["A", "思考强、熟练度高"], ["B", "思考强、熟练度低"], ["C", "思考弱、熟练度高"], ["D", "两者都弱"], ["E", "中等水平（Y 低于 50，落在手工匠）"], ["F", "比 E 高一档"], ["G", "与 A 同水平，但几乎只做低思考要求的任务"]];
  L.forEach(([id, d], i) => {
    const yy = 3.45 + i * 0.36;
    chip(s, id, rx + 0.35, yy + 0.03, 0.28, 0.26, C.blue, { fs: 9.5 });
    T(s, d, rx + 0.78, yy, rw - 1.1, 0.32, { fontSize: 10.5, valign: "middle" });
  });
  deck._takeaway(s, "G 落在“行动者”：配额固定使缺少难题者的思考强度上不去，这是有意的设计，报告会注明哪部分分数无法获得。");
}

// ============ 17 reliability & discrimination ============
{
  const s = page("§7 检验", "信度与区分度", "信度与区分度：三道保护机制，加一次蒙特卡洛模拟", "模拟以真实计分脚本运行，评分噪声取自独立复评的一致率；每位模拟人物重复 20 次");
  const x = 0.6, w = 4.2;
  glass(s, x, 2.45, w, 3.95, { accent: true });
  cardHead(s, x, 2.45, w, "信度保护", "编码、复评、样本");
  [["结构校验", "原话逐字核对；难度与特征分一致；判低须写理由；NA 规则合法"], ["独立复评", "每批抽 3 个问题交给看不到原评分的评分员；精确一致率 < 80% 的维度标为中等可信"], ["样本门槛", "维度 n ≥ 3 才计分；细则版本、实测参考点与评分模型都相同才可跨期比较"]].forEach(([k, d], i) => {
    const yy = 3.45 + i * 0.95;
    T(s, k, x + 0.32, yy, w - 0.6, 0.3, { fontSize: 12, color: C.ink, bold: true });
    T(s, d, x + 0.32, yy + 0.3, w - 0.6, 0.62, { fontSize: 10 });
  });
  // range chart
  const cx = 5.05, cw = 7.68;
  glass(s, cx, 2.45, cw, 3.95);
  T(s, "模拟结果：20 次评测的范围（线）与均值（点）", cx + 0.3, 2.6, cw - 0.6, 0.3, { fontSize: 11.5, color: C.ink, bold: true });
  const data = [["A", 87.2, 89.9, 91.8, 78.9, 81.1, 83.7], ["B", 87.2, 90.3, 93.0, 14.1, 17.9, 21.2], ["C", 23.2, 30.1, 33.6, 74.8, 80.9, 83.6], ["D", 25.6, 30.4, 34.6, 15.6, 18.2, 22.2],
    ["E", 59.1, 62.5, 67.5, 37.3, 44.2, 48.3], ["F", 71.1, 74.4, 78.9, 59.2, 62.8, 66.9], ["G", 42.9, 45.2, 48.1, 65.9, 76.6, 85.6], ["H*", 86.4, 90.3, 93.1, 66.9, 76.7, 84.6]];
  const panels = [["思考强度 X", 1, C.blue], ["AI 熟练度 Y", 4, C.cyan]];
  const rowH = 0.3, top = 3.22, labW = 0.45, pw = (cw - 0.9 - labW * 2 - 0.3) / 2;
  panels.forEach(([name, off, col], pi) => {
    const px0 = cx + 0.3 + labW + pi * (pw + labW + 0.3), px = v => px0 + v / 100 * pw;
    T(s, name, px0, top - 0.32, pw, 0.26, { fontSize: 10, color: col, bold: true, align: "center" });
    [0, 50, 100].forEach(v => {
      s.addShape(deck.S.LINE, { x: px(v), y: top, w: 0, h: rowH * data.length, line: { color: C.line, width: 0.75, dashType: v === 50 ? "dash" : "solid" } });
      T(s, String(v), px(v) - 0.25, top + rowH * data.length + 0.03, 0.5, 0.22, { fontSize: 8.5, color: C.muted, align: "center" });
    });
    data.forEach((r, i) => {
      const yy = top + i * rowH + rowH / 2, lo = r[off], mu = r[off + 1], hi = r[off + 2];
      T(s, r[0], px0 - labW, yy - 0.13, labW - 0.08, 0.26, { fontSize: 9.5, color: C.ink, align: "right", valign: "middle", bold: true });
      s.addShape(deck.S.RECTANGLE, { x: px(lo), y: yy - 0.035, w: Math.max(px(hi) - px(lo), 0.02), h: 0.07, fill: { color: col, transparency: 35 }, line: { type: "none" } });
      s.addShape(deck.S.OVAL, { x: px(mu) - 0.07, y: yy - 0.07, w: 0.14, h: 0.14, fill: { color: col }, line: { color: C.white, width: 0.75 } });
    });
  });
  T(s, "H* = 与 A 同水平但只有 15 个问题（其余每人 50 个）。同一人 X 的标准差约 2 分；能力相差一档的 E 与 F，X 相差约 12 分、Y 约 19 分。G 有 1 次覆盖不足 4 个维度、不出 Y 总分，按 19 次计。",
    cx + 0.3, 5.93, cw - 0.6, 0.44, { fontSize: 9, color: C.gray, lineSpacingMultiple: 1.05 });
  deck._takeaway(s, "计分规则能拉开不同的人；但模拟只检验计分数学，不检验评分模型本身的系统性偏差。");
}

// ============ 18 validity threats ============
{
  const s = page("§7 检验", "效度威胁与局限", "效度威胁：解读结果时须考虑的六项局限", "评估描述的是一段时间内的协作行为，而非个人能力的上限");
  const items = [["可观测性", "只读取本机 AI 助手的对话日志；网页端聊天与不借助 AI 的工作不可见，“回避使用”无法测得。", C.blue],
    ["任务结构混杂", "固定配额使缺少难题者的思考强度偏低；Y5 只计中、高要求问题，难题少时可能不计入。此为有意设计，报告给出各组任务数与无法获得的分数。", C.cyan],
    ["分界附近不稳定", "距 50 分或等级界线仅数分者，重复评测可能落入不同象限或等级；应读分数而非只读标签。", C.yellow],
    ["小样本", "问题数少于约 20 个时 Y 的波动显著增大（模拟中约为 50 个问题时的 3–4 倍）；单个维度 n < 3 不计分；只有一次长跑时不计入 Y5 实测。", C.green],
    ["评分模型偏差", "复评只能检验一致性；若评分模型对某类行为系统性偏宽或偏严，复评无法发现，需人工标注集校准。", C.red],
    ["样本自选择", "纳入哪些项目由用户决定；所选对话未必代表其全部工作，跨人比较时尤需注意。", C.blueDk]];
  const cw = 3.88, ch = 1.82, gx = 0.24, gy = 0.22, x0 = (PAGEW - (cw * 3 + gx * 2)) / 2, y0 = 2.45;
  items.forEach(([t, d, col], i) => {
    const x = x0 + (i % 3) * (cw + gx), y = y0 + Math.floor(i / 3) * (ch + gy);
    glass(s, x, y, cw, ch);
    s.addShape(deck.S.RECTANGLE, { x, y: y + 0.18, w: 0.09, h: ch - 0.36, fill: { color: col }, line: { type: "none" } });
    T(s, t, x + 0.35, y + 0.2, cw - 0.6, 0.38, { fontSize: 14.5, color: C.ink });
    T(s, d, x + 0.35, y + 0.66, cw - 0.6, 1.1, { fontSize: 10.5, lineSpacingMultiple: 1.2 });
  });
  deck._takeaway(s, "后续工作：建立人工标注的校准集估计评分模型的系统偏差；用多位用户的数据校准实测参考点；检验与外部绩效指标的关联效度。");
}

deck.save().then(f => console.log("WROTE", f, "pages", deck.P));
