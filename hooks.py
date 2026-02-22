"""
Webwright — Play hooks plugin.

Provides the website creation system: site state management, page/block CRUD,
shared elements, build pipeline, preview, and derive (fork) functionality.

Plugin interface:
  on_load(play_dir, lock)       — load site state from play's site/ directory
  on_save(play_dir)             — sync site state to play's site/ directory
  on_unload()                   — clear state
  on_checkpoint_save()          — return state dict for checkpoint
  on_checkpoint_restore(data)   — restore state from checkpoint dict
  handle(method, path, body, q) — handle custom API requests
"""

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote
from urllib.request import Request, urlopen
from urllib.error import URLError

# ============================================================
# STATE
# ============================================================

_site_state = None   # Full site state: config, pages, blocks, shared, metadata
_site_status = None  # Build status: phase, progress
_play_dir = None
_lock = None
_port = None         # Server port, set in on_load()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _empty_state():
    return {
        "config": {
            "name": "",
            "base_url": "/",
            "nav": [],
            "theme": {
                "colors": {
                    "primary": "#58a6ff",
                    "secondary": "#00ff88",
                    "accent": "#ffc858",
                    "bg": "#0d1117",
                    "bg_alt": "#161b22",
                    "text": "#e6edf3",
                    "text_muted": "#8b949e",
                    "border": "#30363d",
                },
                "fonts": {"heading": "Inter", "body": "Inter"},
                "spacing": {"section": "80px", "block": "40px", "element": "16px"},
            },
        },
        "pages": {},
        "blocks": {},
        "shared": {
            "nav": {"html": "", "css": ""},
            "footer": {"html": "", "css": ""},
            "head": {"css": ""},
        },
        "metadata": {
            "page_count": 0,
            "block_count": 0,
            "status_summary": {},
            "updated_at": _now(),
        },
    }


def _empty_status():
    return {"phase": "idle", "progress": "", "updated_at": _now()}


def _site_dir():
    if not _play_dir:
        return None
    return Path(_play_dir) / "site"


# ============================================================
# LIFECYCLE
# ============================================================

def on_load(play_dir, lock, port=None):
    """Called when play is loaded. Load state and status from site/."""
    global _site_state, _site_status, _play_dir, _lock, _port
    _play_dir = play_dir
    _lock = lock
    _port = port
    sd = Path(play_dir) / "site"
    if not sd.is_dir():
        _site_state = _empty_state()
        _site_status = _empty_status()
        return
    # Load state
    state_file = sd / "state.json"
    if state_file.is_file():
        try:
            _site_state = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            _site_state = _empty_state()
    else:
        _site_state = _empty_state()
    # Load status
    status_file = sd / "status.json"
    if status_file.is_file():
        try:
            _site_status = json.loads(status_file.read_text(encoding="utf-8"))
        except Exception:
            _site_status = _empty_status()
    else:
        _site_status = _empty_status()


def on_save(play_dir):
    """Called when play is saved. Sync state to site/."""
    sd = Path(play_dir) / "site"
    sd.mkdir(parents=True, exist_ok=True)
    try:
        (sd / "state.json").write_text(
            json.dumps(_site_state, indent=2, default=str), encoding="utf-8"
        )
    except Exception:
        pass
    try:
        (sd / "status.json").write_text(
            json.dumps(_site_status, indent=2, default=str), encoding="utf-8"
        )
    except Exception:
        pass


def on_unload():
    """Called when play is unloaded. Clear state."""
    global _site_state, _site_status, _play_dir, _lock, _port
    _site_state = None
    _site_status = None
    _play_dir = None
    _lock = None
    _port = None


def on_checkpoint_save():
    """Returns dict of state to include in checkpoint."""
    return {
        "site_state": _site_state,
        "site_status": _site_status,
    }


def on_checkpoint_restore(data):
    """Restores state from checkpoint data."""
    global _site_state, _site_status
    if not data:
        _site_state = _empty_state()
        _site_status = _empty_status()
        return
    _site_state = data.get("site_state", _empty_state())
    _site_status = data.get("site_status", _empty_status())
    _sync_state()
    _sync_status()


# ============================================================
# DISK SYNC
# ============================================================

def _sync_state():
    sd = _site_dir()
    if not sd:
        return
    try:
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "state.json").write_text(
            json.dumps(_site_state, indent=2, default=str), encoding="utf-8"
        )
    except Exception:
        pass


def _sync_status():
    sd = _site_dir()
    if not sd:
        return
    try:
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "status.json").write_text(
            json.dumps(_site_status, indent=2, default=str), encoding="utf-8"
        )
    except Exception:
        pass


