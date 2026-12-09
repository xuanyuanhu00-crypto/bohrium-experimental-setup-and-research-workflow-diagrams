# Experimental Setup and Research Workflow Diagrams

This Agentic Science Playground Skill builds editable experimental setup and workflow figures from source evidence. It preserves named interfaces, flow directions and workflow stages, and exports PNG and PDF inspection copies.

- [Skill instructions](SKILL.md) describe the workflow from the work order to the final figure and audit.
- [Setup and workflow workbench](references/workflow.md) documents the diagram interface, dependencies and a synthetic water-flow example.
- `scripts/setup.py` checks named interfaces, flow direction and workflow precedence before building editable SVG.
- `scripts/figure_io.py` renders edited SVGs and identifies changes to the original editable objects.

This is the public entry for challenge `challenge-9034312d`.
