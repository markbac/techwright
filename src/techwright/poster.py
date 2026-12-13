"""``techwright poster``: one self-contained HTML poster from a Markdown file.

The conventions are in docs/user/reference/posters.md. The settings come in layers (see poster_settings), the
blocks are in poster_blocks and the colours and fonts in poster_themes. Includes, conditions, variables,
captions and callouts are written as in every other techwright document.
"""

from __future__ import annotations

import base64
import logging
import math
import mimetypes
import re
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

import yaml

from techwright.diagrams.registry import PUPPETEER, TOOLS
from techwright.directives import Fence, expand
from techwright.naming import git_version
from techwright.pandoc.source import split_front_matter
from techwright.icons import Icons
from techwright.poster_blocks import MD, Ctx, PosterError, block_html, esc, icon_html, inline, parse_opts, qr_svg
from techwright.poster_svg import sparklines
from techwright.poster_fonts import font_css, web_faces
from techwright.poster_settings import SettingsError, layer, merge
from techwright.poster_themes import apply_overrides, load_theme
from techwright.runtime import Mount, Runtime

__all__ = ["PosterError", "build", "print_pdf", "write_poster"]

PDF_TIMEOUT = 300

logger = logging.getLogger(__name__)

CSS = """
:root{__VARS__}
*{box-sizing:border-box}
body{margin:0;background:var(--backdrop)}
@page{size:__PAPER__;margin:0}
.poster{width:__W__px;margin:0 auto;background:var(--page);color:var(--text);font-family:var(--font-body);display:flex;flex-direction:column;min-height:__H__px}
header{background:var(--header);padding:34px 40px 28px;text-align:center;border-bottom:10px solid var(--accent);position:relative}
header.logo-left,header.logo-right{padding-left:300px;padding-right:300px}
header.align-left{text-align:left}
header.align-left.logo-right{padding-left:40px}
header.align-left.logo-left{padding-right:40px}
header img{position:absolute;left:40px;top:50%;transform:translateY(-50%);max-height:120px;max-width:230px}
header.logo-right img{left:auto;right:40px}
h1{margin:0;font-size:68px;line-height:1.05;color:var(--header-text);font-weight:700;font-family:var(--font-heading)}
.subtitle{font-size:36px;color:var(--subtitle);line-height:1.15;margin-top:10px}
.byline{font-size:20px;color:var(--byline);margin-top:10px}
main{padding:24px 40px 28px;display:flex;flex-direction:column;gap:20px;flex:1}
.stats{display:flex;background:var(--surface);border:1px solid var(--border);padding:16px 0}
.stat{flex:1;text-align:center;padding:4px 16px}
.stat+.stat{border-left:5px solid var(--c,var(--accent))}
.stat b{display:block;font-size:50px;line-height:1;color:var(--strong)}
.stat span{display:block;font-size:18px;color:var(--muted);margin-top:8px}
.trend{display:block;font-style:normal;font-weight:700;font-size:17px;margin-top:6px}
.trend.good{color:var(--good)}
.trend.bad{color:var(--bad)}
.abstract{background:var(--c,var(--secondary));color:var(--on-secondary);padding:18px 28px;font-size:19px;line-height:1.45;text-align:center}
.abstract p{margin:0}
.cols{display:flex;gap:28px;align-items:flex-start}
section.continued h2::after{content:" (continued)";font-weight:400;opacity:.8}
.col{flex:1;min-width:0;display:flex;flex-direction:column;gap:22px}
.fill-spread main>.cols{flex:1 0 auto;align-items:stretch}
.fill-spread .col{justify-content:space-between}
section h2{margin:0 0 10px;background:var(--c,var(--primary));color:var(--on-primary);font-family:var(--font-heading);padding:10px 16px;font-size:25px;line-height:1.2}
section h2 span{color:var(--highlight);font-weight:600}
.body{font-size:16px;line-height:1.45}
.body>*:first-child{margin-top:0}
.body p{margin:0 0 10px}
.body h3{font-size:19px;margin:14px 0 6px;color:var(--strong)}
.body ul,.body ol{margin:0 0 10px;padding-left:24px}
.body img{max-width:100%;display:block;margin:0 auto 10px;background:var(--surface);border:1px solid var(--border);padding:10px}
.body table{border-collapse:collapse;width:100%;font-size:13.5px;line-height:1.35;margin:0 0 10px;background:var(--surface)}
.body th{background:var(--primary);color:var(--on-primary);text-align:left;padding:6px 10px}
.body td{padding:6px 10px;border:1px solid var(--border)}
.body code{font-family:var(--font-mono);font-size:.9em;background:var(--code);padding:1px 4px}
.body pre{background:var(--surface);border:1px solid var(--border);padding:10px 12px;overflow:auto;margin:0 0 10px}
.body pre code{background:none;padding:0;font-size:13.5px}
.body blockquote{margin:0 0 10px;background:var(--callout);border:1px solid var(--callout-border);padding:8px 12px;font-size:14px}
.body blockquote p{margin:0}
.body blockquote.callout{background:color-mix(in srgb,var(--k) 9%,var(--surface));border:1px solid color-mix(in srgb,var(--k) 40%,var(--surface));border-left:5px solid var(--k)}
.callout.note{--k:var(--note)}
.callout.tip{--k:var(--tip)}
.callout.important{--k:var(--important)}
.callout.warning{--k:var(--warning)}
.callout.caution{--k:var(--caution)}
.body blockquote.callout strong:first-child,.callout-title{color:var(--k)}
.body .callout-title{font-size:12px;font-weight:700;letter-spacing:.6px;text-transform:uppercase;margin-bottom:2px}
.timeline{display:flex;margin:0 0 10px;position:relative;padding-top:10px}
.timeline:before{content:"";position:absolute;left:0;right:0;top:16px;border-top:3px solid var(--border)}
.tl-item{flex:1;min-width:0;position:relative;padding:22px 8px 0 0;display:flex;flex-direction:column;font-size:14px;line-height:1.3}
.tl-item i{position:absolute;top:0;left:0;width:15px;height:15px;border-radius:50%;border:3px solid var(--page)}
.tl-item b{color:var(--strong)}
.tl-item small{color:var(--muted);font-size:12.5px}
.timeline.vertical{flex-direction:column;padding:0 0 0 26px;gap:12px}
.timeline.vertical:before{top:0;bottom:0;left:7px;right:auto;border-top:0;border-left:3px solid var(--border)}
.timeline.vertical .tl-item{padding:0}
.timeline.vertical .tl-item i{left:-26px;top:1px}
.chart{display:block;width:100%;height:auto;color:var(--muted);font-family:var(--font-body)}
.qr{display:inline-flex;flex-direction:column;align-items:center;gap:4px;margin:0 0 10px;background:var(--surface);padding:8px;border:1px solid var(--border)}
.qr .cap{font-size:13px;color:var(--muted)}
.barcode{display:inline-flex;flex-direction:column;align-items:center;gap:4px;margin:0 0 10px;background:#fff;padding:8px;border:1px solid var(--border)}
.barcode .cap{font-size:13px;color:var(--muted)}
.body p.caption{font-size:14px;line-height:1.4;color:var(--muted)}
.body p.caption strong{color:var(--text)}
.fig{background:var(--surface);border:1px solid var(--border);padding:14px 16px;display:flex;flex-direction:column;gap:10px;margin:0 0 10px}
.fig-title{font-size:13px;font-weight:700;color:var(--muted)}
.fig-notes{font-size:13.5px;line-height:1.45}
.fig-notes p{margin:0 0 4px}
.fig-notes blockquote{margin:0}
.bar{display:flex;gap:2px;font-size:14px;font-weight:700;color:var(--on-primary);line-height:1.25}
.bar>div{padding:8px 6px 8px 10px;display:flex;flex-direction:column;justify-content:center;min-width:0}
.bar small{font-weight:400;font-size:13.5px}
.flow{display:flex;align-items:center;gap:6px}
.node{padding:10px 14px;font-size:17px;font-weight:700;border-radius:4px;color:var(--on-primary)}
.node.out{flex:1;background:var(--surface);color:var(--text);border:2px solid var(--strong);font-size:14px;font-weight:400;line-height:1.35;padding:8px 10px;border-radius:0}
.arr{flex:1;text-align:center;font-size:12.5px;line-height:1.25;color:var(--accent-text);font-weight:600}
.arr i{display:block;font-style:normal;font-size:22px;line-height:1}
.lanes{display:flex;gap:8px}
.lane{flex:1;min-width:0;display:flex;flex-direction:column;gap:4px}
.lane b{font-size:13px;color:var(--strong)}
.cells{display:flex;gap:4px}
.cell{flex:1;font-size:12.5px;line-height:1.25;padding:8px 6px;font-weight:600}
.cell.fill{background:var(--secondary);color:var(--on-secondary)}
.cell.dash{border:2px dashed var(--secondary);color:var(--strong);padding:6px 4px}
.cards{display:grid;gap:10px;margin:0 0 10px}
.card{background:var(--surface);border:1px solid var(--border);padding:10px 12px}
.card .ch{font-size:15px;font-weight:700;color:var(--strong)}
.card .ct{font-size:14px;line-height:1.4;margin-top:3px}
.steps{display:grid;gap:10px;list-style:none;margin:0 0 10px;padding:0}
.step{display:flex;gap:12px;align-items:flex-start;background:var(--surface);border:1px solid var(--border);padding:10px 12px}
.step .num{flex:none;width:34px;height:34px;border-radius:50%;color:var(--on-primary);display:flex;align-items:center;justify-content:center;font-size:17px}
.step .ch{font-size:15px;font-weight:700;color:var(--strong)}
.step .ct{font-size:14px;line-height:1.4;margin-top:3px}
.gallery{display:grid;gap:10px;margin:0 0 10px}
.gallery figure{margin:0;background:var(--surface);border:1px solid var(--border);padding:6px}
.body .gallery img{width:100%;margin:0;padding:0;border:0;background:none}
.gallery figcaption{font-size:13px;line-height:1.35;color:var(--muted);margin-top:5px}
.progress{display:flex;flex-direction:column;gap:9px;margin:0 0 10px}
.prog .pl{display:flex;justify-content:space-between;gap:10px;font-size:14px}
.prog .pl b{white-space:nowrap;color:var(--strong)}
.prog .pt{height:12px;background:var(--border);margin-top:3px}
.prog .pt i{display:block;height:100%}
.checklist{display:grid;gap:6px 18px;list-style:none;margin:0 0 10px;padding:0;font-size:14px;line-height:1.4}
.checklist li{display:flex;gap:9px;align-items:flex-start}
.checklist .box{flex:none;width:18px;height:18px;border:2px solid var(--muted);display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;line-height:1}
.checklist .done .box{border-color:var(--good);background:var(--good);color:#fff}
.checklist .failed .box{border-color:var(--bad);background:var(--bad);color:#fff}
.checklist .failed>span:last-child{color:var(--bad)}
.compare{display:grid;margin:0 0 10px;font-size:14px;background:var(--surface);border:1px solid var(--border)}
.compare>div{padding:6px 10px;border-top:1px solid var(--border)}
.compare .cmp-h{border-top:0;font-weight:700;color:var(--muted)}
.compare .cmp-h.last,.compare .cmp-v.last{background:var(--code);color:var(--strong);font-weight:700}
.compare .cmp-l{color:var(--muted)}
.people{display:grid;gap:10px;margin:0 0 10px}
.person{display:flex;gap:12px;align-items:center;background:var(--surface);border:1px solid var(--border);padding:10px 12px;font-size:13px;line-height:1.4}
.person>img,.body .person>img{flex:none;width:56px;height:56px;border-radius:50%;object-fit:cover;margin:0;padding:0;border:0}
.person>b{flex:none;width:56px;height:56px;border-radius:50%;color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px}
.person .ch{font-size:15px;font-weight:700;color:var(--strong)}
.highlights{display:grid;gap:12px;margin:0 0 10px}
.hl{background:var(--surface);border:1px solid var(--border);border-left:6px solid;padding:10px 14px;display:flex;flex-direction:column}
.hl b{font-size:44px;line-height:1.05}
.hl span{font-size:15px;font-weight:700;color:var(--strong);margin-top:4px}
.hl small{font-size:13px;color:var(--muted);margin-top:2px}
.card.plain .ct{margin-top:0;line-height:1.45}
.card.label .ch{font-size:12.5px;letter-spacing:.6px;text-transform:uppercase;color:var(--accent-text)}
.card.label .ct{font-size:15px;line-height:1.35}
.lcds{display:grid;gap:10px;margin:0 0 10px}
.lcd{min-width:0}
.lcd .scr{background:var(--lcd);border:3px solid var(--lcd-border);border-radius:4px;padding:8px 10px;font-family:var(--font-mono);font-size:14.5px;line-height:1.4;color:var(--lcd-text);font-weight:600;white-space:pre}
.lcd .cap{font-size:13px;line-height:1.3;color:var(--muted);margin-top:6px}
.ccs{display:grid;gap:12px;margin:0 0 10px}
.cc{min-width:0;border:1px solid var(--border);background:var(--surface)}
.cc-h{padding:6px 12px;font-weight:700;color:#fff;background:var(--primary)}
.cc.bad .cc-h{background:var(--bad)}
.cc.good .cc-h{background:var(--good)}
.cc-b{padding:8px 12px;font-family:var(--font-mono);font-size:13.5px;line-height:1.45;white-space:pre;overflow:hidden}
.cb{display:inline-flex;align-items:center;justify-content:center;min-width:18px;height:18px;border-radius:9px;background:var(--accent);color:#fff;font-size:11px;font-family:var(--font-body);font-weight:700;margin-left:8px;vertical-align:1px}
.cc-notes{list-style:none;padding:0;margin:0 0 10px;font-size:14px}
.cc-notes li{display:flex;gap:8px;align-items:baseline;margin-top:4px}
.cc-notes .cb{margin-left:0;flex:none}
.proscons{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:0 0 10px}
.pc{background:var(--surface);border:1px solid var(--border);border-top:5px solid var(--good);padding:10px 14px}
.pc.con{border-top-color:var(--bad)}
.pc-h{font-weight:700;color:var(--strong);margin-bottom:6px}
.pc ul{list-style:none;padding:0;margin:0}
.body .pc ul{padding:0;margin:0}
.pc li{display:flex;gap:8px;margin-top:4px;font-size:15px;line-height:1.35}
.pc li b{color:var(--good)}
.pc.con li b{color:var(--bad)}
.glossary{display:grid;gap:6px 16px;margin:0 0 10px;font-size:14px;line-height:1.35}
.gl{display:flex;gap:10px;align-items:baseline}
.gl b{flex:none;background:var(--primary);color:var(--on-primary);padding:1px 8px;border-radius:10px;font-size:13px}
.annotated{margin:0 0 10px}
.an-pic{position:relative}
.body .an-pic img{margin:0;width:100%}
.pin{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:50%;color:#fff;font-size:13px;font-weight:700;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.35)}
.an-pic .pin{position:absolute;transform:translate(-50%,-50%)}
.an-legend{list-style:none;display:grid;gap:6px 16px;padding:0;margin:8px 0 0;font-size:14px;line-height:1.35}
.body .an-legend{padding:0}
.an-legend li{display:flex;gap:8px;align-items:flex-start}
.an-legend .pin{flex:none}
.an-legend strong{display:block;color:var(--strong)}
.zoomchain{display:flex;align-items:center;gap:6px;margin:0 0 10px}
.zp{flex:1;min-width:0;margin:0}
.zpic{position:relative}
.body .zpic img{margin:0;width:100%}
.zbox{position:absolute;border:3px solid var(--accent);box-shadow:0 0 0 2px #fff}
.zp figcaption{font-size:13px;color:var(--muted);text-align:center;margin-top:4px}
.zarrow{flex:none;display:flex;flex-direction:column;align-items:center;color:var(--accent)}
.zarrow b{font-size:14px}
.zarrow i{font-style:normal;font-size:26px;line-height:1}
svg.spark{vertical-align:-3px;color:var(--secondary)}
math{font-size:1.06em}
.math.display{display:block;margin:6px 0 10px;text-align:center}
.math-error{color:var(--bad)}
.eqs{display:grid;gap:12px;margin:0 0 10px}
.eq{min-width:0;background:var(--surface);border:1px solid var(--border);border-top:4px solid var(--accent);padding:10px 14px}
.eq .ch{font-size:15px;font-weight:700;color:var(--strong)}
.eq .f{font-size:22px;margin:8px 0 10px;text-align:center}
.body .eq table{font-size:13px;margin:0;background:none}
.body .eq td{padding:3px 8px;border:0;border-top:1px solid var(--border);vertical-align:top}
.body .eq td:first-child{width:1%;white-space:nowrap;text-align:center}
.eq .notes{font-size:13px;line-height:1.35;color:var(--muted);margin-top:6px}
.terms{display:grid;gap:10px;margin:0 0 10px}
.term{min-width:0}
.term .win{background:var(--terminal);color:var(--terminal-text);border:1px solid var(--terminal-border);border-radius:6px;overflow:hidden;font-family:var(--font-mono);font-size:14px;line-height:1.45}
.term .tbar{display:flex;align-items:center;gap:6px;padding:6px 10px;border-bottom:1px solid var(--terminal-border)}
.term .tbar i{width:10px;height:10px;border-radius:50%;background:#ff5f57}
.term .tbar i+i{background:#febc2e}
.term .tbar i+i+i{background:#28c840}
.term .tbar span{margin-left:8px;font-size:12.5px;opacity:.8;color:inherit}
.term .scr{padding:8px 12px;white-space:pre;overflow:hidden}
.term .p{color:var(--terminal-prompt);font-weight:700;margin-right:.6em}
.term .cmt{opacity:.6}
.term .cap{font-size:13px;line-height:1.3;color:var(--muted);margin-top:6px}
.banner{background:var(--c,var(--secondary));color:var(--on-secondary);padding:14px 28px;font-size:22px;line-height:1.35;text-align:center;font-weight:600}
.blocks{display:flex;gap:20px}
.block{flex:1;border-left:5px solid var(--c,var(--accent));padding:2px 0 2px 14px}
.block h3{margin:0;font-size:21px;color:var(--strong);font-family:var(--font-heading)}
.block .body{font-size:15.5px;margin-top:4px}
.refs{font-size:13px;line-height:1.4;color:var(--muted)}
.refs b{color:var(--c,var(--strong));font-size:14px}
.refs ol,.refs ul{margin:4px 0 0;padding-left:22px;columns:2;column-gap:28px}
.refs p{margin:4px 0 0}
section.s-line h2,section.s-plain h2,section.s-card h2{background:none;color:var(--c,var(--strong))}
section.s-line h2{padding:0 0 6px;border-bottom:4px solid var(--c,var(--accent))}
section.s-plain h2,section.s-card h2{padding:0}
section.s-line h2 span,section.s-plain h2 span,section.s-card h2 span{color:var(--accent-text)}
section.s-card{background:var(--surface);border:1px solid var(--border);border-top:6px solid var(--c,var(--accent));padding:12px 16px}
.stats.s-tiles{background:none;border:0;padding:0;gap:12px}
.stats.s-tiles .stat{background:var(--c,var(--primary));padding:16px}
.stats.s-tiles .stat+.stat{border-left:0}
.stats.s-tiles .stat b,.stats.s-tiles .stat span{color:var(--on-primary)}
.stats.s-plain{background:none;border:0}
.stats.s-plain .stat b{color:var(--c,var(--strong))}
.abstract.s-quote{background:var(--surface);color:var(--text);border-left:6px solid var(--c,var(--accent));text-align:left;font-style:italic}
.abstract.s-outline{background:none;color:var(--text);border:3px solid var(--c,var(--accent))}
.abstract.s-plain{background:none;color:var(--c,var(--text));padding:4px 0;font-size:21px}
.summary{display:flex;flex-direction:column;gap:20px}
.summary.s-line .banner,.summary.s-plain .banner{background:none;color:var(--c,var(--strong))}
.summary.s-line .banner{border-bottom:4px solid var(--c,var(--accent));padding:0 0 10px}
.summary.s-plain .banner{padding:0}
.summary.s-line .block{border-left:0;border-top:4px solid var(--c,var(--accent));padding:8px 0 0}
.refs.s-list ol,.refs.s-list ul{columns:1}
footer{display:flex;align-items:center;gap:24px;border-top:2px solid var(--border);padding-top:14px;margin-top:auto}
footer .fl{flex:1;font-size:26px;color:var(--strong)}
footer .fc{flex:1;text-align:center;font-size:15px;color:var(--muted)}
footer .fr{flex:1;text-align:right;font-size:15px;color:var(--muted)}
footer .logos{display:flex;gap:18px;align-items:center}
footer .logos img{max-height:56px;max-width:160px}
.docinfo{display:flex;gap:18px;font-size:12px;color:var(--muted);margin-top:-12px}
footer .fqr{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.credits{font-size:11.5px;line-height:1.35;color:var(--muted);margin-top:-12px}
.ico{display:inline-flex;vertical-align:-.2em;margin-right:.35em;flex:none}
.ico svg{display:block}
.stat .ico{display:flex;justify-content:center;margin:0 0 6px;font-size:34px;color:var(--c,var(--accent))}
.hl b .ico{font-size:.8em;vertical-align:-.08em}
@media print{body{background:none}.poster{margin:0}}
"""

