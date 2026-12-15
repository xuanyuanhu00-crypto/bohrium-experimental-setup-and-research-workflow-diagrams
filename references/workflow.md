# Setup and workflow workbench

## Runtime

The compilers use Python 3.9+ and the standard library. Export using Inkscape 1.x, `rsvg-convert` 2.x or CairoSVG 2.7+ with system Cairo. Use Poppler (`pdfinfo`, `pdftotext`, `pdffonts`, and `pdftoppm`) for independent PDF checks. Choose an installed font supporting the exact source labels and any CJK text. The editable SVG keeps labels as text. Camera-ready font embedding and color-profile compliance need inspection of the actual target format.

```sh
python3 /skills/weekly-skill/scripts/setup.py /app/work/setup.json --svg /app/output/setup.svg --audit /app/output/content-map.json
python3 /skills/weekly-skill/scripts/figure_io.py export /app/output/setup.svg --png /app/output/setup.png --pdf /app/output/setup.pdf --dpi 300 --audit /app/output/export-check.json
python3 /skills/weekly-skill/scripts/figure_io.py diff /app/work/original.svg /app/output/setup.svg --audit /app/output/edit-record.json
```

Set `title`, canvas `width` and `height` in user units, `width_mm`, optional `font`, `nodes`, `links`, and `evidence`. Optional `stages` have `id`, `label`, `x`, `y`, `w`, `h` and source `evidence`. Each node has stable `id`, `label`, box coordinates, `evidence`, and a `kind`: `component`, `instrument`, `junction`, `input`, `output`, `step`, `decision`, or `milestone`. It can also have `stage`, `number`, `font_size`, `fill` and `stroke`. Stage membership positions the node inside the declared box. Leave `number` absent when the source does not number this item. Preserve exact labels and units.

For a physical enclosure or subassembly, add an `assemblies` entry with `id`, `label`, `x`, `y`, `w`, `h`, and `evidence`. A child declares its immediate parent with `parent`; a component declares its immediate assembly with `assembly`. Arrange descendant frames and components inside the parent drawing box with room for the frame title. Leave an external component outside its enclosure. The tool draws editable nested outlines and records direct `subassemblies` and `components` for each assembly in the map. Physical containment follows the source and has its own visual treatment. Stages and evidenced flows retain their own semantics.

When a physical frame overlaps a stage title, the tool draws the stage caption as editable text in the foreground labels layer. It tries clear anchors around the stage and attaches the same stage ID and evidence to the caption. Review any clearance warning against the actual PNG or PDF and adjust the combined layout if needed.

An optional `ports` list describes specifically named interfaces. Each port has `id`, `side` (`left`, `right`, `top`, or `bottom`), normalized `position` from 0 to 1, `medium`, `io` (`in`, `out`, or `bidirectional`), and source `evidence`. `label` appears beside the port when specified. A link says `source` and `target` as node IDs or objects like `{"node":"collector","port":"inlet"}`. Connect to the declared port when a matching named one exists. The compiled figure marks each used port and retains its endpoint ID. A schematic can use node-level links when source interface labels are missing, with an audit warning for each such link.

Choose a link `kind` from `material_flow`, `signal_flow`, `energy_flow`, `return_flow`, `physical_connection`, `sequence`, `dependency`, or `feedback`. Source and destination refer to actual flow direction for apparatus flows. `return_flow` is a material return. `physical_connection` leaves the direction unspecified. `feedback` is a return in the research workflow and is distinct from ordinary precedence. An optional `label` or `condition` is rendered beside the route. `via` adds explicit waypoint pairs for parallel branches or returns, `source_port`/`target_port` can select a visual side for node-level links, and `label_at` sets an explicit label position. Named ports take precedence for placement. The helper preserves conditional or return text and uses a legend built from the actual links.