# ============================================================
# METADATA
# ============================================================

def _update_metadata():
    """Recompute metadata from current pages/blocks."""
    pages = _site_state["pages"]
    blocks = _site_state["blocks"]
    status_counts = {}
    for b in blocks.values():
        s = b.get("status", "draft")
        status_counts[s] = status_counts.get(s, 0) + 1
    _site_state["metadata"] = {
        "page_count": len(pages),
        "block_count": len(blocks),
        "status_summary": status_counts,
        "updated_at": _now(),
    }


# ============================================================
# BUILD LOGIC
# ============================================================

def _build_page(slug):
    """Assemble a single page's HTML from its blocks + shared elements."""
    page = _site_state["pages"].get(slug)
    if not page:
        return None
    config = _site_state["config"]
    theme = config.get("theme", {})
    colors = theme.get("colors", {})
    fonts = theme.get("fonts", {})
    spacing = theme.get("spacing", {})
    shared = _site_state["shared"]
    blocks = _site_state["blocks"]

    # Collect blocks for this page, ordered
    page_block_ids = page.get("blocks", [])
    page_blocks = []
    for bid in page_block_ids:
        if bid in blocks:
            page_blocks.append(blocks[bid])
    page_blocks.sort(key=lambda b: b.get("order", 0))

    # Concatenate block HTML and CSS
    blocks_html = "\n".join(b.get("html", "") for b in page_blocks)
    blocks_css = "\n".join(b.get("css", "") for b in page_blocks)

    # Read the shell template
    template_path = Path(_play_dir) / "templates" / "shell.html"
    if template_path.is_file():
        shell = template_path.read_text(encoding="utf-8")
    else:
        # Fallback minimal shell
        shell = (
            "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n"
            "<meta charset=\"UTF-8\">\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n"
            "<title>{{PAGE_TITLE}} — {{SITE_NAME}}</title>\n"
            "<style>\n{{HEAD_CSS}}\n</style>\n</head>\n<body>\n"
            "{{NAV_HTML}}\n<main>\n{{BLOCKS_HTML}}\n</main>\n{{FOOTER_HTML}}\n</body>\n</html>"
        )

    # Template substitution
    head_css = shared.get("head", {}).get("css", "") + "\n" + blocks_css
    nav_html = shared.get("nav", {}).get("html", "")
    nav_css = shared.get("nav", {}).get("css", "")
    footer_html = shared.get("footer", {}).get("html", "")
    footer_css = shared.get("footer", {}).get("css", "")

    # Add nav/footer CSS to head
    all_css = "\n".join(filter(None, [
        shared.get("head", {}).get("css", ""),
        nav_css,
        footer_css,
        blocks_css,
    ]))

    html = shell
    html = html.replace("{{PAGE_TITLE}}", page.get("title", slug))
    html = html.replace("{{PAGE_DESCRIPTION}}", page.get("meta", {}).get("description", ""))
    html = html.replace("{{SITE_NAME}}", config.get("name", ""))
    html = html.replace("{{HEAD_CSS}}", all_css)
    html = html.replace("{{NAV_HTML}}", nav_html)
    html = html.replace("{{BLOCKS_HTML}}", blocks_html)
    html = html.replace("{{FOOTER_HTML}}", footer_html)
    html = html.replace("{{COLOR_BG}}", colors.get("bg", "#0d1117"))
    html = html.replace("{{COLOR_TEXT}}", colors.get("text", "#e6edf3"))
    html = html.replace("{{COLOR_PRIMARY}}", colors.get("primary", "#58a6ff"))
    html = html.replace("{{FONT_HEADING}}", fonts.get("heading", "Inter"))
    html = html.replace("{{FONT_BODY}}", fonts.get("body", "Inter"))
    html = html.replace("{{SPACING_SECTION}}", spacing.get("section", "80px"))
    html = html.replace("{{SPACING_BLOCK}}", spacing.get("block", "40px"))

    return html