SCRIPT = """
(function(){
var R=__RATIO__, MIN=__MIN__, PAPER=__PAPER_PX__;
var p=document.querySelector('.poster');
// Share the sections of each balanced group between its columns by their measured heights, keeping their
// order. A {.flow} section may also break between its blocks, and goes on in the next column under its own
// heading, marked as continued. Of every split, take those whose tallest column is shortest, and of those
// the one whose columns are most even.
function balance(){
  p.querySelectorAll('.cols[data-balance]').forEach(function(g){
    var cols=g.querySelectorAll(':scope>.col'), k=cols.length, i, j, t;
    g.querySelectorAll('section.continued').forEach(function(c){  // undo the last run first
      var to=c._of.querySelector(':scope>.body');
      [].slice.call(c.querySelector(':scope>.body').children).forEach(function(kid){to.appendChild(kid);});
      c.remove();
    });
    var u=[];  // the units to share out: whole sections, or the blocks of a flow section
    cols.forEach(function(c){c.querySelectorAll(':scope>section').forEach(function(s){
      var r=s.getBoundingClientRect(), b=s.querySelector(':scope>.body'), kids=b?[].slice.call(b.children):[];
      if(!s.classList.contains('breakable')||kids.length<2){u.push({s:s,h:r.height,o:0});return;}
      var tops=kids.map(function(kid){return kid.getBoundingClientRect().top;}), head=tops[0]-r.top, part=null;
      kids.forEach(function(kid,x){
        var glued=part&&(kid.classList.contains('caption')||kids[x-1].classList.contains('caption'));
        var h=(x<kids.length-1?tops[x+1]:r.bottom)-(x?tops[x]:r.top);
        if(glued){part.h+=h;part.kids.push(kid);return;}  // a caption stays with its picture or table
        part={s:s,h:h,o:x?head:0,kids:[kid]};u.push(part);
      });
    });});
    var n=u.length, gap=parseFloat(getComputedStyle(cols[0]).rowGap)||0, pre=[0], gaps=[0, 0];
    if(k<2||n<=k){return;}
    for(i=0;i<n;i++){pre.push(pre[i]+u[i].h);if(i){gaps.push(gaps[i]+(u[i].s!==u[i-1].s?1:0));}}
    function run(a,b){return pre[b]-pre[a]+gap*(gaps[b]-gaps[a+1])+u[a].o;}
    function solve(cost,limit){  // the cuts of the cheapest split, in which no column is above limit
      var best=[[0]], cut=[[0]];
      for(i=1;i<=n;i++){best[0][i]=Infinity;}
      for(j=1;j<=k;j++){best[j]=[Infinity];cut[j]=[0];
        for(i=1;i<=n;i++){best[j][i]=Infinity;
          for(t=j-1;t<i;t++){var h=run(t,i);if(h>limit){continue;}
            var m=cost(best[j-1][t],h);if(m<best[j][i]){best[j][i]=m;cut[j][i]=t;}}}}
      var ends=[], e=n;
      for(j=k;j>0;j--){ends.unshift(e);e=cut[j][e];}
      return {top:best[k][n],ends:ends};
    }
    var tallest=solve(function(a,h){return Math.max(a,h);},Infinity).top;
    var ends=solve(function(a,h){return a+h*h;},tallest+1).ends, a=0, parts=new Map();
    ends.forEach(function(b,c){for(i=a;i<b;i++){
      var x=u[i], part=parts.get(x.s);
      if(!part||part.col!==c){
        var el=x.s;
        if(part){el=x.s.cloneNode(false);el.classList.add('continued');el._of=x.s;
          el.appendChild(x.s.querySelector(':scope>h2').cloneNode(true));
          var body=document.createElement('div');body.className='body';el.appendChild(body);}
        part={col:c,el:el};parts.set(x.s,part);cols[c].appendChild(el);
      }
      if(x.kids){var to=part.el.querySelector(':scope>.body');x.kids.forEach(function(kid){to.appendChild(kid);});}
    }a=b;});
  });
}
function natural(w){p.style.zoom='1';p.style.width=w+'px';p.style.height='auto';p.style.minHeight='0';balance();return p.scrollHeight;}
function scale(){p.style.zoom=document.documentElement.clientWidth/(+p.dataset.w);}
// When no width fits, as when pictures grow with their columns, the width whose content is least tall for it,
// so the poster prints as large as it can.
function leastTall(lo,hi){
  var best=hi,most=Infinity;
  for(var i=0;i<=8;i++){var w=Math.round(lo+(hi-lo)*i/8),q=natural(w)/w;if(q<most){most=q;best=w;}}
  return best;
}
function fit(){
  var lo=MIN,hi=4000;
  if(natural(lo)<=lo*R){hi=lo;}
  else if(natural(hi)>hi*R){hi=leastTall(lo,hi);}
  else{while(hi-lo>6){var m=(lo+hi)>>1;if(natural(m)<=m*R){hi=m;}else{lo=m;}}}
  var h=Math.max(natural(hi),hi*R);  // balanced at the width it keeps, not the last one it tried
  p.style.width=hi+'px';p.style.height=h+'px';p.style.minHeight='';
  p.dataset.w=hi;p.dataset.h=h;
  if(h>hi*R+1){
    p.dataset.squeezed='';
    console.warn('techwright poster: the content is taller than the paper at any width, so it prints smaller, '+
      'with margins at the sides. Use more columns, smaller pictures or fewer words.');
  }else{delete p.dataset.squeezed;}
  scale();
}
// Printed, the whole poster fits on the page: a poster taller than its paper is made smaller and centred.
function toPaper(){
  var w=+p.dataset.w,z=Math.min(PAPER/w,PAPER*R/(+p.dataset.h));
  p.style.zoom=z;p.style.marginLeft=(PAPER-w*z)/2/z+'px';
}
window.addEventListener('resize',scale);
window.addEventListener('beforeprint',toPaper);
window.addEventListener('afterprint',function(){p.style.marginLeft='';scale();});
window.addEventListener('load',fit);
if(document.fonts&&document.fonts.ready){document.fonts.ready.then(fit);}
fit();
})();
"""

