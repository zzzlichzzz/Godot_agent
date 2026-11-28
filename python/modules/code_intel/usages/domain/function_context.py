"""A bounded function card from the same visible snapshot as the incoming references."""
from python.formats import gdscript


def _span(tokens, lines, first):
    """A dedent ends a function, except inside a continued expression or string."""
    def indent(n):
        line = lines[n-1]
        return len(line[:len(line)-len(line.lstrip(' \t'))].expandtabs(4))
    head = indent(first); depth = 0; last = first; previous = None
    for tok in tokens:
        n, value = tok['line'], tok['value']
        if n < first or tok['kind']=='newline': continue
        if n > last and depth == 0 and previous != '\\' and indent(n) <= head: break
        if tok['kind']=='symbol':
            if value in ('(', '[', '{'): depth += 1
            elif value in (')', ']', '}'): depth = max(0,depth-1)
        last = n + value.count('\n'); previous = value
    return last


def attach(result, entry, fn):
    source=entry['text']; lines=source.split('\n'); tokens=gdscript.tokenize(source)
    start=fn['line']; end=_span(tokens,lines,start)
    declarations=entry['declarations']
    members={d['name']:d for d in declarations if d['owner']==fn['owner'] and d['kind'] in
             ('variable','constant','signal','function','enum') and not start<=d['line']<=end}
    # Local declarations and arguments can shadow a field. Only explicit self
    # can disambiguate it. Do not resolve an arbitrary receiver by spelling.
    locals_={d['name'] for d in declarations if start<=d['line']<=end}
    body_tokens=[t for t in tokens if start<=t['line']<=end and t['kind']!='newline']
    locals_.update(t['value'] for i,t in enumerate(body_tokens) if i and body_tokens[i-1]['value']=='for')
    refs={r['start'] for r in entry['references'] if start<=r['line']<=end}
    found={}
    for i,t in enumerate(body_tokens):
        name=t['value']
        if t['start'] not in refs or name not in members: continue
        if i and body_tokens[i-1]['value']=='.':
            if i<2 or body_tokens[i-2]['value']!='self': continue
        elif name in locals_: continue
        d=members[name]
        found.setdefault(name,dict(name=name,kind=d['kind'],line=d['line'],definition=lines[d['line']-1].strip()[:240]))
    return dict(result,function_context=dict(start_line=start,end_line=end,body='\n'.join(lines[start-1:end]),members=list(found.values())))
