# SOFiSTiK CADINP Support — Developer Notes

This file documents how the extension is built, the reasoning behind the
non-obvious decisions, known limitations, and how to keep developing it.
It is aimed at whoever (human or agent) picks this project up next.

## 1. What the extension provides

- **Languages**: `sofistik` (`.dat`, `.inc`, `.sofistik`, `.gra`, `.grb`,
  `.results`), `sofistik-raw` (`.erg`, `.lst`, `.prt`, `.urs`), `sofistik-def`
  (`sofistik.def`, `.def`). Declared in [package.json](package.json).
- **Syntax highlighting** via TextMate grammars in [syntaxes/](syntaxes/),
  driven by a light theme, [themes/sofistik-teddy-light-color-theme.json](themes/sofistik-teddy-light-color-theme.json),
  styled to resemble the original SOFiSTiK TEDDY editor.
- **Language smarts** (completion, hover, inline suggestions, diagnostics,
  folding, document symbols, go-to-definition/references) implemented in
  [src/extension.js](src/extension.js), driven by the keyword databases in
  [data/commands/](data/commands/) (`sofistik.<version>.<de|en>.json`).
- **Snippets** in [snippets/sofistik.code-snippets](snippets/sofistik.code-snippets).

## 2. Grammar architecture (`syntaxes/sofistik.tmLanguage.json`)

### Why per-module blocks exist
CADINP commands and their valid parameters/enum values differ per SOFiSTiK
module (`+PROG AQUA`, `+PROG SOFILOAD`, ...). The grammar has one
`module_<NAME>.sofistik` region per module (~40), entered via a `begin`/`end`
pair that matches `+PROG <NAME> ... (?=next +PROG)`. Each module block has
three generated patterns, in this priority order:

1. `support.function.command.sofistik` — the record/command names valid in
   that module (e.g. `ECHO`, `STEU`, `STAH`, ...).
2. `variable.parameter.sofistik` — the parameter names valid in that module,
   flattened across *all* records of the module (not per-record — see
   limitations below).
3. `constant.language.enum.sofistik` — valid enum values for that module's
   parameters (e.g. `VOLL`, `DELN`, `POSZ`), also flattened across records.
4. `#normalText` (comments/strings/preprocessor/control/numbers/operators).

All three generated lists (1–3) were produced from
`data/commands/sofistik.2026.en.json` + `sofistik.2026.de.json` (union of
both languages) with a one-off Python script that is **not** checked in
(it was disposable). See §5 "Regenerating the per-module patterns" to redo
this if the keyword database is updated.

### Why there's a separate `genericCommand` rule
There's also a *global* "first non-comment token on a line is a command"
rule (`support.function.command.sofistik`, `repository.genericCommand`).
It only used to be included from `repository.control`, which itself is
pulled in by `#normalText` — meaning it used to fire *inside* module blocks
too. That was wrong: many valid CADINP records span multiple physical lines
as tabular data (see §3), and the first token of a continuation row (e.g.
`UM`, `1`, `CX`, `AA`) would be miscolored as a command.

Fix: `genericCommand` is now only `include`d once, at the document root
(top-level `patterns`, after `#normalText`), not from inside `#normalText`
itself. Effect:
- Outside any recognized `+PROG` module (or before the first one), the
  original goal — "first command token on a line is blue even without a
  per-module keyword list" — still works.
- Inside a recognized module, only tokens present in *that module's own*
  command list get the command color. Unrecognized first tokens (row
  labels of tabular continuation data) fall through to string/number/param
  coloring, or stay default (black) — which is what a plain data value
  should look like.

### Enum-value coloring is module-wide, not per-record
The parameter/enum lists in `data/commands/*.json` are keyed per record
(e.g. `AQUA.STAH`, `AQUA.SECT`, ...), but the grammar flattens them to one
list per **module**, matching how the original hand-written per-module
command/parameter patterns already worked before this round of changes.
Consequence: a token that is a valid *parameter name* in one record of a
module but a valid *enum value* in a different record of the *same* module
will always resolve to "parameter" (blue), never "enum" (purple), because
parameter-name patterns are checked before enum-value patterns. This was a
deliberate, accepted trade-off (see chat history around the `STAH ART B`
vs. `AQUA` collision) rather than doing full per-record scoping, which would
require one `begin`/`end` region per record — a much bigger rewrite.