PAPER_MM = {"a0": (841, 1189), "a1": (594, 841), "a2": (420, 594), "a3": (297, 420), "a4": (210, 297)}

COLUMNS = {"portrait": 2, "landscape": 3}


# ---------------------------------------------------------------------------
# Markdown -> HTML
# ---------------------------------------------------------------------------

FENCE = re.compile(r"(?ms)^```[ \t]*([\w+-]+)([^\n]*)\n(.*?)^```[ \t]*$")
CALLOUTS = ("note", "tip", "important", "warning", "caution")
_CAPTION = re.compile(r"^\s*\[\[CAPTION:\s*(?P<kind>Figure|Table)\s*\]\]\s*(?P<text>.*)$", re.I)
_STYLE = re.compile(r"^\s*\[\[STYLE:[^\]]*\]\]\s*")
_DROPPED = re.compile(r"^\s*(\[\[(LANDSCAPE|PORTRAIT)\]\]|::: \{\.pagebreak\}|:::)\s*$")
_ATTRIBUTES = re.compile(r"\s*\{(?P<attrs>[^{}]*)\}\s*$")


def embed_images(text, base):
    def sub(m):
        alt, src = m.group(1), m.group(2)
        if src.startswith(("http:", "https:", "data:")):
            return m.group(0)
        p = base / src
        if not p.is_file():
            logger.warning(f"image not found: {src}")
            return m.group(0)
        mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return f"![{alt}](data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()})"

    return re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", sub, text)


