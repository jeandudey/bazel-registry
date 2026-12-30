#!/usr/bin/env python3
"""Writes the registry entries for the patched OBazl modules.

Run it after committing to a fork, bumping SUFFIX if the previous version has
already been published:

    python3 tools/generate.py --checkouts ~/dev/obazl

The entries clone from GitHub. To test commits that are not pushed yet, write a
second registry that clones from the local checkouts instead:

    python3 tools/generate.py --checkouts ~/dev/obazl --local --out /some/dir
"""

import argparse
import base64
import hashlib
import json
import pathlib
import re
import subprocess
import urllib.request

SUFFIX = "framac.1"
FORKS = "https://github.com/jeandudey/{}.git"
UPSTREAM_REGISTRY = "https://raw.githubusercontent.com/obazl/registry/main"

# Modules built from a commit of a fork.
FORKED = [
    "findlibc",
    "obazl_tools_cc",
    "rules_menhir",
    "rules_ocaml",
    "rules_ppx",
    "runfiles",
    "tools_opam",
]

# cwalk's Bazel files only exist as patches in OBazl's registry, so it is the
# upstream release plus those patches plus ours.
PATCHED = ["cwalk"]


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, text=True,
    ).stdout


def integrity(data):
    return "sha256-" + base64.b64encode(hashlib.sha256(data).digest()).decode()


def upstream_version(module_bazel):
    return re.search(r'\bversion\s*=\s*"([^"]+)"', module_bazel).group(1)


def suffixed(module_bazel, versions):
    """Gives the module, and its dependencies on patched modules, our versions."""
    module_call = re.compile(r"\bmodule\s*\(.*?\)", re.S)
    name = re.search(r'name\s*=\s*"([^"]+)"', module_call.search(module_bazel).group(0)).group(1)
    module_bazel = module_call.sub(
        lambda m: re.sub(r'(\bversion\s*=\s*)"[^"]+"', rf'\g<1>"{versions[name]}"', m.group(0)),
        module_bazel,
        count=1,
    )

    def dependency(match):
        call = match.group(0)
        dep = re.search(r'name\s*=\s*"([^"]+)"', call).group(1)
        if dep not in versions:
            return call
        return re.sub(r'(\bversion\s*=\s*)"[^"]+"', rf'\g<1>"{versions[dep]}"', call)

    return re.sub(r"\bbazel_dep\s*\(.*?\)", dependency, module_bazel, flags=re.S)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=4) + "\n")


def write_module(out, name, version, module_bazel, source, homepage):
    module = out / "modules" / name
    entry = module / version
    entry.mkdir(parents=True, exist_ok=True)
    (entry / "MODULE.bazel").write_text(module_bazel)
    write_json(entry / "source.json", source)

    metadata = module / "metadata.json"
    published = json.loads(metadata.read_text())["versions"] if metadata.exists() else []
    write_json(metadata, {
        "homepage": homepage,
        "maintainers": [],
        "versions": published + ([] if version in published else [version]),
        "yanked_versions": {},
    })


def fetch(url):
    with urllib.request.urlopen(url) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkouts", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path,
                        default=pathlib.Path(__file__).resolve().parent.parent)
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()

    repos = {n: args.checkouts.expanduser().resolve() / n for n in FORKED + PATCHED}
    for name, repo in repos.items():
        if git(repo, "status", "--porcelain"):
            raise SystemExit(f"{repo} has uncommitted changes")
    sources = {n: (r / "MODULE.bazel").read_text() for n, r in repos.items()}
    versions = {n: f"{upstream_version(s)}.{SUFFIX}" for n, s in sources.items()}

    args.out.mkdir(parents=True, exist_ok=True)
    write_json(args.out / "bazel_registry.json", {"mirrors": []})

    for name in FORKED:
        repo = repos[name]
        write_module(
            args.out, name, versions[name], suffixed(sources[name], versions),
            {
                "type": "git_repository",
                "remote": repo.as_uri() if args.local else FORKS.format(name),
                "commit": git(repo, "rev-parse", "HEAD").strip(),
            },
            f"https://github.com/jeandudey/{name}",
        )

    for name in PATCHED:
        repo = repos[name]
        base = upstream_version(sources[name])
        upstream = f"{UPSTREAM_REGISTRY}/modules/{name}/{base}"
        source = json.loads(fetch(f"{upstream}/source.json"))
        entry = args.out / "modules" / name / versions[name]
        (entry / "patches").mkdir(parents=True, exist_ok=True)
        for patch, expected in source["patches"].items():
            data = fetch(f"{upstream}/patches/{patch}")
            if integrity(data) != expected:
                raise SystemExit(f"checksum mismatch for {patch}")
            (entry / "patches" / patch).write_bytes(data)

        # Our commits follow the one that adds the registry's files.
        first = git(repo, "log", "--format=%H", "--grep=^Add the Bazel files from").strip()
        # patch_strip is 0 in the upstream entry, hence no a/ and b/.
        ours = git(repo, "diff", "--no-prefix", first, "HEAD").encode()
        (entry / "patches" / "framac.patch").write_bytes(ours)
        source["patches"]["framac.patch"] = integrity(ours)

        write_module(
            args.out, name, versions[name], suffixed(sources[name], versions),
            source, "https://github.com/likle/cwalk",
        )

    for name, version in sorted(versions.items()):
        print(name, version)


if __name__ == "__main__":
    main()
