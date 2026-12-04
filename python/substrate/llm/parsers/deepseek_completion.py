"""Positive completion evidence for the rebuild DeepSeek delivery adapter."""
import json
import re
from selenium.common.exceptions import WebDriverException
from parser_base import DONE_MARKER, _KNOWN_ACTIONS, height_says_incomplete
from .panel_action_shape import attached_refs
from . import deepseek_parser as native
from .action_spellings import invalid_constant, normalize, unique


PLACEHOLDER = '[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
_READ = {'read_file', 'read_function', 'list_files', 'list_scene', 'search_project',
         'ask_librarian', 'gather_context', 'find_symbol_usages', 'analyze_rename'}
# Completion is not permission to execute. A complete write proposal still goes
# through the ordinary parser, validation, preview and confirmation pipeline.
_FRAMED = _READ | _KNOWN_ACTIONS
# For wrapped prose: require the text actually present in layout to match the
# extraction and glyph ranges to account for the height (no empty virtual region).
_WRAPPED = native._BLOCKS_JS + """
const blocks=__answerBlocks(), el=blocks[blocks.length-1];
if (!el || el.childElementCount>1024) return false;
const norm=s=>s.replace(/\\s+/g,' ').trim();
let visible=norm(el.innerText), expected=norm(arguments[0]);
const raw=arguments[1], explained=[];
// The real action panel includes a toolbar. JS_EXTRACT concatenates its text,
// while innerText inserts separators. Prove the same exact code and toolbar,
// and account for their bounded layout rather than discarding arbitrary text.
if (raw) {
    const panels=el.querySelectorAll('div.md-code-block');
    if (panels.length>16) return false;
    for (const panel of panels) {
        const pres=panel.querySelectorAll('pre'), banners=panel.querySelectorAll('.md-code-block-banner-wrap');
        if (pres.length!==1 || banners.length!==1) continue;
        const pre=pres[0], banner=banners[0];
        if (pre.textContent.trim()!==raw.trim()) continue;
        if (explained.length || norm(pre.innerText)!==norm(raw)
            || banner.querySelector('span')?.textContent.trim()!==arguments[2]) return false;
        const projection=norm(banner.textContent+' '+raw), actual=norm(panel.innerText);
        if (!projection || expected.split(projection).length!==2 || visible.split(actual).length!==2) return false;
        const p=panel.getBoundingClientRect(), b=banner.getBoundingClientRect(), c=pre.getBoundingClientRect();
        const css=getComputedStyle(pre), pad=parseFloat(css.paddingTop)+parseFloat(css.paddingBottom);
        const line=parseFloat(css.lineHeight)||1.6*parseFloat(css.fontSize);
        if (!(p.width>0 && b.height>0 && b.height<=48 && c.height>0 && pad<=48 && line<=64)
            || Math.abs(p.top-b.top)>8 || Math.abs(b.bottom-c.top)>8 || Math.abs(p.bottom-c.bottom)>8
            || pre.scrollHeight>pre.clientHeight+2) return false;
        const walker=document.createTreeWalker(pre,NodeFilter.SHOW_TEXT), ranges=[];
        let node, count=0;
        while(node=walker.nextNode()) {
            if (++count>2048) return false;
            const range=document.createRange(); range.selectNodeContents(node);
            for(const r of range.getClientRects()) {
                if (ranges.length>=4096) return false;
                if(r.width && r.height) ranges.push([r.top,r.bottom]);
            }
        }
        let edge=c.top, covered=0;
        for(const [top,bottom] of ranges.sort((a,b)=>a[0]-b[0])) {
            if (top-edge>32) return false;
            covered+=Math.max(0,bottom-Math.max(top,edge)); edge=Math.max(edge,bottom);
        }
        if (!covered || c.height>covered+pad+line) return false;
        expected=expected.replace(projection,norm(raw)); visible=visible.replace(actual,norm(raw));
        explained.push([p.top,p.bottom]);
    }
}
if (visible!==expected && !(raw && visible===norm(arguments[0].replace(raw,()=> arguments[2]+' '+raw)))) {
    // JS_EXTRACT adds markers to lists; Chromium's innerText may omit them.
    // Prove both projections from the same actual items. Never strip a number
    // out of arbitrary prose (it could be part of the answer).
    const plain=[], numbered=[]; let items=0;
    if (raw || el.childNodes.length>512) return false;
    for (const block of el.childNodes) {
        if (block.nodeType===1 && ['OL','UL'].includes(block.tagName)) {
            let index=0;
            for (const li of block.children) {
                if (++items>512 || li.tagName!=='LI' || li.querySelector('ol,ul')) return false;
                const part=li.innerText; plain.push(part);
                numbered.push((block.tagName==='UL'?'• ': (++index)+'. ')+part);
            }
        } else {
            const part=block.nodeType===3?block.textContent:block.innerText||'';
            plain.push(part); numbered.push(part);
        }
    }
    if (!items || norm(plain.join(' '))!==visible || norm(numbered.join(' '))!==expected) return false;
}
const box=el.getBoundingClientRect(), walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
const rows=explained; let node,n=0;
while(node=walker.nextNode()) {
    if (++n>2048) return false;
    if (!node.textContent.trim()) continue;
    const range=document.createRange(); range.selectNodeContents(node);
    for(const r of range.getClientRects()) {
        if (rows.length>=4096) return false;
        if (r.width && r.height) rows.push([r.top,r.bottom]);
    }
}
let edge=box.top, covered=0;
for(const [top,bottom] of rows.sort((a,b)=>a[0]-b[0])) {
    if(top-edge>64) return false;
    covered+=Math.max(0,bottom-Math.max(top,edge)); edge=Math.max(edge,bottom);
}
return box.height>0 && covered>=0.65*box.height && box.bottom-edge<=64;
"""


