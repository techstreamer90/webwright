# Webwright — Play Script

## Premise

Design and build a complete website from a user's description. The site is built as structured data (pages, blocks, shared elements), assembled by a build pipeline, and previewed on stage.

## Cast

| Role | Agent | Purpose |
|------|-------|---------|
| **Visual Director** | schauspieler | Previews assembled pages on stage for QA |
| **Architect** | architect | Plans site structure: pages, nav, block layout |
| **Designer** | designer | Creates theme, shared elements (nav, footer, base CSS) |
| **Page Builder** | page-builder | Generates HTML/CSS for individual page blocks |
| **Exporter** | exporter | Builds final site to dist/, handles deployment |

## Inputs

- **User description** — what kind of site, what pages, what purpose
- Optionally: reference sites, brand colors, content assets

## Acts

### Act 1 — Structure
**Goal:** Define the site map and page structure.

1. **Architect** reads the user's request
2. Sets site config (name, nav) via `POST /api/site/config`
3. Creates pages with block lists via `POST /api/site/pages/{slug}`
4. Reports structure-done

### Act 2 — Design
**Goal:** Establish the visual identity.

1. **Designer** reads the site config and page list
2. Sets theme (colors, fonts, spacing) via `POST /api/site/config`
3. Creates shared elements: nav, footer, base CSS via `POST /api/site/shared/{name}`
4. Reports design-done

### Act 3 — Build
**Goal:** Generate all page content.

1. Spawn **page-builders** in parallel (one per page or group of pages)
2. Each builder reads the design system and their page's block list
3. Generates HTML/CSS for each block via `POST /api/site/blocks/{id}`
4. Optionally previews their page on stage via `POST /api/site/preview/{slug}`

### Act 4 — Preview & QA
**Goal:** Visual quality assurance.

1. **Schauspieler** previews each page on stage
2. Checks design consistency, responsiveness, readability
3. Reports issues → builders fix → re-preview
4. Iterate until all pages pass QA

### Act 5 — Export
**Goal:** Build the final site.

1. `POST /api/site/build` assembles all pages into `dist/`
2. Verify build output
3. Optionally deploy or hand off

## Derive (Fork)

Webwright can create new site plays via `POST /api/site/derive`:
- Copies hooks, agents, templates into a new play directory
- Initializes empty site state
- Allocates a port via `POST /api/ports`
- New site gets its own server instance and independent state

## "Done" Looks Like

- All pages build successfully with no errors
- Every page previews cleanly on stage (no broken layouts, readable text)
- Shared elements (nav, footer) are consistent across all pages
- Theme tokens used throughout (no hardcoded colors)
- Site built to dist/ and ready for deployment
