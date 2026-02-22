# Schauspieler — Webwright Site Preview Extensions

Play-specific guidance for previewing and composing website pages on the InfDemo stage. Loaded automatically when a webwright play is active.

## Site Preview Workflow

Webwright sites are built from blocks (HTML+CSS snippets) assembled into pages. Your main visual job is **previewing assembled pages on stage** for QA.

### Preview a Page

```bash
# 1. Get assembled page as layer data
curl -s -X POST $SERVER/api/site/preview/PAGE_SLUG -H "Content-Type: application/json"

# 2. Response includes layer_data — post it to the stage
curl -s -X POST $SERVER/api/layer/site-preview \
  -H "Content-Type: application/json" \
  -d 'LAYER_DATA_FROM_RESPONSE'
```

The preview endpoint assembles blocks + shared elements (nav, footer, head CSS) into a full page HTML, returned as a ready-to-post layer payload. Post `layer_data` from the response to `/api/layer/site-preview` to render it.

### Preview QA Checklist

After posting a preview layer, read the screenshot and check:
- Navigation renders correctly with all links
- Hero/header section is prominent and readable
- Block sections flow vertically without gaps or overlaps
- Footer is present at the bottom
- Theme colors are consistent (no hardcoded values leaking through)
- Text is readable at all sizes (headings, body, captions)
- Responsive considerations — does the layout look reasonable at stage width?

## Site API Reference

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/site` | Full site state (config + pages + blocks + shared) |
| GET | `/api/site/config` | Site config + theme tokens |
| GET | `/api/site/pages` | All pages |
| GET | `/api/site/pages/{slug}` | Single page + its blocks |
| GET | `/api/site/blocks/{id}` | Single block |
| POST | `/api/site/preview/{slug}` | Assemble page as stage layer |
| GET | `/api/site/status` | Build pipeline status |
| POST | `/api/site/build` | Build all pages to dist/ |
| POST | `/api/site/derive` | Fork as new play: `{name, title}` |

## Build Pipeline Phases

The webwright workflow has phases. Check `/api/site/status` to know where things stand:

1. **created** — site initialized, no content yet
2. **structure-done** — architect defined pages and nav
3. **design-done** — designer set theme, nav, footer, base CSS
4. **building** — page-builders creating block HTML/CSS
5. **built** — all pages assembled in dist/
6. **previewing** — pages rendered on stage for visual QA

## Typical Schauspieler Tasks

- **Preview pages** after builders finish — render each page on stage, run visual QA
- **Compare pages** — preview multiple pages sequentially to check design consistency
- **Stage the site overview** — show a dashboard of site status (pages, blocks, completion %)
- **Build and preview** — trigger `/api/site/build`, then preview the results

## Visualization Approach for Webwright

The primary visual content is **assembled web pages**, not graphs or dashboards. Use the preview API to render pages directly — don't try to recreate the HTML manually.

For status displays (site map, build progress, block completion), use HTML card dashboards — they match the webwright workflow better than graphs.
