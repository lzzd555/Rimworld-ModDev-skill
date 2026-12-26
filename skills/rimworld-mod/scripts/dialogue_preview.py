"""Review a dialogue graph offline. Never executes game callbacks or project code."""
import argparse
import json
from pathlib import Path


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f'duplicate key: {key}')
        obj[key] = value
    return obj


def validate(data):
    def fields(obj, allowed, where):
        if not isinstance(obj, dict):
            raise ValueError(f'{where}: expected object')
        unknown = obj.keys() - allowed
        if unknown:
            raise ValueError(f'{where}: unknown fields {sorted(unknown)}')

    fields(data, {'nodes', 'scenes', 'languages'}, 'graph')
    nodes, scenes, languages = data['nodes'], data['scenes'], data['languages']
    if not (isinstance(nodes, dict) and nodes and isinstance(scenes, dict) and scenes
            and isinstance(languages, list) and languages and len(set(languages)) == len(languages)
            and all(isinstance(x, str) and x.strip() for x in languages)):
        raise ValueError('expected nodes, scenes and languages')

    def check_text(item, key):
        for lang in languages:
            line = item['text'].get(lang)
            if not isinstance(line, str) or not line.strip():
                raise ValueError(f'{key}: missing text for {lang}')

    for key, node in nodes.items():
        fields(node, {'speaker', 'text', 'next', 'choices', 'end'}, key)
        check_text(node, key)
        if not isinstance(node['speaker'], str) or not node['speaker'].strip():
            raise ValueError(f'{key}: missing speaker')
        if len({'next', 'choices', 'end'} & node.keys()) != 1:
            raise ValueError(f'{key}: choose one of next, choices, end')
        if 'end' in node and (not isinstance(node['end'], str) or not node['end'].strip()):
            raise ValueError(f'{key}: missing outcome')
        choices = node.get('choices', [])
        if not isinstance(choices, list) or 'choices' in node and not choices:
            raise ValueError(f'{key}: empty or invalid choices')
        for choice in choices:
            fields(choice, {'text', 'to', 'requires'}, f'{key} choice')
            check_text(choice, key)
            if 'requires' in choice and (not isinstance(choice['requires'], str) or not choice['requires'].strip()):
                raise ValueError(f'{key}: requires must name one scene flag')
        targets = [node['next']] if 'next' in node else [c['to'] for c in choices]
        for target in targets:
            if target not in nodes:
                raise ValueError(f'{key}: unknown target {target}')

    seen, taken, outcomes, visible = set(), set(), {}, {}
    for name, scene in scenes.items():
        fields(scene, {'start', 'flags'}, name)
        visible[name] = {}
        flags = scene.get('flags', [])
        if not isinstance(flags, list) or not all(isinstance(x, str) and x for x in flags):
            raise ValueError(f'{name}: invalid flags')
        pending, reachable, exits, incoming = [scene['start']], set(), set(), {}
        while pending:
            key = pending.pop()
            if key in reachable:
                continue
            reachable.add(key)
            node = nodes[key]
            if 'end' in node:
                exits.add(key)
            targets = [node['next']] if 'next' in node else []
            if 'choices' in node:
                visible[name][key] = []
            for i, choice in enumerate(node.get('choices', [])):
                if 'requires' not in choice or choice['requires'] in flags:
                    visible[name][key].append(i)
                    taken.add((key, i))
                    targets.append(choice['to'])
            for target in targets:
                incoming.setdefault(target, set()).add(key)
                pending.append(target)
        # Backward reachability permits repeatable questions but rejects trapped branches.
        pending, escapable = list(exits), set()
        while pending:
            key = pending.pop()
            if key not in escapable:
                escapable.add(key)
                pending.extend(incoming.get(key, ()))
        if reachable - escapable:
            raise ValueError(f'{name}: no exit from {sorted(reachable - escapable)}')
        outcomes[name] = sorted({nodes[k]['end'] for k in exits})
        seen.update(reachable)
    uncovered = [f'{key}[{i}]' for key in nodes for i, _ in enumerate(nodes[key].get('choices', []))
                 if (key, i) not in taken]
    if nodes.keys() - seen or uncovered:
        raise ValueError(f'uncovered nodes/choices: {sorted(nodes.keys() - seen) + uncovered}')
    return dict(reachableOutcomes=outcomes, visibleChoices=visible, gameTested=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('graph', type=Path)
    parser.add_argument('--out', type=Path, help='new offline HTML preview')
    args = parser.parse_args()
    try:
        data = json.loads(args.graph.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
        report = validate(data)
        if args.out:
            if args.out.suffix.lower() != '.html':
                raise ValueError('expected .html')
            template = Path(__file__).resolve().parents[1] / 'assets/dialogue.html'
            payload = json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')
            html = template.read_text(encoding='utf-8').replace('__GRAPH__', payload)
            with args.out.open('x', encoding='utf-8') as page:
                page.write(html)
        print(json.dumps(report, ensure_ascii=False))
    except (KeyError, ValueError, AttributeError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