def prepare(text):
    """techwright's own markers, outside code: a ``[[CAPTION:]]`` line is a caption, numbered as in Word
    (Figure 1: and Table 1:, each counted down the poster), and the page and Word markers go."""
    out, fence, counts = [], Fence(), {"Figure": 0, "Table": 0}
    for line in text.splitlines():
        if fence.inside(line):
            out.append(line)
        elif m := _CAPTION.match(line):
            kind = m["kind"].title()
            counts[kind] += 1
            out += ["", f"@@CAPTION@@ **{kind} {counts[kind]}:** {m['text']}", ""]
        elif not _DROPPED.match(line):
            out.append(_STYLE.sub("", line))
    return "\n".join(out)


def split_headings(text, level):
    """Split ``text`` at its headings of ``level`` (2 for ``##``), as ``re.split`` with one group does:
    ``[before, heading, content, heading, content, ...]``. A line in a fenced code block is never a heading,
    so a ``## main`` printed by ``git status -sb`` in a terminal fence stays in its section."""
    heading = re.compile(rf"^{'#' * level} +(.+)$")
    parts, lines, fence = [], [], Fence()
    for line in text.splitlines():
        m = None if fence.inside(line) else heading.match(line)
        if m:
            parts += ["\n".join(lines), m.group(1)]
            lines = []
        else:
            lines.append(line)
    return [*parts, "\n".join(lines)]