def _build_site():
    """Build all pages into dist/. Returns build summary."""
    if not _play_dir:
        return (500, {"error": "No play directory"})

    dist = Path(_play_dir) / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    (dist / "css").mkdir(exist_ok=True)
    (dist / "assets").mkdir(exist_ok=True)

    pages_built = []
    all_css = []
    errors = []

    # Collect all CSS
    shared = _site_state["shared"]
    if shared.get("head", {}).get("css"):
        all_css.append(shared["head"]["css"])
    if shared.get("nav", {}).get("css"):
        all_css.append(shared["nav"]["css"])
    if shared.get("footer", {}).get("css"):
        all_css.append(shared["footer"]["css"])
    for bid, block in _site_state["blocks"].items():
        if block.get("css"):
            all_css.append(f"/* block: {bid} */\n{block['css']}")

    for slug in _site_state["pages"]:
        try:
            html = _build_page(slug)
            if html:
                out_name = f"{slug}.html"
                (dist / out_name).write_text(html, encoding="utf-8")
                pages_built.append(out_name)
            else:
                errors.append(f"Page '{slug}': no content generated")
        except Exception as e:
            errors.append(f"Page '{slug}': {e}")

    # Write combined CSS
    try:
        (dist / "css" / "style.css").write_text("\n\n".join(all_css), encoding="utf-8")
    except Exception as e:
        errors.append(f"CSS write failed: {e}")

    summary = {
        "ok": len(errors) == 0,
        "pages_built": pages_built,
        "page_count": len(pages_built),
        "css_file": "css/style.css",
        "dist_path": str(dist),
    }
    if errors:
        summary["errors"] = errors

    return (200, summary)


# ============================================================
# PREVIEW LOGIC
# ============================================================

def _preview_page(slug):
    """Assemble a page and return it as a ready-to-post layer payload.

    The caller (agent) should POST the returned layer_data to
    /api/layer/site-preview to display it on stage.
    """
    html = _build_page(slug)
    if not html:
        return (404, {"error": f"Page '{slug}' not found or empty"})

    return (200, {
        "ok": True,
        "slug": slug,
        "layer_id": "site-preview",
        "layer_data": {
            "type": "html",
            "content": html,
            "x": 0,
            "y": 0,
            "z": 10,
            "width": 1920,
            "height": 1080,
            "role": "prop",
        },
        "hint": "POST the layer_data to /api/layer/site-preview to display on stage",
    })


# ============================================================
# DERIVE (FORK) LOGIC
# ============================================================

def _derive_site(name, title):
    """Create a new derived play from the webwright template."""
    base = Path(_play_dir)
    plays_dir = base.parent
    target = plays_dir / name

    if target.exists():
        return (409, {"error": f"Play '{name}' already exists"})

    try:
        target.mkdir(parents=True, exist_ok=True)

        # Copy hooks.py
        shutil.copy2(base / "hooks.py", target / "hooks.py")

        # Copy agents/
        src_agents = base / "agents"
        dst_agents = target / "agents"
        if src_agents.is_dir():
            shutil.copytree(src_agents, dst_agents)

        # Copy templates/
        src_templates = base / "templates"
        dst_templates = target / "templates"
        if src_templates.is_dir():
            shutil.copytree(src_templates, dst_templates)

        # Initialize empty site state
        site_dir = target / "site"
        site_dir.mkdir(exist_ok=True)
        init_state = _empty_state()
        init_state["config"]["name"] = title or name
        (site_dir / "state.json").write_text(
            json.dumps(init_state, indent=2), encoding="utf-8"
        )
        (site_dir / "status.json").write_text(
            json.dumps({"phase": "created", "progress": "Site initialized", "updated_at": _now()}, indent=2),
            encoding="utf-8",
        )

        # Create empty play.json so it can be loaded
        play_json = {
            "name": name,
            "description": f"Website: {title or name} (derived from webwright)",
            "created": _now(),
            "layers": {},
            "metadata": {"derived_from": "webwright"},
        }
        (target / "play.json").write_text(
            json.dumps(play_json, indent=2), encoding="utf-8"
        )

        # Create dist/ and checkpoints/ directories
        (target / "dist").mkdir(exist_ok=True)
        (target / "checkpoints").mkdir(exist_ok=True)

    except Exception as e:
        return (500, {"error": f"Failed to derive play: {e}"})

    # Allocate a port for the new play via the port management API
    allocated_port = None
    if _port:
        try:
            url = f"http://localhost:{_port}/api/ports"
            data = json.dumps({"play": name}).encode("utf-8")
            req = Request(url, data=data, method="POST")
            req.add_header("Content-Type", "application/json")
            with urlopen(req, timeout=5) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                allocated_port = result.get("port")
        except (URLError, Exception):
            pass  # Port allocation is best-effort

    resp = {"ok": True, "play": name, "title": title, "path": str(target)}
    if allocated_port:
        resp["port"] = allocated_port
    return (200, resp)


# ============================================================
# ROUTE HANDLER
# ============================================================

