# Webwright

A website creation and maintenance play. Acts as a **factory** — each website created from it becomes a derived play with its own agents, state, and files.

## How It Works

1. Load the base play: `POST /api/play/load {name: "webwright"}`
2. Create a new site: `POST /api/site/derive {name: "acme-corp", title: "Acme Corp"}`
3. This creates `plays/acme-corp/` with hooks, agents, templates, and empty state
4. Load the derived play: `POST /api/play/load {name: "acme-corp"}`
5. Agents (architect, designer, page-builder, exporter) build the site
6. Build output lands in `plays/acme-corp/dist/`

## Agents

- **Architect** — site structure & page planning
- **Designer** — design system (tokens, component styles, shared elements)
- **Page Builder** — per-page HTML/CSS generation (spawned xN)
- **Exporter** — build pipeline, assembles dist/

## Site State

All site data lives in `site/state.json` — config, pages, blocks, shared elements. Blocks are the unit of work: a hero section, a features grid, a CTA. Pages are composed of ordered blocks.

## Maintenance

Load a saved site play to resume work. Agents read `GET /api/site/status` to know the current phase, then accept targeted updates (e.g., "update the hero block on the home page").