def callouts(out):
    """Both spellings of a techwright callout, ``> [!WARNING]`` and ``> **Warning:**``, as callout boxes."""
    kinds = "|".join(CALLOUTS)

    def marked(m):
        kind = m.group(1).lower()
        return f'<blockquote class="callout {kind}"><p class="callout-title">{kind.title()}</p><p>'

    out = re.sub(rf"<blockquote>\s*<p>\[!({kinds})\]\s*", marked, out, flags=re.I)
    out = re.sub(
        rf"<blockquote>(\s*<p><strong>({kinds}):?</strong>)",
        lambda m: f'<blockquote class="callout {m.group(2).lower()}">{m.group(1)}',
        out,
        flags=re.I,
    )
    return out.replace("<p></p>", "")


def render(text, ctx):
    stash = []

    def take(m):
        h = block_html(m.group(1).lower(), parse_opts(m.group(2)), m.group(3).rstrip("\n"), ctx)
        if h is None:
            return m.group(0)
        stash.append(h)
        return f"\n@@BLK{len(stash) - 1}@@\n"

    text = FENCE.sub(take, embed_images(text, ctx.base))
    out = sparklines(callouts(MD.render(text)))
    out = re.sub(r"<p>(<strong>)?Fig\.", lambda m: f'<p class="caption">{m.group(1) or ""}Fig.', out)
    out = out.replace("<p>@@CAPTION@@ ", '<p class="caption">')
    return re.sub(r"<p>@@BLK(\d+)@@</p>", lambda m: stash[int(m.group(1))], out)


def heading_html(h):
    """A section heading, its inline Markdown (such as `code`) rendered; the part after a colon is set apart."""
    if ":" in h:
        a, b = h.split(":", 1)
        return f"{MD.renderInline(a)}: <span>{MD.renderInline(b.strip())}</span>"
    return MD.renderInline(h)


