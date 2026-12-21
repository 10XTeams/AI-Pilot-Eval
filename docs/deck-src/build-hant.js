// Traditional Chinese (Taiwan) edition of the methodology deck: runs build.js with every Chinese string converted
// by OpenCC (cn -> twp: Taiwan characters and phrasing) and the font switched to Microsoft JhengHei.
// build.js stays the single source; never edit the converted deck by hand.
//   node docs/deck-src/build-hant.js [out.pptx]      # default docs/評估方法論（繁體）.pptx
const fs = require("fs");
const path = require("path");
const Module = require("module");

let OpenCC;
try { OpenCC = require("opencc-js"); }
catch (e) { OpenCC = require(path.join(require("os").homedir(), "node_modules/opencc-js")); }
const toHant = OpenCC.Converter({ from: "cn", to: "twp" });

const file = path.join(__dirname, "build.js");
let src = toHant(fs.readFileSync(file, "utf8")).replace(/“/g, "「").replace(/”/g, "」");   // Taiwan quotation marks
src = src
  .replace('const FONT = "Microsoft YaHei";', 'const FONT = "Microsoft JhengHei";')
  .replace('path.join(__dirname, "../評估方法論.pptx")', 'path.join(__dirname, "../評估方法論（繁體）.pptx")');
if (!src.includes('"Microsoft JhengHei"') || !src.includes("評估方法論（繁體）.pptx")) throw new Error("build.js changed: update build-hant.js replacements");

const m = new Module(file, module);
m.filename = file;
m.paths = Module._nodeModulePaths(__dirname);
m._compile(src, file);
