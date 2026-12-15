#!/usr/bin/env python3
"""Compile evidence-linked apparatus and workflow specifications to editable SVG."""

import argparse
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import schematic


NODE_KINDS = {'component', 'instrument', 'junction', 'input', 'output', 'step', 'decision', 'milestone'}
MEDIUMS = {'material', 'signal', 'energy'}
MEDIUM_BY_KIND = {'material_flow': 'material', 'signal_flow': 'signal', 'energy_flow': 'energy', 'return_flow': 'material'}
PRECEDENCE = {'sequence', 'dependency'}
STYLES = {
    'material_flow': ('arrow', '#165C69', False, 'Material flow'),
    'signal_flow': ('arrow', '#663E78', True, 'Signal or data'),
    'energy_flow': ('arrow', '#97561D', False, 'Energy transfer'),
    'return_flow': ('arrow', '#165C69', True, 'Material return'),
    'physical_connection': ('none', '#566371', False, 'Physical connection'),
    'sequence': ('arrow', '#2E567E', False, 'Step order'),
    'dependency': ('arrow', '#404E71', True, 'Dependency'),
    'feedback': ('arrow', '#913F55', True, 'Workflow feedback'),
}


def indexed(rows, label):
    table = {row['id']: row for row in rows}
    if len(table) != len(rows):
        raise ValueError(f'duplicate {label} identifier')
    return table


def evidence_links(obj, inventory):
    refs = obj.get('evidence')
    if not isinstance(refs, list) or not refs or any(ref not in inventory for ref in refs):
        raise ValueError(f'{obj["id"]}: give a nonempty list of known evidence IDs')
    return refs


def assembly_frames(assemblies, nodes, inventory):
    """Describe evidenced containment independently of stage and flow membership."""
    records = {key: {**frame, 'subassemblies': [], 'components': []} for key, frame in assemblies.items()}
    boxes = {key: schematic.box(frame) for key, frame in assemblies.items()}
    title_bounds = {}
    parent_by_id = {}
    for key, frame in assemblies.items():
        evidence_links(frame, inventory)
        label = frame['label']
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f'{key}: give the named assembly a visible title')
        x, y, width, height = boxes[key]
        title_width = schematic.estimated_width(label, 15)
        if width < title_width + 24 or height < 29:
            raise ValueError(f'{key}: the assembly frame is too small for its title')
        title_bounds[key] = (x + 9, y + 6, title_width + 7, 21)
        parent_by_id[key] = frame.get('parent')
        if frame.get('parent') is not None and frame['parent'] not in assemblies:
            raise ValueError(f'{key}: unknown assembly parent {frame["parent"]!r}')

    def contain(parent, key, box):
        if box == boxes[parent] or not schematic.contains(boxes[parent], box):
            raise ValueError(f'{key}: drawing box does not fit inside assembly {parent!r}')
        if schematic.overlaps(box, title_bounds[parent]):
            raise ValueError(f'{key}: drawing box obscures the label of assembly {parent!r}')

    ancestry = {}
    for key in assemblies:
        parents = []
        parent = parent_by_id[key]
        while parent is not None:
            if parent == key or parent in parents:
                raise ValueError(f'{key}: cycle in assembly containment')
            parents.append(parent)
            parent = parent_by_id[parent]
        ancestry[key] = parents
        if parents:
            records[parents[0]]['subassemblies'].append(key)
    for key, parent in parent_by_id.items():
        if parent is not None:
            contain(parent, key, boxes[key])
    for key, node in nodes.items():
        parent = node.get('assembly')
        if parent is None:
            continue
        if parent not in assemblies:
            raise ValueError(f'{key}: unknown component assembly {parent!r}')
        contain(parent, key, schematic.box(node))
        records[parent]['components'].append(key)

    ordered = sorted(assemblies, key=lambda key: len(ancestry[key]))
    return [{**assemblies[key], 'physical_assembly': True} for key in ordered], records


def node_graph(nodes, stages, inventory):
    drawing, ports = [], {}
    for key, node in nodes.items():
        evidence_links(node, inventory)
        if node['kind'] not in NODE_KINDS:
            raise ValueError(f'{key}: unknown node kind {node["kind"]!r}')
        stage = node.get('stage')
        if stage and (stage not in stages or not schematic.contains(schematic.box(stages[stage]), schematic.box(node))):
            raise ValueError(f'{key}: node box lies outside declared stage {stage!r}')
        port_table = indexed(node.get('ports', []), f'{key} port')
        locations = set()
        for port_id, port in port_table.items():
            evidence_links(port, inventory)
            if not re.fullmatch(r'[A-Za-z_][\w.-]*', port_id):
                raise ValueError(f'{key}: invalid port ID {port_id!r}')
            side, position = port['side'], schematic.number(port.get('position', 0.5), 'port position')
            if side not in schematic.PORTS or not 0 <= position <= 1:
                raise ValueError(f'{key}.{port_id}: choose a valid side and a position from zero to one')
            anchor = schematic.port(schematic.box(node), side, 0, position)
            if anchor in locations:
                raise ValueError(f'{key}: two ports occupy the same drawing position')
            if node['kind'] == 'decision' and position != 0.5:
                raise ValueError(f'{key}: use center-side ports on diamond decisions')
            if port.get('io') not in ('in', 'out', 'bidirectional') or port.get('medium') not in MEDIUMS:
                raise ValueError(f'{key}.{port_id}: declare port direction and material, signal or energy medium')
            locations.add(anchor)
            ports[(key, port_id)] = {**port, 'position': position, 'coordinate': anchor}
        label = node['label']
        number = node.get('number')
        if number is not None:
            lines = list(label) if isinstance(label, list) else [label]
            lines[0] = f'{number}. {lines[0]}'
            label = lines
        drawing.append({**node, 'label': label, 'shape': 'diamond' if node['kind'] == 'decision' else 'rect',
                        **({'group': stage} if stage else {})})
    return drawing, ports