ROLES = (
    "stats",
    "abstract",
    "summary",
    "references",
)  # a section that is one of these says so: ## Key figures {.stats}
# The looks of each kind of section, the default first. colour= colours whichever it is.
STYLES = {
    "section": ("bar", "line", "card", "plain"),
    "stats": ("strip", "tiles", "plain"),
    "abstract": ("box", "quote", "outline", "plain"),
    "summary": ("banner", "line", "plain"),
    "references": ("columns", "list"),
}


def heading_attributes(heading, where):
    """A section heading and what its braces say: ``{.stats}`` and the other roles, ``{.wide}``, ``{.flow}``,
    ``{cols=3}``, ``{colour=red}`` and ``{style=card}``. Returns the heading without them, and a mapping of them."""
    attrs = {"role": "section", "wide": False, "flow": False, "colour": None, "cols": None, "style": None}
    m = _ATTRIBUTES.search(heading)
    if not m:
        return heading.strip(), attrs
    text, options = heading[: m.start()].strip(), parse_opts(m["attrs"])
    for item, value in options.items():
        if item.startswith(".") and item[1:] in ROLES:
            if attrs["role"] != "section":
                raise PosterError(f"{where}: heading '{text}' has two roles, .{attrs['role']} and {item}: give it one")
            attrs["role"] = item[1:]
        elif item in (".wide", ".flow"):
            attrs[item[1:]] = True
        elif item in ("colour", "color"):
            attrs["colour"] = value
        elif item == "style":
            attrs["style"] = value.lower()
        elif item == "cols":
            if not value.isdigit() or int(value) < 1:
                raise PosterError(
                    f"{where}: heading '{text}' has cols={value}; it must be a whole number of at least 1"
                )
            attrs["cols"] = int(value)
        else:
            known = ", ".join([*(f".{r}" for r in ROLES), ".wide", ".flow", "cols=", "colour=", "style="])
            logger.warning(f"{where}: heading '{text}' has '{item}', which a poster does not use. It takes {known}")
    if attrs["role"] != "section":
        for name in (
            "wide",
            "flow",
            "cols",
        ):  # a stats strip, abstract, summary or references list is always full width
            if attrs[name]:
                logger.warning(
                    f"{where}: heading '{text}' is .{attrs['role']}, which is always full width, so {name} is ignored"
                )
                attrs[name] = False if name != "cols" else None
    elif attrs["wide"] and (attrs["flow"] or attrs["cols"]):
        logger.warning(
            f"{where}: heading '{text}' is wide, so .flow and cols= are ignored: a wide section has no columns"
        )
        attrs["flow"], attrs["cols"] = False, None
    styles = STYLES[attrs["role"]]
    if attrs["style"] is None:
        attrs["style"] = styles[0]
    elif attrs["style"] not in styles:
        kind = "a section" if attrs["role"] == "section" else f"a .{attrs['role']} section"
        raise PosterError(
            f"{where}: heading '{text}' has style={attrs['style']}; {kind} takes style= {', '.join(styles)}"
        )
    return text, attrs


def parse_stats(text):
    """``value | label | change | good or bad`` rows. The change and its verdict are optional, and an
    ``icon=name`` cell, anywhere in the row, gives the figure an icon. Returns the icon's name last ("" if none)."""
    rows = [line.strip() for line in text.splitlines() if line.strip().startswith("|")]
    rows = [r for r in rows if not re.match(r"^\|[\s:|-]+\|?$", r)][1:]  # drop separator and header row
    out = []
    for r in rows:
        cells = [c.strip() for c in r.strip("|").split("|")]
        icon = next((c[5:] for c in cells if c.lower().startswith("icon=")), "")
        cells = [c for c in cells if not c.lower().startswith("icon=")]
        if len(cells) >= 2:
            out.append(
                (
                    cells[0], cells[1], cells[2] if len(cells) > 2 else "", cells[3].lower() if len(cells) > 3 else "",
                    icon,
                )
            )  # fmt: skip
    return out


def trend_html(change, verdict):
    if not change:
        return ""
    up = change.startswith("+") or change.lower().startswith("up")
    down = change.startswith(("-", "−")) or change.lower().startswith("down")
    arrow = "▲" if up else "▼" if down else "▶"
    good = verdict == "good" if verdict in ("good", "bad") else not down
    kind = "good" if good else "bad"
    return f'<em class="trend {kind}">{arrow} {esc(change)}</em>'


def number(meta, key, default, md_path, least=1):
    try:
        value = int(meta.get(key, default))
    except ValueError:
        raise PosterError(f"{md_path}: {key} must be a whole number, not '{meta[key]}'") from None
    if value < least:
        raise PosterError(f"{md_path}: {key} must be at least {least}")
    return value


def columns_of(sections, count, split, md_path):
    """The sections of each column: ``split`` gives how many go in each but the last, else they are balanced by length."""
    count = min(count, len(sections))
    if split:
        try:
            sizes = [int(x) for x in split.split(",")]
        except ValueError:
            raise PosterError(f"{md_path}: split must be a number, or numbers separated by commas") from None
        if len(sizes) != count - 1 or min(sizes) < 1 or sum(sizes) >= len(sections):
            raise PosterError(
                f"{md_path}: split needs {count - 1} number(s) of sections, leaving at least one for the last column"
            )
        cuts = [sum(sizes[: i + 1]) for i in range(len(sizes))]
        return [sections[a:b] for a, b in zip([0, *cuts], [*cuts, len(sections)])]
    total, acc, columns = sum(len(c) for _, c, _ in sections), 0, [[]]
    for i, section in enumerate(sections):
        left, open_columns = len(sections) - i, count - len(columns)
        if columns[-1] and open_columns and (acc >= total * len(columns) / count or left <= open_columns):
            columns.append([])
        columns[-1].append(section)
        acc += len(section[1])
    return columns


def _choice(meta, key, choices, md_path):
    value = str(meta.get(key, choices[0])).lower()
    if value == "center":
        value = "centre"
    if value not in choices:
        raise PosterError(f"{md_path}: {key} must be {' or '.join(choices)}, not '{value}'")
    return value


