"""A bounded static slice for module assignments. Never import or evaluate source."""
import ast
from collections import Counter
import symtable

from .contracts import digest


def _written(tree):
    """Names with a single direct assignment. Ignore uncertain rebindings."""
    count = Counter()
    assigned = {}
    ambiguous = set()
    for node in tree.body:
        if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            count[node.name] += 1
        elif isinstance(node,(ast.ImportFrom,ast.Import)):
            for item in node.names:
                count[item.asname or item.name.split('.')[0]] += 1
                if item.name=='*':
                    ambiguous.add('*')
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets = node.targets if isinstance(node,ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target,ast.Name) and len(targets)==1 and node.value is not None:
                    count[target.id] += 1
                    assigned[target.id] = node
                else:
                    ambiguous.update(n.id for n in ast.walk(target) if isinstance(n,ast.Name))
        else:
            ambiguous.update(n.id for n in ast.walk(node) if isinstance(n,ast.Name)
                             and isinstance(n.ctx,(ast.Store,ast.Del)))
    for node in ast.walk(tree):
        if isinstance(node,ast.Global):
            ambiguous.update(node.names)
    ambiguous.update(k for k in count if count[k]!=1)
    return ({k:v for k,v in assigned.items() if k not in ambiguous and '*' not in ambiguous},
            ambiguous)


def _tables(code):
    top = symtable.symtable(code,'<analysis>','exec')
    stack,scopes = [top],{}
    while stack:
        current = stack.pop()
        stack.extend(current.get_children())
        key = (current.get_name(),current.get_lineno())
        scopes[key] = current if key not in scopes else None
    return scopes


def collect(trees,sources,functions,aliases):
    """Return opaque fingerprints, candidate data edges and explicit limitations."""
    definitions,values,edges,missing = {},{},set(),[]
    blocked = {}
    for module,tree in trees.items():
        found,unknown = _written(tree)
        blocked[module] = unknown
        if unknown:
            missing.append([module,0,'ambiguous_module_binding'])
        for name,node in found.items():
            key = 'global:'+module+'.'+name
            definitions[key] = (module,node)
            values[key] = digest(ast.dump(node,include_attributes=False))
    if not values:
        return values,edges,missing

    def scan(module,destination,body,scope):
        stack = list(body)
        while stack:
            node = stack.pop()
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                continue
            if isinstance(node,(ast.Lambda,ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)):
                missing.append([destination,node.lineno,'deferred_scope'])
                continue
            stack.extend(ast.iter_child_nodes(node))
            if not isinstance(node,(ast.Name,ast.Attribute)) or not isinstance(node.ctx,ast.Load):
                continue
            suffix = []
            while isinstance(node,ast.Attribute):
                suffix.append(node.attr)
                node = node.value
            if not isinstance(node,ast.Name):
                continue
            root = node.id
            if root in blocked[module] or '*' in blocked[module]:
                continue
            if scope is not None:
                try:
                    if not scope.lookup(root).is_global():
                        continue
                except KeyError:
                    continue
            prefix = aliases.get((module,root),module+'.'+root)
            source = 'global:'+'.'.join([prefix,*reversed(suffix)])
            if source in values:
                edges.add((source,destination,'binding'))

    for key,(module,node) in definitions.items():
        scan(module,key,[node.value],None)
    tables = {}
    for key,(module,parent,owner,fn) in functions.items():
        if module not in tables:
            try:
                tables[module] = _tables(sources[module])
            except (SyntaxError,ValueError,RecursionError,OverflowError):
                tables[module] = {}
        scope = tables[module].get((fn.name,fn.lineno))
        if scope is None:
            missing.append([key,fn.lineno,'unresolved_scope'])
            continue
        scan(module,key,fn.body,scope)
        defaults = fn.args.defaults+[v for v in fn.args.kw_defaults if v is not None]
        if defaults and module==parent:
            scan(module,key,defaults,None)
        elif defaults:
            missing.append([key,fn.lineno,'nested_default'])
    return values,edges,missing