### Comments
- `!...` and `//...` start a comment anywhere on the line.
- A bare `$` also starts a comment anywhere on the line, **unless**:
  - it's immediately followed by `(` — that's `$(...)` variable
    substitution (`variable.other.dollar.sofistik`), or
  - it's part of a `$$` pair — see below.
- The dollar-comment rule uses `(?<!\$)\$(?!\$)(?!\()` (isolated `$` only).
  An earlier, simpler version (`\$(?!\$|\()`) looked correct but actually
  matched the *second* `$` of a `$$` pair (only the first `$` fails the
  "not followed by `$`" lookahead), which silently corrupted `$$` detection
  in `strip()` (see §4). If you ever touch this regex again, test it
  against a lone `$`, `$(`, and `$$` explicitly.

### `$$` line continuation
CADINP lines are limited to 255 characters; `$$` at the end of a line means
"continued on the next physical line". It has its own scope,
`keyword.control.continuation.sofistik`, matched *before* it could ever be
mistaken for a comment (see above).

### Hash (`#...`) variables
`variable.other.hash.sofistik` matches `#NAME` anywhere (no lookbehind
requiring preceding whitespace — an earlier version required a non-word
character before `#`, which failed for e.g. `STO#i` where `#i` directly
follows a word). Themed grey, same as `keyword.control.preprocessor.sofistik`
(`#DEFINE`/`#INCLUDE`/`#IF`/...).

## 3. Diagnostics (`validate()` in `src/extension.js`)

`validate()` flags a record name as unknown if it isn't found in the merged
DE/EN keyword database for the current module. Several refinements exist
specifically to reduce false positives on real-world files:

- **`STO#I` style tokens**: `info()`'s tokenizer splits on whitespace/`;`
  *and* before `#`, so `STO#I` becomes `STO` + `#I` instead of one opaque
  token that fails the `STO` control-keyword allowlist check.
- **Tabular continuation rows**: many CADINP records (e.g. `QSP`, `QP`,
  `GAXV`, `SPTS`, `GAXA`, ...) accept several physical lines of positional
  data after the record line, and these follow-up rows are **not**
  documented in the keyword database at all. Two heuristics were tried and
  rejected before landing on the current one:
  - *Indentation-based*: "more indented than the header line" — rejected,
    because CADINP indentation is arbitrary (a user showed valid
    zero-indent continuation rows).
  - *Raw token-count matching*: "continuation row has header-column-count
    minus 1 tokens" — rejected, because trailing optional columns can be
    omitted (a `SPTS` example only provided 4 of 6 columns).
  - **Current approach**: `posCols()` tokenizes a line respecting quoted
    strings (a quoted string is one token even if it contains spaces or
    `=`) and drops unquoted `NAME=VALUE` tokens (keyword arguments). When a
    real record line is seen, its positional column count (excluding the
    command name itself) is remembered. A following unrecognized-command
    line is treated as a continuation row — and not diagnosed — only if its
    own positional column count matches exactly. This correctly handles
    quoted strings containing `=` (e.g. `"=-#B_BP/2"`), optional trailing
    columns, and arbitrary indentation, without needing the (undocumented)
    per-record column schema.
  - Known limitation: a genuine typo that happens to produce the same
    column count as the preceding record will not be flagged. Accepted
    trade-off — the previous behavior (100% false positives on all these
    documented-but-real syntax patterns) was worse.
- **`$$` continuation**: if the previous physical line (after stripping
  comments) ends with `$$`, the current line is skipped entirely — it's a
  continuation of the previous statement, not a new command line.
- **Comment lines** (`!`, `//`, `#`, `@`, `$`) are never diagnosed. This
  relies on `strip()` correctly leaving comment-only lines with no tokens.

## 4. Known limitations / accepted trade-offs

- Parameter/enum matching is per-module, not per-record (see §2).
- Tabular continuation-row detection can produce false negatives if an
  actual typo happens to match the expected column count.
