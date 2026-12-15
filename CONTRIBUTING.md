# Contributing to CRUMBS

## Build and test

The core builds anywhere with a C11 compiler and CMake 3.13 (3.21 to use the
presets). Nothing else is needed for the tests.

```sh
cmake --preset default          # or: cmake -S . -B build
cmake --build --preset default
ctest --preset default          # or: ctest --test-dir build --output-on-failure
```

Presets: `default` (Debug, tests), `release`, and `linux` (Debug, tests, Linux
HAL and the six Linux example programs — needs linux-wire ≥ 0.1.3 on
`CMAKE_PREFIX_PATH`; see [platform-setup.md](docs/platform-setup.md#linux)).
Each configures into its own `build*/` directory.

Options: `CRUMBS_ENABLE_LINUX_HAL` (off), `CRUMBS_BUILD_EXAMPLES` (on, but only
built when the HAL is on), `CRUMBS_ENABLE_TESTS` (on). Two configurations CI
also runs, with the flags given to both `CMAKE_C_FLAGS` and `CMAKE_CXX_FLAGS`:
`-DCRUMBS_MAX_HANDLERS=0` (two tests then skip with exit 77) and ASan+UBSan.

Tests are one binary per `tests/test_*.c` (or `.cpp`), registered in the root
`CMakeLists.txt`; `tests/test_common.h` has the assertion macros. Both HALs
run on the host against a scripted bus: `test_linux_hal` compiles the Linux
HAL against `tests/fake_linux_wire.c` (registered under
`if(CRUMBS_ENABLE_LINUX_HAL)`, since it needs the linux-wire header), and
`test_arduino_hal` compiles the Arduino HAL against the `Arduino.h` and
`Wire.h` in `tests/fake_arduino/` (needs a C++ compiler; skipped without one).
The real sketches are compiled by the `arduino-cli` and `platformio` CI jobs.
`tests/compile_fail/*.c` must each *fail* to compile with the message on their
first line; CTest builds them on demand and matches the compiler's output, so
`ctest -R compile_fail` is how the `crumbs_ops.h` static checks are tested.

Arduino sketches compile with the tree as the library:

```sh
arduino-cli compile --fqbn arduino:avr:nano --warnings more --library "$PWD" examples/core_usage/arduino/hello_peripheral
```

PlatformIO examples pin the published package (`lib_deps =
cameronbrooks11/CRUMBS@^x.y.z`), so `pio run` in them builds the registry
version, not your checkout. To build a PlatformIO project against the tree,
set `lib_deps = symlink:///path/to/CRUMBS` in a scratch copy; CI does the
same rewrite before its `platformio` job, so that job tests the tree.

## Python binding

`crumbs-i2c` lives under `bindings/python/`: the package in
`bindings/python/src/crumbs_i2c/`, its tests in `bindings/python/tests/`, and
its README in `bindings/python/README.md`. Its checks run from the repo root,
as the `python` CI job runs them:

```sh
uv sync --locked            # the locked dev environment
uv run ruff format --check  # format
uv run ruff check           # lint
uv run pyright              # strict types on bindings/python/src
uv run pytest               # the binding's tests
uv build                    # the sdist and wheel
```

`pyproject.toml` sits at the repo root, not in `bindings/python/`. The package
version is the C library's (`src/crumbs_version.h`), a test checks the two
match, and the release step bumps it there alongside `CMakeLists.txt`,
`library.json`, `library.properties` and the header — one version, at the top
with the other package files. The manifest also points at the repo-root
`LICENSE` and the nested README, and holds the `ruff`, `pyright` and `pytest`
configuration for the binding, so those tools run from the root over
`bindings/python/`. `uv_build`'s `module-root = "bindings/python/src"` and
`module-name = "crumbs_i2c"` are what let the manifest stay at the repo root
while the imported package stays nested.

## Documentation checks

```sh
./scripts/doccheck.sh                 # Doxygen over the public headers; fails on any warning
python3 scripts/check_api_index.py    # every public symbol is in docs/api-reference.md
python3 scripts/check_docs_links.py   # every relative Markdown link and #anchor resolves
```

All three run in CI. The gate fails on a public symbol with no Doxygen
comment, a malformed one, or a header without a `@file` block. The
convention it does not enforce: `@brief`, `@param` for every parameter,
`@return` listing the codes, and a note wherever a pointer may be `NULL`.
Internal `static` functions in `.c` files get ordinary comments that say why,
not what.

Figures that need exact placement (byte layouts, bus timing) are TikZ:
one `standalone` file per figure in `docs/figures/src/`, sharing
`crumbs-fig.sty`, built to the committed `docs/figures/<name>.svg` by
`scripts/build_figures.sh [name]` (pdflatex and `pdftocairo`, from
poppler-utils). Commit the source and the SVG together. CI's `figures` job
checks that every source has an SVG and compiles, but does not diff the
SVGs, since their bytes depend on the TeX and poppler versions. Diagrams of flow or
structure go inline as Mermaid, which GitHub renders.

A figure has to read without the code beside it. Name what each row, lane or
step is in the figure itself: a heading per step, an arrow and a label for
order, a start node that says what triggers a flowchart, and questions a
reader can answer yes or no. Nothing CI runs looks at a figure, so render each
one before committing: `mmdc -i f.mmd -o f.png` for Mermaid (CI does not
render it; GitHub is the first renderer), the built SVG for TikZ. Mermaid
wraps a box's text by width, at roughly 15 characters a line by eye, which can
break a phrase mid-way: split lines yourself with `<br/>`, and prefer the
hexagon `{{"…"}}` to the diamond for a decision, since it is shorter. Keep each
figure narrower than github.com's content column (about 880 px); a wider one
is scaled down until its text is small.

The docs follow two rules. **One home per fact**: signatures and return codes
live in the headers; the wire format lives in `docs/protocol.md`; everything
else links to them. **They describe HEAD**: not the last release, and not
plans; deferred work goes in `docs/roadmap.md` and nowhere else. A number in a
doc carries the command that produced it.

## Code style

- C11 in `src/core` and `src/crc`; C++ only in the Arduino HAL. No heap, no
  platform includes in the core.
- 4-space indent, Allman braces as in the existing files, `crumbs_` prefix on
  every public symbol, `snake_case`. Return `0` on success and a negative code
  on failure; scanners return a count.
- C, C++ and sketch files are plain ASCII, comments and strings included:
  `I2C` not `I²C`, `-` not `–`. Markdown may use typography.
- `src/crc/crc8_nibble.{c,h}` is generated: `python3 scripts/generate_crc8.py`
  (pycrc 0.11.0) regenerates it and CI diffs the result against the tree.
  Other variants (`--algos bit,nibble,nibblem,byte --no-stage`) go to `dist/`
  and are not built.

## Commits and pull requests

Conventional Commits: `type(scope): subject` with `type` one of `feat`, `fix`,
`docs`, `refactor`, `test`, `ci`, `chore`, `build`; imperative, lowercase, no
trailing period, ≤ 72 characters. Reference issues in the body or footer
(`Closes #N`), one logical change per commit.

Branch from `main`, open a PR, and let CI finish: the single required check
is `ok`, which depends on every job. PRs are squash-merged with the PR body as
the message, so write the body as the commit you want in history: what
changed, why, and how it was verified. Add a `[Unreleased]` entry to
`CHANGELOG.md` for anything a user would notice.

## CI

`ci.yml` runs on pushes and PRs to `main` and `dev`:

| Job | What it proves |
| --- | --- |
| `core-only-install` | Core build, tests, install, and a `find_package(crumbs)` consumer without the HAL; `crumbs_linux.h` must not leak into that install |
| `build-and-test` | Linux HAL build and tests against the pinned, checksum-verified linux-wire release; install; the four out-of-tree example builds and the five in-tree ones (which must pull in the library only); a smoke run of `crumbs_simple_linux_controller` |
| `platformio` | The packed library holds exactly `src/`, `examples/` and the top-level files `scripts/check_pio_package.sh` lists; the eight PlatformIO projects for `nanoatmega328new` and `esp32dev`, their `lib_deps` rewritten to this checkout |
| `arduino-cli` | The two mixed-bus Arduino sketches with ezo-driver and SparkFun BME280 pinned by tag and SHA |
| `build-configs` | Core and Arduino-HAL host tests under ASan+UBSan and with `CRUMBS_MAX_HANDLERS=0`, the flags given to both languages |
| `doxygen` | `doccheck.sh` and `check_api_index.py` (pinned to `ubuntu-24.04` for a fixed Doxygen) |
| `docs-links` | `check_docs_links.py` |
| `figures` | Every `docs/figures/src/*.tex` has a committed SVG and compiles with `build_figures.sh` |
| `crc-regen` | Committed CRC source matches the pycrc output |
| `python` | `tests/golden_vectors/vectors.json` is what `crumbs_gen_vectors` writes from the core today; the Python binding is formatted, lint-clean, strictly typed and passes its tests against those vectors on 3.11 and 3.13, and its sdist and wheel build, with the tests passing again against the sdist installed alone into a fresh environment |

`release.yml`, for a `v*` tag, first checks that the tag names the version in
every package file, then builds the Linux x86_64 tarball, source archive,
Python sdist and wheel, checksums and manifest, publishes `crumbs-i2c` to PyPI
from the `pypi` environment once a reviewer approves, and installs it back
from PyPI to check it. `metrics.yml` publishes size metrics as an artifact
and gates nothing.

## Releasing

The order matters (#18): the tag must point at the commit that carries the
version, and the examples' `platformio.ini` pin that version for users, so the
package must be published before the merge.

```mermaid
flowchart TD
    S(["release vX.Y.Z"]) --> B["1. on a branch:<br/>bump every<br/>version, date<br/>the changelog,<br/>open the PR"]
    B --> T["2. tag that<br/>commit, push<br/>the tag"]
    T -- "CI" --> R["release.yml:<br/>check the tag,<br/>build the<br/>release"]
    R --> A["a reviewer<br/>approves the<br/>PyPI upload"]
    A --> PY["crumbs-i2c<br/>published and<br/>installed back"]
    T -- "by hand" --> P["3. pack from<br/>the tag, pio<br/>pkg publish"]
    P --> W["wait until it<br/>resolves; build<br/>an example<br/>with its pin"]
    W --> M["4. merge the<br/>PR with a<br/>merge commit"]
    M --> C["5. check the<br/>assets; the tag<br/>is an ancestor<br/>of main"]
    C --> N["6. bump the<br/>consumers'<br/>pins"]
```

*The numbers are the steps below. The tag starts two paths: CI's, which
waits for a reviewer before it uploads to PyPI, and the PlatformIO publish,
which must resolve before the PR merges.*

1. On a branch, bump the version in `CMakeLists.txt`, `library.json`,
   `library.properties`, `src/crumbs_version.h`, `CITATION.cff` (and its
   `date-released`), `pyproject.toml` (then run
   `uv lock`, which records it, and regenerate
   `tests/golden_vectors/vectors.json`, which records it too), the examples'
   `lib_deps` and
   any doc that quotes it (`git grep 'X.Y.Z'` for the old one, and its
   `CRUMBS_VERSION` word in hex, e.g. `0x0640` for 1600); date the
   `[Unreleased]` section with the day the tag will be made, in local time
   (a UTC date would have put v0.14.0 and v0.12.5 a day late: both were
   tagged after 23:00 Eastern). Open the PR. Its `platformio` lane builds the
   checkout, not the pin, so it passes before the package exists.
2. Tag that commit (`git tag -a vX.Y.Z -m "Release vX.Y.Z"`, push the tag).
   `release.yml` builds the GitHub release from it, then waits for a reviewer
   to approve the PyPI upload of `crumbs-i2c`.
3. Pack from the tag and publish that tarball, never the working tree,
   which `pio pkg pack` packs as it finds it, untracked files included:

   ```sh
   d=$(mktemp -d)
   scripts/check_pio_package.sh "$d" vX.Y.Z
   pio pkg publish "$d/CRUMBS.tar.gz"
   ```

   The script packs a `git archive` export of the tag and stops before the
   upload if the file list is not the expected one; a published version
   cannot be replaced. Then wait until
   `pio pkg show cameronbrooks11/CRUMBS@X.Y.Z` resolves, then `pio run` one
   example in a scratch copy with its pin untouched, which is what a user
   gets.
4. Merge with a **merge commit** (the repo allows both; releases are the one
   case that uses it) so the tagged SHA stays an ancestor of `main`.
5. Check the release assets and `git merge-base --is-ancestor vX.Y.Z main`.
6. File or link the pin bumps in the consumers' trackers. A PlatformIO caret
   on a 0.x version stops below the next minor (`^0.15.0` matches
   `>=0.15.0 <0.16.0`), so a minor release reaches no consumer on its own:
   the examples here bump theirs in step 1, and every other consumer
   (bread-crumbs-contracts, the Slice firmware) bumps its pin explicitly.

CRUMBS is not in the Arduino Library Manager; Arduino users install from the
release archive.
