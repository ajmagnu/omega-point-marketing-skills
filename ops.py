"""Omega Point local marketing workspace. Run python3 ops.py --help."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

import providers
import reports

ROOT = Path(__file__).resolve().parent


def inside(folder, name):
    if Path(name).name != name or name in ("", ".", ".."):
        raise ValueError("Use a file name in this project only")
    p = folder / name
    if p.is_symlink() or p.resolve().parent != folder:
        raise ValueError("Linked paths are not allowed inside a project")
    return p


def workspace(slug, create=False):
    if not re.fullmatch("[a-z][a-z0-9-]{0,62}", slug):
        raise ValueError("Use a lowercase project slug starting with a letter, then letters, digits or hyphens")
    home = Path(os.environ.get("OP_HOME", "~/.omega-point/marketing")).expanduser()
    if not home.is_absolute():
        raise ValueError("OP_HOME must be absolute")
    home = home.resolve()
    if ROOT == home or ROOT in home.parents:
        raise ValueError("Keep projects outside the toolkit repository")
    project = inside(home, slug)
    if create:
        project.mkdir(mode=0o700, parents=True)
    elif not project.is_dir():
        raise ValueError("Unknown project. Run init first")
    for d in ("inputs", "outputs"):
        path = inside(project, d)
        if create:
            path.mkdir(mode=0o700)
        if not path.is_dir():
            raise ValueError("Missing project directory")
    config = inside(project, "project.json")
    brief = inside(project, "brief.md")
    if create:
        config.write_text(json.dumps(dict(project=slug, enabled=[], gsc_site=None,
                                          location_code=None, language_code=None), indent=2) + "\n")
        brief.write_text(f"# {slug}\n\n## Objective and primary metric\n\n## Audience and exclusions\n\n"
                         "## Offer and approved proof\n\n## Voice, assets and rights\n\n"
                         "## Accounts, date range and currency\n\n## Approvals and budget\n")
    settings = json.loads(config.read_text())
    if settings.get("project") != slug or not isinstance(settings.get("enabled"), list):
        raise ValueError("Project identity or settings invalid")
    return project, settings


def output(folder, label):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / "outputs" / (stamp + "-" + label)
    path.mkdir(mode=0o700)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("init", "status", "run", "pull"):
        p = sub.add_parser(cmd)
        p.add_argument("project")
        if cmd == "run":
            p.add_argument("kind", choices=[*reports.REPORTS, "accounts"])
            p.add_argument("--file", help="Filename within this project's inputs")
        if cmd == "pull":
            p.add_argument("provider", choices=["gsc", "volume"])
            p.add_argument("--start")
            p.add_argument("--end")
            p.add_argument("--allow-paid", action="store_true")
    args = parser.parse_args(argv)
    slug = args.project
    project, settings = workspace(slug, args.command == "init")
    inputs = project / "inputs"
    if args.command == "run":
        default = args.kind + (".json" if args.kind == "accounts" else ".csv")
        path = inside(inputs, args.file or default)
        rows = reports.report(args.kind, path)
        dest = output(project, args.kind)
        title = f"{slug} / {args.kind} / {path.name} / {dest.name[:8]}"
        (dest / "report.html").write_text(reports.dashboard(title, rows))
        (dest / "report.json").write_text(json.dumps(rows, default=str, indent=2) + "\n")
        print(dest / "report.html")
    elif args.command == "pull":
        if args.provider not in settings["enabled"]:
            raise ValueError("Enable this provider in this project's project.json first")
        if args.provider == "gsc":
            rows, meta = providers.gsc(slug, settings.get("gsc_site"), args.start, args.end)
            prefix = "search"
        else:
            rows, meta = providers.volume(slug, settings.get("location_code"), settings.get("language_code"),
                                          inside(inputs, "keywords.txt"), args.allow_paid)
            prefix = "volume"
        name = prefix + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        export = inside(inputs, name + ".csv")
        providers.save_export(export, rows)
        with inside(inputs, name + ".json").open("x") as f:
            json.dump(dict(project=slug, provider=args.provider, rows=len(rows), **meta), f, indent=2)
        print(export, meta)
    else:
        print(project)
        print("Enabled providers:", ", ".join(settings["enabled"]) or "none")
        print("Inputs:", ", ".join(sorted(p.name for p in inputs.iterdir() if p.is_file() and not p.is_symlink())) or "none")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Stopped: {exc}")