def endpoint(value):
    if isinstance(value, str):
        return value, None
    return value['node'], value.get('port')


def edge_graph(links, nodes, ports, inventory):
    drawing, metadata, used = [], {}, set()
    warnings = []
    for key, link in links.items():
        evidence_links(link, inventory)
        kind = link['kind']
        if kind not in STYLES:
            raise ValueError(f'{key}: unknown link kind {kind!r}')
        edge = dict(link)
        infos = {}
        medium = MEDIUM_BY_KIND.get(kind)
        for direction in ('source', 'target'):
            node_id, port_id = endpoint(link[direction])
            if node_id not in nodes:
                raise ValueError(f'{key}: {direction} node {node_id!r} is missing')
            edge[direction] = node_id
            info = {'node': node_id}
            if port_id is not None:
                if kind not in MEDIUM_BY_KIND and kind != 'physical_connection':
                    raise ValueError(f'{key}: workflow links use step endpoints rather than apparatus interfaces')
                pair = (node_id, port_id)
                port = ports.get(pair)
                if port is None:
                    raise ValueError(f'{key}: unknown {direction} port {node_id}.{port_id}')
                expected = 'out' if direction == 'source' else 'in'
                if medium and (port['medium'] != medium or port['io'] not in (expected, 'bidirectional')):
                    raise ValueError(f'{key}: port {node_id}.{port_id} is incompatible with {medium} {expected}')
                edge[f'{direction}_port'], edge[f'{direction}_offset'] = port['side'], port['position']
                info.update(port=port_id, coordinate=port['coordinate'], port_medium=port['medium'])
                used.add(pair)
            elif medium or kind == 'physical_connection':
                warnings.append(f'{key}: {direction} has no named interface in the specification')
            infos[direction] = info
        a, b = infos['source'], infos['target']
        if kind == 'physical_connection' and a.get('port_medium') and b.get('port_medium') and a['port_medium'] != b['port_medium']:
            raise ValueError(f'{key}: named physical interfaces use different media')
        if kind in PRECEDENCE:
            a_node, b_node = nodes[a['node']], nodes[b['node']]
            first, second = a_node.get('number'), b_node.get('number')
            same_stage = a_node.get('stage') == b_node.get('stage')
            if kind == 'sequence' and same_stage and type(first) is int and type(second) is int and first > second:
                raise ValueError(f'{key}: numbered sequence runs backwards; use an evidenced feedback edge for a return')
        mark, stroke, dashed, label = STYLES[kind]
        if link.get('condition'):
            edge['label'] = ' · '.join(filter(None, [link.get('label'), link['condition']]))
        metadata[key] = {**link, 'source': a, 'target': b, 'medium': medium, 'directed': mark != 'none',
                         'visual_encoding': {'label': label, 'end': mark, 'stroke': edge.get('stroke', stroke), 'dashed': dashed}}
        drawing.append({**edge, 'dashed': dashed})
    return drawing, metadata, used, warnings


def precedence_order(nodes, edges):
    outgoing = defaultdict(list)
    ordered_edges = [edge for edge in edges if edge['kind'] in PRECEDENCE]
    active = {edge[end] for edge in ordered_edges for end in ('source', 'target')}
    incoming = {node: 0 for node in nodes if node in active}
    for edge in ordered_edges:
        a, b = edge['source'], edge['target']
        outgoing[a].append(b)
        incoming[b] += 1
    available = deque(key for key in incoming if incoming[key] == 0)
    linearized = []
    while available:
        a = available.popleft()
        linearized.append(a)
        for b in outgoing[a]:
            incoming[b] -= 1
            if incoming[b] == 0:
                available.append(b)
    if len(linearized) != len(incoming):
        blocked = [name for name in incoming if incoming[name]]
        raise ValueError(f'precedence contains a cycle through or upstream of {blocked}; model evidenced returns as feedback')
    return linearized