- `$$` continuation is only used to *suppress* diagnostics on the
  continuation line; the extension does not merge multi-line statements
  into one logical line for completion/hover/symbols/navigation. If a
  command's first token is split across a `$$` boundary in a way that
  confuses those features, that's not currently handled.
- The enum/parameter/command lists are generated once from the 2026 DE/EN
  databases. If SOFiSTiK adds/removes modules, records, parameters, or enum
  values in a future release, the grammar needs to be regenerated (§5) —
  it will not pick up `data/commands/*.json` changes automatically, unlike
  `src/extension.js`, which reads those JSON files at runtime.

## 5. Regenerating the per-module grammar patterns

If `data/commands/sofistik.<version>.<de|en>.json` changes, regenerate the
three per-module pattern arrays in `syntaxes/sofistik.tmLanguage.json` with
a script along these lines (Python, using only the stdlib):

```python
import json

def collect(db, module):
    params, enums = set(), set()
    for rec, val in db.get(module, {}).items():
        params.add(rec.upper())
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str):
                    params.add(item.upper())
                elif isinstance(item, list):
                    enums.update(e.upper() for e in item if isinstance(e, str))
    return params, enums

CONTROL_KEYWORDS = {"END","ENDE","LOOP","ENDLOOP","IF","ELSEIF","ELSE","ENDIF",
                     "LET","STO","DEL","DBG","PRT","TXA","TXB","TXE","HEAD","KOPF","PROG"}
```

For each `module_<NAME>` key in the grammar's `repository`:
1. `params = params_en | params_de`, `enums = enums_en | enums_de` for that
   module (union of the two language databases).
2. Command-list pattern (`support.function.command.sofistik`): the
   uppercase record names of the module (this already exists — only
   regenerate if you're rebuilding everything from scratch).
3. Parameter pattern (`variable.parameter.sofistik`): `params`, sorted,
   alternated in one regex `(?i)(?<!\w)(A|B|...)(?!\w)`.
4. Enum pattern (`constant.language.enum.sofistik`): `sorted(enums - params
   - CONTROL_KEYWORDS)`, same regex shape. Only add the pattern if the
   filtered set is non-empty.

Insert the enum pattern right before the module's trailing
`{"include": "#normalText"}` entry. Validate the result is well-formed JSON
before committing (`Get-Content ... | ConvertFrom-Json`, or any JSON
parser) — a single typo in a 100k+ character file is easy to miss otherwise.

## 6. Building / installing the extension

Ordinarily this is `npm install -g @vscode/vsce && vsce package`, but
**Node.js/npm were not available** in the environment this project was
developed in. [tools/build-vsix.py](tools/build-vsix.py) is a small,
dependency-free Python script that packages the extension folder into a
standard `.vsix` (a zip with `[Content_Types].xml`, `extension.vsixmanifest`,
and the extension files under an `extension/` prefix) by reading the
relevant fields straight out of `package.json`. It mirrors `vsce`'s default
inclusion behavior — everything in the extension folder except what
`.vscodeignore` excludes (`.vscode/`, `.git/`, `node_modules/`, `*.vsix`).

Usage:

```powershell
python tools/build-vsix.py
```

Produces `vscode-sofistik-teddy-<version>.vsix` in the project root. If
Node/npm become available later, prefer the real `vsce package` — it does
additional validation (icon/README checks, manifest schema checks) that the
hand-rolled script does not attempt to fully replicate.

To install the resulting VSIX: VS Code → Extensions view → `...` menu →
"Install from VSIX...", or `code --install-extension <file>.vsix` if the
`code` CLI is on PATH.

## 7. Suggested next steps

- Per-record (not per-module) parameter/enum scoping, if the false
  positive/negative rate from the current flattened approach turns out to
  matter in practice.
- Proper multi-line logical statement handling for `$$` continuations
  across completion/hover/symbols, not just diagnostics.
- A real `npm`/`vsce`-based build pipeline once Node.js is available in the
  target environment, replacing `tools/build-vsix.py`.
- Automated regeneration of the per-module grammar patterns as an npm
  script, checked into the repo (rather than the throwaway scripts used
  during development), so `data/commands/*.json` updates and the grammar
  can't silently drift apart.