def handle(method, path, body, query):
    """Handle custom API requests.

    Returns (status_code, response_dict) or None if path not handled.
    """
    # Decode URL-encoded path segments
    path = unquote(path)

    if method == "GET":
        if path == "/api/site":
            with _lock:
                return (200, _site_state)

        elif path == "/api/site/config":
            with _lock:
                return (200, _site_state["config"])

        elif path == "/api/site/pages":
            with _lock:
                return (200, _site_state["pages"])

        elif path.startswith("/api/site/pages/"):
            slug = path.split("/api/site/pages/", 1)[1]
            with _lock:
                page = _site_state["pages"].get(slug)
                if not page:
                    return (404, {"error": f"Page '{slug}' not found"})
                # Include the page's blocks
                page_blocks = {}
                for bid in page.get("blocks", []):
                    if bid in _site_state["blocks"]:
                        page_blocks[bid] = _site_state["blocks"][bid]
                return (200, {"page": page, "blocks": page_blocks})

        elif path.startswith("/api/site/blocks/"):
            block_id = path.split("/api/site/blocks/", 1)[1]
            with _lock:
                block = _site_state["blocks"].get(block_id)
                if not block:
                    return (404, {"error": f"Block '{block_id}' not found"})
                return (200, block)

        elif path == "/api/site/status":
            with _lock:
                return (200, _site_status)

        return None

    elif method == "POST":
        if path == "/api/site/config":
            with _lock:
                # Deep merge config
                _deep_merge(_site_state["config"], body)
                _update_metadata()
                _sync_state()
            return (200, {"ok": True})

        elif path.startswith("/api/site/pages/"):
            slug = path.split("/api/site/pages/", 1)[1]
            with _lock:
                existing = _site_state["pages"].get(slug, {})
                page = {**existing, **body}
                page["slug"] = slug
                if "title" not in page:
                    page["title"] = slug.replace("-", " ").title()
                if "status" not in page:
                    page["status"] = "draft"
                _site_state["pages"][slug] = page
                _update_metadata()
                _sync_state()
            return (200, {"ok": True, "slug": slug})

        elif path.startswith("/api/site/blocks/"):
            block_id = path.split("/api/site/blocks/", 1)[1]
            with _lock:
                existing = _site_state["blocks"].get(block_id, {})
                block = {**existing, **body}
                block["updated_at"] = _now()
                _site_state["blocks"][block_id] = block
                _update_metadata()
                _sync_state()
            return (200, {"ok": True, "block_id": block_id})

        elif path.startswith("/api/site/shared/"):
            name = path.split("/api/site/shared/", 1)[1]
            with _lock:
                _site_state["shared"][name] = body
                _sync_state()
            return (200, {"ok": True, "shared": name})

        elif path == "/api/site/build":
            with _lock:
                result = _build_site()
                if result[0] == 200:
                    _site_status["phase"] = "built"
                    _site_status["progress"] = f"Built {result[1].get('page_count', 0)} pages"
                    _site_status["updated_at"] = _now()
                    _sync_status()
            return result

        elif path.startswith("/api/site/preview/"):
            slug = path.split("/api/site/preview/", 1)[1]
            with _lock:
                return _preview_page(slug)

        elif path == "/api/site/status":
            with _lock:
                _site_status.update(body)
                _site_status["updated_at"] = _now()
                _sync_status()
            return (200, {"ok": True})

        elif path == "/api/site/derive":
            name = body.get("name", "").strip()
            title = body.get("title", "").strip()
            if not name:
                return (400, {"error": "Missing 'name' field"})
            return _derive_site(name, title)

        return None

    elif method == "DELETE":
        if path.startswith("/api/site/pages/"):
            slug = path.split("/api/site/pages/", 1)[1]
            with _lock:
                if slug not in _site_state["pages"]:
                    return (404, {"error": f"Page '{slug}' not found"})
                page = _site_state["pages"].pop(slug)
                # Remove associated blocks
                for bid in page.get("blocks", []):
                    _site_state["blocks"].pop(bid, None)
                _update_metadata()
                _sync_state()
            return (200, {"ok": True, "slug": slug})

        elif path.startswith("/api/site/blocks/"):
            block_id = path.split("/api/site/blocks/", 1)[1]
            with _lock:
                if block_id not in _site_state["blocks"]:
                    return (404, {"error": f"Block '{block_id}' not found"})
                _site_state["blocks"].pop(block_id)
                _update_metadata()
                _sync_state()
            return (200, {"ok": True, "block_id": block_id})

        return None

    return None


# ============================================================
# HELPERS
# ============================================================

def _deep_merge(target, source):
    """Recursively merge source dict into target dict."""
    for key, value in source.items():
        if key in target and isinstance(target[key], dict) and isinstance(value, dict):
            _deep_merge(target[key], value)
        else:
            target[key] = value
