# bazel-registry

A Bazel registry for modules that are not, or not yet, in the
[Bazel Central Registry](https://registry.bazel.build): patched builds of
[OBazl](https://github.com/obazl), with Frama-C to follow.

## Using it

In `.bazelrc`, in this order:

    common --registry=https://raw.githubusercontent.com/jeandudey/bazel-registry/main/
    common --registry=https://raw.githubusercontent.com/obazl/registry/main/
    common --registry=https://bcr.bazel.build

Ask for the patched versions, including the suffix, in `MODULE.bazel`:

    bazel_dep(name = "rules_ocaml", version = "3.0.0.beta.1.framac.2")
    bazel_dep(name = "tools_opam", version = "1.0.0.beta.1.framac.2")

A dependency asking for a newer upstream release wins over these versions, and
the patches are then lost. Check with `bazel mod graph`.

## Maintaining it

Each fork has one branch, `framac-fixes`, with all our changes. It is never
sent upstream as is: cherry-pick from it, and merge (don't rebase) upstream's
main branch into it, since entries here name its commits.

`modules/` is written by `tools/generate.py`; see its docstring. A published
version is never edited, because lock files record its checksums: bump the
version in the fork instead.
