"""Conservative local call and data graph. Parsing never imports the target."""
import ast
from collections import defaultdict

from .contracts import digest, label, keys, require
from .module_values import collect as module_values

KINDS = ('input','output','log','state')


def _cycles(graph):
    # Iterative Kosaraju avoids recursion on long chains.
    reverse = defaultdict(set)
    for node, successors in graph.items():
        for other in successors:
            reverse[other].add(node)
    visited, finished = set(), []
    for start in sorted(graph):
        stack = [(start,False)]
        while stack:
            node, leaving = stack.pop()
            if leaving:
                finished.append(node)
            elif node not in visited:
                visited.add(node)
                stack.append((node,True))
                stack.extend((v,False) for v in graph[node])
    visited.clear()
    groups = []
    for node in reversed(finished):
        stack, group = [node], []
        while stack:
            current = stack.pop()
            if current not in visited:
                visited.add(current)
                group.append(current)
                stack.extend(reverse[current])
        if len(group)>1 or node in graph[node]:
            groups.append(sorted(group))
    return sorted(groups)


def _python(sources):
    functions, aliases, unknown, blocked = {}, {}, [], set()
    trees = {}

    def index(module, parent, body, owner=None):
        for node in body:
            name = getattr(node,'name','')
            path = parent+'.'+name
            if isinstance(node,ast.ClassDef):
                index(module,path,node.body,path)
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                if path in functions:
                    blocked.add(path)
                functions[path] = module, parent, owner, node
                index(module,path,node.body)
            if parent == module:
                if isinstance(node,ast.Import):
                    for item in node.names:
                        first = item.name.split('.')[0]
                        aliases[module,item.asname or first] = item.name if item.asname else first
                if isinstance(node,ast.ImportFrom):
                    for item in node.names:
                        base = module.split('.')[:-node.level] if node.level else []
                        aliases[module,item.asname or item.name] = '.'.join(
                            v for v in (*base,node.module,item.name) if v)
    for module,code in sources.items():
        require(type(code) is str and len(code)<=1_000_000, 'invalid source')
        try:
            tree = ast.parse(code)
            index(module,module,tree.body)
            trees[module] = tree
        except (SyntaxError,RecursionError,ValueError):
            unknown.append([module,0,'parse'])
    edges = set()
    for caller,(module,parent,owner,fn) in functions.items():
        if fn.decorator_list or caller in blocked:
            unknown.append([caller,fn.lineno,'decorated_or_redefined'])
        names = {a.arg for a in (*fn.args.args,*fn.args.posonlyargs,*fn.args.kwonlyargs)}
        stack = list(fn.body)
        calls = []
        while stack:
            node = stack.pop()
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
                if isinstance(node,ast.Lambda):
                    unknown.append([caller,node.lineno,'lambda'])
                continue
            if isinstance(node,ast.Name) and isinstance(node.ctx,ast.Store):
                names.add(node.id)
            if isinstance(node,ast.Call):
                calls.append(node)
            stack.extend(ast.iter_child_nodes(node))
        for call in calls:
            target = call.func
            chain = []
            while isinstance(target,ast.Attribute):
                chain.insert(0,target.attr)
                target = target.value
            options = []
            if isinstance(target,ast.Name):
                name = target.id
                if owner and name in ('self','cls') and chain:
                    options = ['.'.join([owner,*chain])]
                elif name not in names:
                    if (module,name) in aliases:
                        options = ['.'.join([aliases[module,name],*chain])]
                    elif not chain:
                        options = [scope+'.'+name for scope in (caller, parent if not owner else module, module)]
            matches = [x for x in options if x in functions and x not in blocked]
            if matches:
                # Edges point from dependency to consumer, so changes flow forward.
                edges.add((matches[0],caller,'static'))
            else:
                unknown.append([caller,call.lineno,'dynamic_or_external'])
    bindings,reads,issues = module_values(trees,sources,functions,aliases)
    return set(functions),edges|reads,unknown+issues,bindings


ANALYZERS = {'python':_python}


def analyze(sources, observations=(), *, language='python'):
    """Observations are trusted, explicit provenance events with opaque field IDs."""
    require(isinstance(sources,dict) and 1<=len(sources)<=128,'invalid modules')
    for key in sources:
        label(key)
    if language not in ANALYZERS:
        return dict(version=1,nodes=[],edges=[],cycles=[],unknown=[['language',0,'unsupported']],
                    status='UNASSESSED')
    nodes,edges,unknown,bindings = ANALYZERS[language](sources)
    for i,event in enumerate(observations):
        require(i<8192,'too many events')
        keys(event,('function','reads','writes'),('caller',))
        fn = event['function']
        require(fn in nodes,'unresolved event function')
        if 'caller' in event:
            require(event['caller'] in nodes,'unresolved caller')
            edges.add((fn,event['caller'],'observed'))
        for direction in ('reads','writes'):
            require(type(event[direction]) is list and len(event[direction])<=128,'invalid event')
            for ref in event[direction]:
                require(type(ref) is str and ':' in ref,'invalid data reference')
                kind,key = ref.split(':',1)
                require(kind in KINDS,'unknown data kind')
                label(key)
                edges.add((ref,fn,'read') if direction=='reads' else (fn,ref,'write'))
    graph = {node:set() for node in nodes|bindings.keys()}
    for src,dst,_ in edges:
        graph.setdefault(src,set()).add(dst)
        graph.setdefault(dst,set())
    cycles = _cycles(graph)
    return dict(version=1,source_id=digest(sources),nodes=sorted(graph),bindings=bindings,
                edges=[list(e) for e in sorted(edges)],cycles=cycles,unknown=sorted(unknown),
                status='PARTIAL' if unknown or cycles else 'STATIC_CANDIDATE')