def complete(driver, frame):
    text = frame.get('text') or ''
    raw = frame.get('actionRaw')
    if frame.get('error') or not text or len(text)>200000:
        return False
    material = text
    if raw is not None:
        if not isinstance(raw,str) or len(raw)>30000 or text.count(PLACEHOLDER)!=1:
            return False
        try:
            material_raw=raw.lstrip()
            decoder=json.JSONDecoder(object_pairs_hook=unique, parse_constant=invalid_constant)
            action,end=decoder.raw_decode(material_raw)
            normalize(action)
        except (ValueError,RecursionError):return False
        if not isinstance(action,dict) or not isinstance(action.get('action'),str) or action['action'] not in _FRAMED:
            return False
        # Reference bodies must be inside this exact <pre> block. A completed
        # body may follow the JSON in the block, but never in rendered prose.
        # The ordinary terminal marker is outside the site's code <pre>, so
        # provide it only to the shape check when it is separately visible.
        tail=material_raw[end:].strip()
        has_refs=bool(re.search(r'"(?:content_ref|search_ref|replace_ref)"\s*:', material_raw[:end]))
        if has_refs:
            check_tail=tail if tail.rstrip().endswith(DONE_MARKER) else tail+'\n'+DONE_MARKER
            if not tail or not attached_refs(material_raw[:end],check_tail):
                return False
        elif tail:
            return False
        material=text.replace(PLACEHOLDER,raw)
        text=text.replace(PLACEHOLDER,'').rstrip()
    marker = text.rstrip().rsplit('\n',1)[-1].strip()
    # innerText is plain, but JS_EXTRACT preserves Markdown emphasis. Require
    # the entire last line and a matching wrapper, never a quoted substring.
    if marker != DONE_MARKER and not any(marker == f'[{tag}]{DONE_MARKER}[/{tag}]' for tag in ('code','b','i')):
        return False
    if not height_says_incomplete(material,frame.get('blockHeight')):
        return True
    # Only remove formatting emitted by JS_EXTRACT (literal brackets are escaped there).
    visible=re.sub(r'\[/?(?:b|i|code|font_size(?:=20)?)\]', '', frame['text'])
    visible=visible.replace(PLACEHOLDER,raw or '').replace('[lb]','[').replace('[rb]',']')
    try:return driver.execute_script(_WRAPPED,visible,raw,frame.get('actionLabel') or 'agent_action') is True
    except WebDriverException:return False