def annotate_ports(svg, nodes, ports, used, warnings, *, assemblies_enabled=False):
    layer = schematic.layer(svg, 'interfaces')
    audit = {}
    by_id = {element.get('id'): element for element in svg.iter() if element.get('id')}
    occupied = defaultdict(list)
    for key in nodes:
        for caption in by_id[key].iter(f'{{{schematic.SVG}}}text'):
            size = float(caption.get('font-size'))
            for line in caption:
                span = schematic.estimated_width(line.text, size)
                occupied[key].append((float(line.get('x')) - span/2 - 3, float(line.get('y')) - size,
                                      span + 6, 1.32 * size))
    for pair in used:
        px, py = ports[pair]['coordinate']
        occupied[pair[0]].append((px - 5, py - 5, 10, 10))
    for key, port in ports.items():
        node, port_id = key
        digest = hashlib.sha256(json.dumps([node, port_id]).encode()).hexdigest()[:16]
        graphic = f'figure-port-{digest}'
        entry = {**port, 'connected': key in used, 'svg_id': graphic if key in used else None}
        audit.setdefault(node, {})[port_id] = entry
        if key not in used:
            continue
        x, y = port['coordinate']
        g = schematic.add(layer, 'g', {'id': graphic, 'data-node': node, 'data-port': port_id,
                                       'data-evidence': ' '.join(port['evidence'])})
        schematic.add(g, 'circle', {'cx': x, 'cy': y, 'r': 3.3, 'fill': '#FFFFFF', 'stroke': '#2C4355', 'stroke-width': 1.4})
        if port.get('label'):
            dx, dy = schematic.PORTS[port['side']]
            anchor = 'end' if dx > 0 else 'start' if dx < 0 else 'middle'
            tx, ty = x - dx * 9, y - dy * 12 + (4 if dx else 0)
            span = schematic.estimated_width(port['label'], 11) + 4
            left = tx - {'end': span, 'start': 0, 'middle': span/2}[anchor]
            frame = schematic.box(nodes[node])
            rect = (left, ty - 11, span, 15)
            # Side labels slide along their own edge. Keep the connector and port fixed.
            shifts = (0, -22, 22, -30, 30) if dx and nodes[node]['kind'] != 'decision' else (0,)
            for shift in shifts:
                candidate = (left, ty + shift - 11, span, 15)
                if schematic.contains(frame, candidate) and not any(
                        schematic.overlaps(candidate, other) for other in occupied[node]):
                    ty += shift
                    rect = candidate
                    break
            else:
                warnings.append(f'{node}.{port_id}: check the interface caption and enlarge the component if needed')
            occupied[node].append(rect)
            schematic.add_text(g, tx, ty, port['label'], 11, anchor=anchor)
    for key, node in nodes.items():
        by_id[key].set('data-node-kind', node['kind'])
        if assemblies_enabled and node.get('assembly') is not None:
            by_id[key].set('data-assembly', node['assembly'])
    return audit


def compose(spec, base_dir):
    evidence = spec['evidence']
    stages = indexed(spec.get('stages', []), 'stage')
    nodes = indexed(spec['nodes'], 'node')
    links = indexed(spec['links'], 'link')
    assemblies = indexed(spec.get('assemblies', []), 'assembly')
    for stage in stages.values():
        evidence_links(stage, evidence)
    shapes, ports = node_graph(nodes, stages, evidence)
    physical_groups, hierarchy = assembly_frames(assemblies, nodes, evidence) if assemblies else ([], {})
    routes, metadata, used, warnings = edge_graph(links, nodes, ports, evidence)
    linearized = precedence_order(nodes, routes)
    rendering = {**spec, 'groups': [*stages.values(), *physical_groups], 'nodes': shapes, 'edges': routes,
                 'legend': spec.get('legend', True)}
    prior = schematic.KINDS
    try:
        schematic.KINDS = STYLES
        svg, geometry = schematic.compose(rendering, base_dir)
    finally:
        schematic.KINDS = prior
    port_evidence = annotate_ports(svg, nodes, ports, used, warnings, assemblies_enabled=bool(assemblies))
    audit = {'version': '1.0.0', 'evidence': geometry['evidence'], 'stages': stages, 'nodes': nodes,
             'interfaces': port_evidence, 'links': metadata, 'one_valid_precedence_order': linearized,
             'warnings': [*geometry['warnings'], *warnings]}
    if hierarchy:
        audit['assemblies'] = hierarchy
    return svg, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', type=Path)
    parser.add_argument('--svg', required=True, type=Path)
    parser.add_argument('--audit', required=True, type=Path)
    args = parser.parse_args()
    try:
        spec = json.loads(args.spec.read_text(encoding='utf-8-sig'))
        graph, audit = compose(spec, args.spec.resolve().parent)
        if len({args.spec.resolve(), args.svg.resolve(), args.audit.resolve()}) != 3:
            raise ValueError('spec, SVG and audit must use distinct paths')
        args.svg.parent.mkdir(parents=True, exist_ok=True)
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        ET.indent(graph, space='  ')
        ET.ElementTree(graph).write(args.svg, encoding='utf-8', xml_declaration=True)
        args.audit.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'svg': str(args.svg), 'warnings': audit['warnings']}, ensure_ascii=True))
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f'setup: {error}\n')


if __name__ == '__main__':
    main()
