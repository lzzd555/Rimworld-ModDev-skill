"""Trace named resources across explicit providers. Read-only, no game or patch execution."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

# The bundled debug skill owns version selection, condition parsing and safe traversal.
loader = Path(__file__).resolve().parents[2] / 'rimworld-debug/scripts/content_load.py'
spec = importlib.util.spec_from_file_location('content_load', loader)
content = importlib.util.module_from_spec(spec)
spec.loader.exec_module(content)

PATH_FIELDS = ('texPath', 'wornGraphicPath', 'uiIconPath', 'graphicPath')
REF_FIELDS = {'xenotype': 'XenotypeDef', 'race': 'ThingDef', 'researchPrerequisite': 'ResearchProjectDef',
              'thingDef': 'ThingDef', 'pawnKind': 'PawnKindDef', 'hediff': 'HediffDef',
              'recipeUsers': 'ThingDef', 'researchPrerequisites': 'ResearchProjectDef',
              'recipes': 'RecipeDef', 'apparelRequired': 'ThingDef'}


def classify(state, enabled):
    if state in ('inactive', 'shadowed') or enabled is True:
        return state
    return 'conditional' if enabled is None else 'inactive'


def inventory(root, target, active, issues):
    if not root.is_dir():
        raise ValueError(f'missing root {root}')
    diagnostics = []
    identity, _ = content.metadata_for(root, target, diagnostics)
    state = 'selected'
    if active is not None:
        state = classify(state, content.package_id(identity) in active if identity else None)
    seen, uncertain = set(), set()
    roots, selection = content.select_roots(root, target, diagnostics, diagnostics, diagnostics, active)
    issues.extend(dict(item, provider=identity or root.name) for item in diagnostics)
    for entry in roots:
        directory = root / entry['relative']
        folder_state = classify(state, entry['enabled'])
        if not directory.resolve().is_relative_to(root):
            issues.append(content.issue('external_root', 'Skipped external directory', str(directory)))
            continue
        if (directory / 'Assets.zip').is_file():
            issues.append(content.issue('packed_content', 'Archive not decoded', str(directory)))
        for role in ('Defs', 'Patches', 'Languages', 'Textures'):
            folder = content.child_ci(directory, role)
            if not folder or not folder.is_dir():
                continue
            for path, _ in content.disk_files(folder, root, issues):
                if role != 'Textures' and path.suffix.lower() != '.xml':
                    continue
                if role == 'Textures' and path.suffix.lower() not in ('.png', '.dds', '.tga', '.jpg', '.jpeg'):
                    continue
                logical = path.relative_to(folder).as_posix()
                key = (role, logical)
                status = folder_state
                if key in seen and status != 'inactive':
                    status = 'shadowed'
                elif status == 'conditional':
                    uncertain.add(key)
                elif status == 'selected':
                    seen.add(key)
                    if key in uncertain:
                        status = 'conditional'
                source = dict(provider=identity or root.name, file=path.relative_to(root).as_posix(),
                              branch=selection['versionGroup'], state=status, conditions=entry['conditions'])
                yield role, path, logical, source


def refs(node, active):
    """Only explicit, typed edges. Ambiguous XML layouts stay out of the risk list."""
    if content.def_enabled(node, active) is not True:
        return
    if node.tag in REF_FIELDS and not len(node) and (node.text or '').strip():
        yield REF_FIELDS[node.tag], node.text.strip()
    for child in node:
        if node.tag == 'xenotypeChances' and child.tag != 'li' and content.def_enabled(child, active) is True:
            yield 'XenotypeDef', child.tag
        elif node.tag in REF_FIELDS and child.tag == 'li' and (child.text or '').strip() and content.def_enabled(child, active) is True:
            yield REF_FIELDS[node.tag], child.text.strip()
        yield from refs(child, active)


def discover(roots, target, query, active, limit):
    issues, records, translations, patches, textures = [], [], [], [], []
    providers, templates = defaultdict(list), defaultdict(list)
    for root in roots:
        for role, path, logical, source in inventory(root, target, active, issues):
            if role == 'Textures':
                textures.append((logical.rsplit('.', 1)[0], source))
                continue
            try:
                xml = ET.parse(path).getroot()
            except (OSError, ET.ParseError) as exc:
                issues.append(content.issue('invalid_xml', str(exc), str(path)))
                continue
            if role == 'Languages':
                translations.extend(dict(source, key=n.tag, text=n.text or '') for n in xml)
            elif role == 'Patches':
                patches.append((source, ET.tostring(xml, encoding='unicode').casefold()))
            elif xml.tag == 'Defs':
                for node in xml:
                    name = (node.findtext('defName') or '').strip()
                    template = node.get('Name')
                    status = classify(source['state'], content.def_enabled(node, active))
                    record = dict(source, state=status, type=node.tag, defName=name, template=template,
                                  parent=node.get('ParentName'), label=node.findtext('label') or '',
                                  requires={k: v for k, v in node.attrib.items() if k.lower().startswith('mayrequire')})
                    if template:
                        templates[template].append((record, node))
                    if name and node.get('Abstract', '').lower() != 'true':
                        providers[node.tag, name].append(record)
                    records.append((record, node))

    term = query.casefold()
    labels = [t for t in translations if term in t['key'].casefold() or term in t['text'].casefold()]
    names = {t['key'].split('.')[0] for t in labels if '.' in t['key']}

    def matches(record, node):
        return (record['defName'] in names or
                any(term in (record[k] or '').casefold() for k in ('defName', 'template', 'parent', 'label', 'file')) or
                any(term in (n.text or '').casefold() for n in node.iter() if n.tag in PATH_FIELDS))

    selected = [(r, n) for r, n in records if matches(r, n)]
    names.update(r['defName'] for r, _ in selected if r['defName'])
    names.discard('')
    labels = [t for t in translations if t['key'].split('.')[0] in names
              or term in t['key'].casefold() or term in t['text'].casefold()]
    terms = {term, *(name.casefold() for name in names)}
    patch_hits = [r for r, body in patches if any(t in body for t in terms)]
    hits, checks, keys, paths = [], [], set(), set()
    for record, node in selected:
        chain, visited = [], set()
        parent = record['parent']
        while parent:
            candidates = templates.get(parent, [])
            enabled = [(r, n) for r, n in candidates if r['state'] == 'selected']
            if record['state'] == 'selected' and enabled:
                candidates = enabled
            if parent in visited or len(candidates) != 1:
                issues.append(content.issue('parent_unresolved', parent, record['file']))
                break
            visited.add(parent)
            chain.append(candidates[0])
            parent = candidates[0][0]['parent']
        stats, images, research, recipes = {}, {}, [], []
        for origin, part in [*reversed(chain), (record, node)]:
            if origin['state'] == 'selected' and record['state'] == 'selected':
                for kind, name in refs(part, active):
                    key = (record['provider'], record['file'], record['defName'], kind, name)
                    if key in keys:
                        continue
                    keys.add(key)
                    sources = providers.get((kind, name), [])
                    count = sum(s['state'] == 'selected' for s in sources)
                    if count != 1:
                        checks.append(dict(consumer=record, reference=kind + ':' + name,
                                           selectedCount=count, candidates=sources[:limit]))
            for block in ('statBases', 'equippedStatOffsets'):
                group = part.find(block)
                if group is not None:
                    if group.get('Inherit', '').lower() == 'false':
                        stats[block] = {}
                    stats.setdefault(block, {}).update((n.tag, n.text) for n in group)
            for n in part.iter():
                if n.tag in PATH_FIELDS and n.text:
                    images.setdefault(n.tag, []).append(n.text.strip())
                    paths.add(n.text.strip().casefold())
                if n.tag in ('researchPrerequisite', 'researchPrerequisites'):
                    research.extend(t.strip() for t in n.itertext() if t.strip())
                if n.tag in ('recipeMaker', 'recipes', 'recipeUsers'):
                    recipes.append(n.tag)
        hits.append(dict(record, parentChain=[r for r, _ in chain], scalarCandidates=stats,
                         texturePaths=images, research=research, recipeFields=recipes))
    images, present = [], set()
    for stem, src in textures:
        path = stem.casefold()
        # Match exact paths, direction/body suffixes and folder graphics.
        prefixes = {path, *(path[:i] for i, char in enumerate(path) if char in '_/')}
        matched = paths.intersection(prefixes)
        if term in path or matched:
            images.append(dict(src, matches=sorted(matched)))
        if src['state'] == 'selected':
            present.update(matched)
    collisions = [dict(defKey=kind + ':' + name, sources=rows) for (kind, name), rows in providers.items()
                  if name in names and sum(r['state'] == 'selected' for r in rows) > 1]
    results = dict(definitions=hits, translations=labels, textures=images, patches=patch_hits,
                   missingTextureCandidates=sorted(paths - present),
                   referenceRisks=checks, duplicates=collisions, issues=issues)
    return dict(target=target, roots=[str(p) for p in roots], query=query,
                activeMods=sorted(active) if active is not None else None,
                evidence='Static candidates in supplied roots only. No patch execution or runtime checks.',
                counts={k: len(v) for k, v in results.items()},
                truncated=any(len(v) > limit for v in results.values()),
                **{k: v[:limit] for k, v in results.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', action='append', type=Path, required=True)
    parser.add_argument('--target', required=True, choices=['1.6', '1.7'])
    parser.add_argument('--query', required=True)
    parser.add_argument('--active-mods', type=Path)
    parser.add_argument('--limit', type=int, default=30)
    args = parser.parse_args()
    try:
        if not args.query.strip() or not 1 <= args.limit <= 500:
            raise ValueError('Expected a nonempty query and limit 1..500')
        active = content.read_active_mods(args.active_mods) if args.active_mods else None
        roots = list(dict.fromkeys(path.resolve() for path in args.root))
        result = discover(roots, args.target, args.query.strip(), active, args.limit)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, ET.ParseError, RuntimeError) as exc:
        print(json.dumps(dict(error=str(exc)), ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