def read_settings(md_path, settings=None, defaults=None):
    """The poster's settings and its Markdown body: the project defaults, the front matter, then ``settings``."""
    text = md_path.read_text(encoding="utf-8-sig")
    front, body = split_front_matter(text)
    body = "\n" * text[: len(text) - len(body)].count("\n") + body  # so a directive's line number is the file's
    try:
        data = yaml.safe_load(front) if front else {}
    except yaml.YAMLError as exc:
        raise PosterError(f"{md_path}: the front matter is not valid YAML: {exc}") from None
    try:
        front_layer = layer(data or {}, md_path.parent, f"{md_path} front matter", strict=False)
    except SettingsError as exc:
        raise PosterError(str(exc)) from None
    meta = merge(defaults, front_layer, settings)
    footer = meta.get("footer") or {}
    if "git" in (meta.get("version"), footer.get("version")):  # as a document's version: git describe
        version = git_version(md_path.resolve().parent)
        for place in (meta, footer):
            if place.get("version") == "git":
                place["version"] = version
    variables = meta.get("variables") or {}
    for key in ("title", "subtitle", "byline"):
        if key in meta:
            meta[key] = fill(meta[key], variables)
    footer = meta.setdefault("footer", {})  # the document's own number and version, unless the footer names others
    for key, source in (("document", "document_number"), ("version", "version")):
        if footer.get(key) in (None, "") and meta.get(source):
            footer[key] = meta[source]
    meta["footer"] = {k: fill(v, variables) if isinstance(v, str) else v for k, v in footer.items()}
    return meta, body


def fill(text, variables):
    """``{{name}}`` in a setting's text, from the variables. An unknown name is left as written."""
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: str(variables.get(m[1], m[0])), text)