Each key in the `evidence` object has `source`, `locator`, `statement`, optional `version` and `sha256`. When the path resolves, the compiler records or verifies the source hash. Use original table or page locations for labels, connections and physical constraints. Inspect route and hierarchy warnings before delivery. Programmatic validation covers the drawing contract. A reviewer must still decide whether the material justifies each asserted connection and chronological relation.

Check the exported interface labels at the intended print size. A left or right caption can move vertically inside a rectangular component to clear its name. The connection dot stays on the documented port. If a warning remains, increase the available space or use an evidenced short label. Confirm that each label still identifies the correct interface.

## Minimal synthetic example

This invented classroom water-flow diagram demonstrates the interface. Save `note.txt` and `setup.json` in the same directory.

```text
In the fictional diagram, water leaves the source outlet and enters the collector inlet.
```

```json
{
  "title":"Water flow (synthetic example)","width":700,"height":305,"width_mm":150,
  "evidence":{"n":{"source":"note.txt","locator":"line 1","statement":"Water flows from the source outlet to the collector inlet."}},
  "nodes":[
    {"id":"source","label":"Source","kind":"input","x":60,"y":105,"w":180,"h":75,"evidence":["n"],
     "ports":[{"id":"outlet","side":"right","position":0.5,"medium":"material","io":"out","evidence":["n"]}]},
    {"id":"collector","label":"Collector","kind":"output","x":461,"y":105,"w":180,"h":75,"evidence":["n"],
     "ports":[{"id":"inlet","side":"left","position":0.5,"medium":"material","io":"in","evidence":["n"]}]}
  ],
  "links":[{"id":"water","source":{"node":"source","port":"outlet"},"target":{"node":"collector","port":"inlet"},"kind":"material_flow","label":"Water","evidence":["n"]}]
}
```

Run the first two commands using your example paths. The SVG arrow connects `source.outlet` to `collector.inlet`. The exported diagram contains both editable labels and a material-flow legend. The map for `water` cites `note.txt`, line 1. To reproduce a styling edit, keep the same IDs, revise one label and compare the two SVG sources. Review the same physical region in the actual renders.

## Rendered edit check

For a mixed apparatus and workflow drawing, check the independent assembly and stage maps. In a caption edit keep the port dots, line endpoints and direction unchanged. An actual connection correction must also update the structured endpoints and evidence.

Before touching the source, record the requested object IDs and tight allowed regions on the original preview. Use fractions of the full canvas from its top left in the order left, top, right, bottom. Include room for the new label. For a single live text run, this example illustrates the interface on a synthetic drawing with the given ID and wording. Replace the ID, content, region and evidence locator with the actual work order.

```sh
python3 /skills/weekly-skill/scripts/edit_proof.py original.svg --id source --replace "Source tank" "Water tank" --region 0.08 0.39 0.345 0.54 --evidence "work order, local correction" --out /app/work/rev-01
```

For an existing revised copy, use `--candidate revised.svg` in place of `--replace OLD NEW`. Repeat `--id` for each expected modified object and `--region` for each approved area. The verifier expects exactly those modified IDs with unchanged surrounding structure. Intentional additions, removals and hierarchy changes need a separate structural review. One text correction must occur once inside a single editable run owned by the given ID. Use the nearest named child for nested labels.

Use a fresh output directory. Example checked output includes `edited.svg`, both versions of the PDF and PNG, and `revision.json` with the source digests, edited IDs, pixel bounds and outside-pixel count. Record the replacement in the content map and use the requested delivery filenames. Exit 2 means inspect the report or error first. Hidden changes, shared definitions affecting a distant object and unexpected structure require review. Do not expand an allowed region just to pass. Check the actual legend and any overlap inside the region.

The renderer dependencies are those of `figure_io.py export`. For visual comparison, Poppler pdftoppm compares PDF rasterizations. With no working Poppler, the script checks exported PNGs using Pillow or its built-in reader for non-interlaced 8-bit RGB/RGBA up to 12 million pixels. The report identifies the route used. Images with linked external resources require a self-contained working copy. Inspect any renderer warnings and separately check font embedding and the other delivery format.