def impact(graph, changed):
    reached = set(changed)
    require(reached and reached.issubset(graph['nodes']),'unknown changed node')
    adjacency = defaultdict(set)
    for src,dst,_ in graph['edges']:
        adjacency[src].add(dst)
    pending = list(reached)
    while pending:
        for node in adjacency[pending.pop()]:
            if node not in reached:
                reached.add(node)
                pending.append(node)
    return dict(affected=sorted(reached),status=graph['status'],
                unresolved=len(graph['unknown']),cycles=[c for c in graph['cycles'] if reached.intersection(c)])

class _Skeleton(ast.NodeTransformer):
    """Remove function bodies for module/class binding comparisons."""
    def visit_FunctionDef(self,node):
        return None
    visit_AsyncFunctionDef = visit_FunctionDef


def _definitions(sources):
    definitions,environment,ambiguous = {},{},set()
    def visit(scope,body):
        for node in body:
            if not isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                continue
            key = scope+'.'+node.name
            if not isinstance(node,ast.ClassDef):
                if key in definitions:
                    ambiguous.add(key)
                if node.decorator_list:
                    ambiguous.add(key)
                definitions[key] = digest(ast.dump(node,include_attributes=False))
            visit(key,node.body)
    for module,source in sources.items():
        tree = ast.parse(source)
        visit(module,tree.body)
        environment[module] = digest(ast.dump(_Skeleton().visit(tree),include_attributes=False))
    return definitions,environment,ambiguous


def changes(before,after, *, previous=(), current=()):
    """Report two-sided impact. Never project empirical edges into a new build."""
    old = analyze(before,previous)
    new = analyze(after,current)
    base = dict(before=old['source_id'],after=new['source_id'])
    if any(row[2]=='parse' for row in old['unknown']+new['unknown']):
        return dict(**base,status='UNASSESSED',reason='parse')
    try:
        a,scope_a,uncertain_a = _definitions(before)
        b,scope_b,uncertain_b = _definitions(after)
    except (ValueError,RecursionError,SyntaxError):
        return dict(**base,status='UNASSESSED',reason='parse')
    changed = sorted(k for k in a.keys()&b.keys() if a[k]!=b[k])
    removed,added = sorted(a.keys()-b.keys()),sorted(b.keys()-a.keys())
    context = sorted(m for m in scope_a.keys()|scope_b.keys() if scope_a.get(m)!=scope_b.get(m))
    ambiguous = sorted(uncertain_a|uncertain_b)
    def side(graph,names):
        if not names:
            return dict(affected=[],status=graph['status'],unresolved=len(graph['unknown']),cycles=[])
        return impact(graph,names)
    bindings = sorted(k for k in old['bindings'].keys()|new['bindings'].keys()
                      if old['bindings'].get(k)!=new['bindings'].get(k))
    prior = side(old,changed+removed+[k for k in bindings if k in old['bindings']])
    proposed = side(new,changed+added+[k for k in bindings if k in new['bindings']])
    partial = context or ambiguous or old['status']=='PARTIAL' or new['status']=='PARTIAL'
    return dict(**base,status='PARTIAL' if partial else 'STATIC_CANDIDATE',
                modified=changed,removed=removed,added=added,module_changes=context,
                bindings=bindings,ambiguous=ambiguous,previous=prior,current=proposed,
                observed_after=any(k in ('observed','read','write') for _,_,k in new['edges']))


def candidate_impact(sources,previous,source_sha,candidate):
    """Only an exact, unique UTF-8 match can bind source text to a file candidate."""
    from hashlib import sha256
    if not sources:
        return dict(status='UNASSESSED',reason='source_unavailable')
    matches = [k for k,v in sources.items() if sha256(v.encode('utf8')).hexdigest()==source_sha]
    if len(matches)!=1:
        return dict(status='UNASSESSED',reason='ambiguous_source')
    try:
        code = candidate.decode('utf8')
    except UnicodeDecodeError:
        return dict(status='UNASSESSED',reason='unsupported_encoding')
    if len(code)>1_000_000:
        return dict(status='UNASSESSED',reason='size')
    return changes(sources,{**sources,matches[0]:code},previous=previous)