def build(
    md_path,
    runtime: Callable[[], Runtime],
    settings: dict | None = None,
    defaults: dict | None = None,
    mermaid: dict | None = None,
):
    """The poster page for ``md_path`` and the build state (diagrams drawn and failed).

    ``defaults`` (the ``poster:`` section of techwright.yml) are under the front matter, and ``settings`` (the
    poster's entry under ``posters:``, then the command line) are over it. Both are checked layers from
    :func:`techwright.poster_settings.layer`. ``mermaid`` (``diagrams.mermaid`` of techwright.yml) is under the theme's colours.
    """
    md_path = Path(md_path)
    meta, body = read_settings(md_path, settings, defaults)
    theme = load_theme(meta.get("theme"), Path.cwd())
    apply_overrides(theme, meta, str(md_path))
    ctx = Ctx(md_path.parent, runtime, theme, render, str(md_path))
    ctx.settings = meta
    ctx.mermaid = mermaid
    ctx.icons = Icons(meta.get("icons"))
    body = prepare(expand(body, md_path, meta.get("variables"), meta.get("conditions")))
    h1 = split_headings(body, 1)
    title = meta.get("title") or (h1[1] if len(h1) > 1 else md_path.stem)

    parts = split_headings(body, 2)
    items = [
        (*heading_attributes(heading, md_path), content.strip()) for heading, content in zip(parts[1::2], parts[2::2])
    ]
    if not items:
        raise PosterError(f"{md_path}: no sections found (expected '## Heading' blocks)")

    orientation = _choice(meta, "orientation", ("portrait", "landscape"), md_path)
    fill_mode = _choice(meta, "fill", ("none", "spread"), md_path)  # spread: no column ends short of the others
    count = number(meta, "columns", COLUMNS[orientation], md_path)

    def look(attrs, *classes):
        """The class and colour of a part: its style as s-name, and colour= as --c, which every style paints with."""
        names = " ".join([*classes, f"s-{attrs['style']}"])
        colour = f' style="--c:{ctx.theme.colour(attrs["colour"])}"' if attrs["colour"] else ""
        return f' class="{names}"{colour}'

    def sec(h, attrs, c):
        place = ["wide"] if attrs["wide"] else ["breakable"] if attrs["flow"] else []
        return f'<section{look(attrs, *place)}><h2>{heading_html(h)}</h2><div class="body">{render(c, ctx)}</div></section>'

    def role_html(h, attrs, c):
        """A stats strip, abstract, summary or references list: full width, where it is in the file."""
        if attrs["role"] == "stats":
            figures = "".join(
                f'<div class="stat">{icon_html(icon, ctx, "1em") if icon else ""}<b>{esc(v)}</b><span>{esc(label)}</span>'
                f"{trend_html(change, verdict)}</div>"
                for v, label, change, verdict, icon in parse_stats(c)
            )
            return f"<div{look(attrs, 'stats')}>{figures}</div>" if figures else ""
        if attrs["role"] == "abstract":
            return f"<div{look(attrs, 'abstract')}>{render(c, ctx)}</div>"
        if attrs["role"] == "references":
            return f"<div{look(attrs, 'refs')}><b>{esc(h)}</b>{render(c, ctx)}</div>"
        chunks = split_headings(c, 3)  # the summary: a banner, then a block for each ###
        banner = " ".join(chunks[0].split())
        blocks = "".join(
            f'<div class="block"><h3>{esc(head.strip())}</h3><div class="body">{render(text.strip(), ctx)}</div></div>'
            for head, text in zip(chunks[1::2], chunks[2::2])
        )
        parts = (f'<div class="banner">{inline(banner)}</div>' if banner else "") + (
            f'<div class="blocks">{blocks}</div>' if blocks else ""
        )
        return f"<div{look(attrs, 'summary')}>{parts}</div>" if parts else ""

    bands, run = [], []  # in file order: full-width parts, and runs of sections that share columns
    for item in items:
        if item[1]["role"] == "section" and not item[1]["wide"]:
            run.append(item)
            continue
        if run:
            bands.append(run)
            run = []
        bands.append(item)
    if run:
        bands.append(run)
    runs = [band for band in bands if isinstance(band, list)]
    if meta.get("split") and len(runs) != 1:
        raise PosterError(
            f"{md_path}: split chooses the columns of one band of sections, and this poster has {len(runs)}. "
            "Leave it out, and the columns of each band are balanced for you"
        )
    middle = ""
    for band in bands:
        if isinstance(band, tuple):
            middle += role_html(*band) if band[1]["role"] != "section" else sec(*band)
            continue
        asked = {attrs["cols"] for _, attrs, _ in band if attrs["cols"]}
        if len(asked) > 1:
            raise PosterError(
                f"{md_path}: the band of sections from '{band[0][0]}' asks for {' and '.join(map(str, sorted(asked)))} "
                "columns. Give cols= once, on any of its sections"
            )
        columns = columns_of(
            [(h, c, attrs) for h, attrs, c in band], asked.pop() if asked else count, meta.get("split"), md_path
        )
        cols = "".join(
            f'<div class="col">{"".join(sec(h, attrs, c) for h, c, attrs in column)}</div>' for column in columns
        )
        balanced = "" if meta.get("split") else " data-balance"  # the page script shares them out by height
        middle += f'<div class="cols"{balanced}>{cols}</div>'

    # minimum layout width, the script widens it until the content fits
    width = number(meta, "width", 1400 if orientation == "portrait" else 1800, md_path, least=400)
    paper = str(meta.get("paper", "a1")).lower()
    if paper not in PAPER_MM:
        raise PosterError(f"{md_path}: paper must be one of {', '.join(PAPER_MM)}")
    paper_mm = PAPER_MM[paper] if orientation == "portrait" else PAPER_MM[paper][::-1]
    # The paper's own height to width, rounded down: A paper is not exactly 1.4142, and a poster any
    # taller than its page prints a second, empty page
    ratio = math.floor(paper_mm[1] / paper_mm[0] * 10000) / 10000
    css = (
        CSS.replace("__VARS__", ctx.theme.css_variables())
        .replace("__W__", str(width))
        .replace("__H__", str(round(width * ratio)))
        .replace("__PAPER__", "{}mm {}mm".format(*paper_mm))
    )
    script = (
        SCRIPT.replace("__RATIO__", f"{ratio:.4f}")
        .replace("__MIN__", str(width))
        .replace("__PAPER_PX__", str(paper_mm[0] / 25.4 * 96))
    )
    faces, link = font_css(ctx.theme, meta.get("embed_fonts") or False, str(md_path))
    fonts = ctx.theme.fonts.get("stylesheet") if link else None
    ctx.stylesheet = fonts  # still linked, so the PDF gets its fonts put inside: see with_web_fonts
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
{f'<link rel="stylesheet" href="{esc(fonts)}">' if fonts else ""}
<style>{faces}{css}</style>
</head>
<body>
<div class="poster {orientation}{" fill-spread" if fill_mode == "spread" else ""}">
{header_html(meta, title, ctx, md_path)}
<main>
{middle}
{footer_html(meta.get("footer") or {}, ctx)}
</main>
</div>
<script>{script}</script>
</body>
</html>
"""
    return page, ctx


def header_html(meta, title, ctx, md_path):
    header = meta.get("header") or {}
    align = _choice(header, "align", ("centre", "left"), md_path)
    side = _choice(header, "logo", ("left", "right", "none"), md_path)
    logo = ctx.theme.logo_uri() if side != "none" else None
    classes = [f"align-{align}"] + ([f"logo-{side}"] if logo else [])
    subtitle = f'<div class="subtitle">{esc(meta["subtitle"])}</div>' if meta.get("subtitle") else ""
    byline = f'<div class="byline">{esc(meta["byline"])}</div>' if meta.get("byline") else ""
    picture = f'<img alt="Logo" src="{logo}">' if logo else ""
    return f'<header class="{" ".join(classes)}">{picture}<h1>{esc(title)}</h1>\n{subtitle}\n{byline}</header>'


def footer_html(footer, ctx):
    def text(key):
        value = footer.get(key)
        return inline(str(value)) if value not in (None, "") else ""

    logos = ""
    for path in footer.get("logos") or []:
        if not path.is_file():
            raise PosterError(f"{ctx.where}: footer logo not found: {path}")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        logos += f'<img alt="Logo" src="data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}">'
    qr = ""
    if footer.get("qr"):
        label = f"<span>{text('qr-label')}</span>" if footer.get("qr-label") else ""
        qr = f'<div class="fqr">{qr_svg(str(footer["qr"]), ctx.theme.colours["strong"], 96)}{label}</div>'
    info = [text("document"), f"Version {text('version')}" if text("version") else ""]
    docinfo = "".join(f"<span>{item}</span>" for item in info if item)
    # The credits the footer names, then those the icons used ask for, such as a CC BY icon's
    credits = list(dict.fromkeys([*(footer.get("credits") or []), *ctx.icons.credits()]))
    return (
        f'<footer><b class="fl">{text("left")}</b><span class="fc">{text("centre")}</span>'
        f'<span class="fr">{text("right")}</span>'
        + (f'<div class="logos">{logos}</div>' if logos else "")
        + qr
        + "</footer>"
        + (f'<div class="docinfo">{docinfo}</div>' if docinfo else "")
        + (f'<div class="credits">{" · ".join(inline(c) for c in credits)}</div>' if credits else "")
    )


def write_poster(
    source: Path,
    output: Path,
    runtime: Callable[[], Runtime],
    settings: dict | None = None,
    defaults: dict | None = None,
    pdf: bool | None = None,
    mermaid: dict | None = None,
):
    """Build the poster ``source`` into ``output``, and print its PDF when its settings or ``pdf`` ask.

    ``pdf`` (``--pdf`` or ``--no-pdf``) wins over the ``pdf`` setting. Returns the build state and the files written.
    """
    page, ctx = build(source, runtime, settings, defaults, mermaid)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    files = [output]
    wanted = ctx.settings.get("pdf") if pdf is None else pdf
    if wanted:
        target = wanted if isinstance(wanted, Path) else output.with_suffix(".pdf")
        print_pdf(ctx.runtime(), with_web_fonts(page, ctx), target)
        files.append(target)
    return ctx, files


def with_web_fonts(page: str, ctx) -> str:
    """The page with the web fonts it links put inside it, for its PDF: the container that prints it has no
    network. Without them, as when this computer is offline, the PDF has the fallback fonts."""
    if not ctx.stylesheet:
        return page
    faces = web_faces(ctx.stylesheet, ctx.where, instead="so the PDF has the fallback fonts")
    if faces is None:
        return page
    link = f'<link rel="stylesheet" href="{esc(ctx.stylesheet)}">\n'
    return page.replace(link, "", 1).replace("<style>", "<style>" + faces, 1)


def print_pdf(runtime: Runtime, page: str, pdf: Path) -> None:
    """Print a poster page to a one-page PDF at ``pdf``, with the Chromium of the tool container.

    The page sets its own paper size and scales itself to it, so the PDF is what Chrome's print dialogue
    makes with no margins and background graphics on. The container has no network, so a web font the page
    only links is replaced by its fallback: :func:`with_web_fonts` puts them inside first.
    """
    with tempfile.TemporaryDirectory(prefix="techwright-poster-") as folder:
        work = Path(folder)
        source, output = work / "poster.html", work / "poster.pdf"
        source.write_text(page, encoding="utf-8")
        runtime.run(
            ["node", TOOLS / "poster_pdf.js", source, output, PUPPETEER],
            mounts=[Mount(work, writable=True), Mount(TOOLS)], workdir=work,
            env={"NODE_PATH": "/opt/node/node_modules"}, timeout=PDF_TIMEOUT,
        )  # fmt: skip
        if not output.is_file() or not output.read_bytes().startswith(b"%PDF"):
            raise PosterError(f"Chromium wrote no PDF for {pdf}")
        pdf.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output, pdf)
