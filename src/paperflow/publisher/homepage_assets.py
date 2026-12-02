"""Ship homepage assets with the publisher, including wheel installations."""

from __future__ import annotations

from importlib.resources import files


def sync_homepage_assets(config) -> None:
    docs = config.paper_repo_path / "docs"
    assets = files("paperflow.publisher").joinpath("assets")
    for source, target in [("tag_sphere.js", "javascripts/tag_sphere.js"),
                           ("mathjax.js", "javascripts/mathjax.js"),
                           ("matrix_ui.js", "javascripts/matrix_ui.js"),
                           ("extra.css", "stylesheets/extra.css")]:
        path = docs / target
        path.parent.mkdir(parents=True, exist_ok=True)
        content = assets.joinpath(source).read_text(encoding="utf-8")
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8")

    # Preserve YAML tags, comments and ordering; insert only the missing list item.
    path = config.paper_repo_path / "mkdocs.yml"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    original = text
    for script in ("javascripts/tag_sphere.js", "javascripts/matrix_ui.js", "javascripts/mathjax.js"):
        text = _mount_script(text, script)
    if text != original:
        path.write_text(text, encoding="utf-8")


def _mount_script(text: str, script: str) -> str:
    import yaml
    # BaseLoader accepts MkDocs' !!python/name tags without executing constructors.
    settings = yaml.load(text, Loader=yaml.BaseLoader) or {}
    scripts = settings.get("extra_javascript") or []
    if any(item == script or
           isinstance(item, dict) and item.get("path") == script for item in scripts):
        return text
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.strip().startswith("extra_javascript:") and not line.startswith((" ", "\t")):
            # Also support an existing YAML flow-style list without dropping its scripts.
            value = line.split(":", 1)[1].strip()
            if value and not value.startswith("#"):
                lines[index:index + 1] = ["extra_javascript:"] + [
                    "  - " + str(item) for item in scripts
                ] + ["  - " + script]
            else:
                lines.insert(index + 1, "  - " + script)
            break
    else:
        lines += ["", "extra_javascript:", "  - " + script]
    return "\n".join(lines) + "\n"
