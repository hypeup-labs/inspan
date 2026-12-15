"""Hidden world, part 7: the state changes a request or event makes, as plain data.

An op is a JSON list whose first item names it. apply(S, ops) changes S in place and records the new values in
its history. Requests the agent should decline carry no ops.
"""
from .features import FEATURES, module_of, surface_texts
from .rules import ALL_RULES, LATER_DERIVED, R, snapshot


def _set_rule(S, key, value):
    promo = active_promo(S)
    if promo and key in promo['before']:      # a normal-value change during a promotion lands when it ends
        promo['after'][key] = value
        return
    S['rules'][key] = value


def active_promo(S):
    for code in S['promo_active']:
        return S['promos'][code]
    return None


def apply(S, ops):
    for op in ops:
        name, args = op[0], op[1:]
        if name == 'set':
            _set_rule(S, *args)
        elif name == 'add_rule':              # a new base rule, or a new derived rule with its formula tag
            key, value = args
            if key in LATER_DERIVED:
                S['formula'][key] = value
            else:
                S['rules'][key] = value
        elif name in ('formula', 'link'):
            key, tag = args
            S['fixed'].pop(key, None)
            S['formula'][key] = tag
        elif name == 'fix':
            key, value = args
            S['formula'][key] = None
            S['fixed'][key] = value
        elif name == 'unlink':                # a linked base rule gets a plain value again
            key, value = args
            S['formula'].pop(key, None)
            S['rules'][key] = value
        elif name == 'flag':
            S['flags'][args[0]] = args[1]
        elif name == 'contract':
            S['contract'][args[0]] = args[1]
        elif name == 'settings':
            group, key = args
            if key not in S['settings'][group]:
                S['settings'][group].append(key)
        elif name == 'live':
            if args[0] not in S['live']:
                S['live'].append(args[0])
            home = FEATURES[args[0]]['module']
            if home in S['renamed']:          # a module a request renamed keeps receiving its new features
                S['module'][args[0]] = S['renamed'][home]
        elif name == 'rename_module':
            old, new = args
            for fn in S['live']:
                if module_of(S, fn) == old:
                    S['module'][fn] = new
            S['renamed'][old] = new
        elif name == 'report':
            if args[0] not in S['reports']:
                S['reports'].append(args[0])
        elif name == 'copy':
            key, tid = args
            S['copy'][key] = tid
            if key in S['gone']:
                S['gone'].remove(key)
        elif name == 'uncopy':
            S['copy'].pop(args[0], None)
            if args[0] not in S['gone']:
                S['gone'].append(args[0])
        elif name == 'notify':
            S['notify'][args[0]] = args[1]
        elif name == 'move':
            fn, module = args
            S['module'][fn] = module
        elif name == 'promo_start':
            code, values = args
            S['promos'][code] = {'before': {k: S['rules'][k] for k in values}, 'after': {}}
            S['promo_active'].append(code)
            S['rules'].update(values)
        elif name == 'promo_end':
            code = args[0]
            p = S['promos'][code]
            for k, old in p['before'].items():
                S['rules'][k] = p['after'].get(k, old)
            S['promo_active'].remove(code)
        elif name == 'month':
            S['month'] = args[0]
        else:
            raise ValueError(f'unknown op {name}')
    return snapshot(S, surface_texts(S))


def prepare(S):
    """Fields ops need that the initial state does not carry."""
    S.setdefault('promos', {})
    S.setdefault('promo_active', [])
    S.setdefault('gone', [])
    S.setdefault('renamed', {})
    return S


def value_text(key, S):
    return f'{R(S, key):,}{ALL_RULES[key][2]}'
