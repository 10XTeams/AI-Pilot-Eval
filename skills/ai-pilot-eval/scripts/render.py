#!/usr/bin/env python3
"""Render summary.json into a self-contained HTML report, optionally a PDF.

Usage: render.py --summary summary.json --out report.html [--pdf report.pdf]
                 [--lang zh|en|<code>] [--i18n pack.json] [--cover-line N]
The report language is --lang, else summary.json's "lang", else zh. Packs live in
assets/i18n/<code>.json; for another language pass a translated copy of en.json with
--i18n (keys and {placeholders} unchanged). Missing keys fall back to English.
The cover shows one of the pack's cover_lines over a generated sky. Both are picked from a hash
of the summary, so reports differ but re-rendering one keeps its cover; --cover-line N (from 1)
chooses the line.
The PDF uses a local Chrome/Chromium/Edge in headless mode; if none is found the
HTML is still written and the script says so.
"""
from pathlib import Path
import sys
# select.py next to this script shadows the standard 'select' module that subprocess needs
sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != Path(__file__).resolve().parent]
import argparse
import hashlib
import json
import re
import sys
import platform
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / 'assets' / 'report.html'
I18N = HERE.parent / 'assets' / 'i18n'
PH = re.compile(r'\{(\w+)\}')


def merge(base, over, path, problems):
    """Overlay a pack on the English one; report keys whose placeholders differ."""
    if isinstance(base, dict):
        over = over if isinstance(over, dict) else {}
        for k in over:
            if k not in base:
                problems.append(f'unknown key {path}{k}')
        return {k: merge(v, over.get(k, v), f'{path}{k}.', problems) for k, v in base.items()}
    if isinstance(base, list):
        if not isinstance(over, list) or len(over) != len(base):
            problems.append(f'{path[:-1]}: expected a list of {len(base)}')
            return base
        return [merge(b, o, f'{path}{i}.', problems) for i, (b, o) in enumerate(zip(base, over))]
    if not isinstance(over, str):
        problems.append(f'{path[:-1]}: expected text')
        return base
    if set(PH.findall(base)) != set(PH.findall(over)):
        problems.append(f'{path[:-1]}: placeholders {sorted(set(PH.findall(base)))} expected')
        return base
    return over


def load_pack(lang, path):
    en = json.loads((I18N / 'en.json').read_text())
    src = Path(path) if path else I18N / f'{lang}.json'
    if not src.exists():
        sys.exit(f'No language pack for "{lang}": translate {I18N / "en.json"} and pass it with --i18n')
    problems = []
    pack = merge(en, json.loads(src.read_text()), '', problems)
    for m in problems:
        print('i18n:', m)
    return pack


def find_browser():
    cands = []
    sysname = platform.system()
    if sysname == 'Darwin':
        cands += ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                  '/Applications/Chromium.app/Contents/MacOS/Chromium',
                  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge']
    elif sysname == 'Windows':
        for base in (r'C:\Program Files', r'C:\Program Files (x86)'):
            cands += [base + r'\Google\Chrome\Application\chrome.exe', base + r'\Microsoft\Edge\Application\msedge.exe']
    for name in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge'):
        p = shutil.which(name)
        if p:
            cands.append(p)
    return next((c for c in cands if Path(c).exists()), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--summary', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--pdf')
    ap.add_argument('--lang', help='report language code [summary lang, else zh]')
    ap.add_argument('--i18n', help='language pack to use instead of assets/i18n/<lang>.json')
    ap.add_argument('--cases', help='cases.json written in cases mode: retold example problems for 亮点与提升点')
    ap.add_argument('--cover-line', type=int, help='cover line to use, from 1 [picked from the summary]')
    a = ap.parse_args()
    raw = Path(a.summary).read_bytes()
    data = json.loads(raw)
    data['cover_seed'] = int.from_bytes(hashlib.sha256(raw).digest()[:4], 'big')
    lang = a.lang or data.get('lang') or 'zh'
    if not data.get('assessed_at'):  # when the summary was made, so re-rendering keeps the same time
        from datetime import datetime
        data['assessed_at'] = datetime.fromtimestamp(Path(a.summary).stat().st_mtime).strftime('%Y-%m-%d %H:%M')
    if a.cases:
        cj = json.loads(Path(a.cases).read_text())
        data['cases'] = [{'id': k, **v} for k, v in (cj.get('cases') or {}).items()]
    elif not isinstance(data.get('cases'), list):
        data.pop('cases', None)        # aggregate.py's own picks: the report then uses the raters' reasons
    pack = load_pack(lang, a.i18n)
    if a.cover_line is not None:
        n = len(pack['s']['cover_lines'])
        if not 1 <= a.cover_line <= n:
            ap.error(f'--cover-line must be 1 to {n}')
        data['cover_line'] = a.cover_line - 1
    esc = lambda o: json.dumps(o, ensure_ascii=False).replace('<', '\\u003c')
    html = (TEMPLATE.read_text().replace('__HTML_LANG__', pack['meta']['html_lang'])
            .replace('__TITLE__', pack['meta']['title'].replace('<', '&lt;'))
            .replace('__I18N__', esc(pack)).replace('__SUMMARY__', esc(data)))
    text_lang = data.get('lang')
    if text_lang and text_lang != lang:
        print(f'Note: labels are in {lang}, but titles and reasons were written by the raters in {text_lang}.')
    out = Path(a.out).resolve()
    out.write_text(html)
    print(f'HTML: {out}')
    if a.pdf:
        br = find_browser()
        if not br:
            print('PDF skipped: no Chrome/Chromium/Edge found. Open the HTML and print to PDF instead.')
            return
        pdf = Path(a.pdf).resolve()
        subprocess.run([br, '--headless=new', '--disable-gpu', '--no-pdf-header-footer', '--virtual-time-budget=10000',
                        f'--print-to-pdf={pdf}', out.as_uri()], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f'PDF: {pdf}' if pdf.exists() else 'PDF failed: open the HTML and print to PDF instead.')


if __name__ == '__main__':
    main()
