# Design decisions

Each entry gives the decision, the alternatives that were considered, and why this one was picked.
Research was done on 2026-11-22. Sources are at the bottom.

## 1. CAS engine: SymPy on the phone (Chaquopy), not a Java CAS or a home-made one

| Option | Verdict |
|---|---|
| **SymPy 1.14 in embedded CPython 3.14 via Chaquopy 17.2** ✅ | Same engine as the Flow Launcher plugin, so the same grammar, the same answers and an already-tested parser. Full Risch / Meijer-G / Gosper / Gruntz implementations. Pure-Python wheels install cleanly. Chaquopy 17.2 officially supports AGP 9.5 and Python 3.10–3.15. |
| Symja / MathEclipse (Java, Mathematica-like syntax) | Native JVM, but its Android builds lag behind its desktop builds and it would mean rewriting the whole natural-language layer. Its Wolfram syntax was the attraction, so instead the engine got a Wolfram-Language translator (see SYNTAX.md). |
| Server / Wolfram Alpha API | Needs network and an API key, adds latency, and sends your queries off-device. Rejected: a calculator must work offline. |
| Write a CAS in Kotlin | Years of work to match SymPy's integration. Rejected. |

Cost: the APK is ~39 MB (CPython + SymPy). For a phone calculator in 2026 that's acceptable, and in exchange it is a real CAS.

**Python 3.14** matches the Python installed on this PC, which Chaquopy needs at build time for pip
and `.pyc` compilation, and the plugin's own bytecode (`cpython-314`). Chaquopy recommends ≥ 3.13
for 16 KB-page devices (Android 15+ hardware). **SymPy 1.14.0** is the latest release, and
**mpmath 1.3.0** is pinned because SymPy 1.14 requires `mpmath < 1.4`.

## 2. Engine in a separate process with a watchdog

The engine runs in the `:engine` process, reached through a bound `Service` + `Messenger`.
Python can't be interrupted from another thread, so killing the process is the only reliable
timeout (the Flow plugin uses a killable `worker.py` subprocess for the same reason). Limits:
**8 s** for the live preview and **45 s** after Enter. An engine crash or OOM can't take the UI down.
Requests are serialised: a newer preview cancels an older one that hasn't been sent yet. One that is
already computing finishes or hits its watchdog. Verified on the emulator with `100000000!`.

## 3. Preview vs. full result

The preview (debounced 250 ms) runs with `quick=true`. That skips the expensive extras of a bare
expression (roots, derivative, antiderivative, alternative simplifications), so typing stays fluid.
Enter runs the full analysis and stores it in history.

## 4. UI toolkit and design: Jetpack Compose + Material 3

* **Compose** is Google's recommended UI toolkit; there are no XML layouts. **Material 3 1.5.0**, whose
  Expressive components became stable in 1.5.
* **Dynamic colour** (Material You) on Android 12+, M3 baseline scheme below that, automatic dark theme.
* **"As simple as possible":** one screen, a small top app bar (title + history + overflow), the
  calculation "tape" (newest at the bottom, right next to where you type, like a terminal), one input
  panel, one accessory bar. Default M3 typography; results in `headlineSmall`, inputs in monospace so
  `x^2` and brackets read clearly.
* Components follow M3 guidance: a *filled icon button* for the primary action (↵), a *filled tonal
  icon button* for Tab, an *icon toggle button* + floating card with *secondary tabs* for the library,
  *modal bottom sheets* for search and help, *dropdown menus* for overflow and per-entry actions,
  *snackbars* for confirmations.
* **Library instead of a chip row** (2026-12-05): the scrolling row of completion chips was replaced
  by one library button that opens a TI-Nspire-style catalog. It's a floating card over the history
  rather than a bottom sheet: a modal sheet would take focus and close the keyboard, and the card makes
  it obvious you haven't left the screen. Completions are still there, through the ghost text and Tab.
* **Edge-to-edge** (mandatory when targeting 35+) with proper inset handling. **Predictive back** is
  enabled. Android 13+ themed (monochrome) launcher icon.
* **State-based `BasicTextField`** (`TextFieldState`), the current API: the old value/`VisualTransformation`
  overload is deprecated in Compose 1.13. The ghost text is an `OutputTransformation` with a styled span.

## 5. Keyboard: the system keyboard, nothing custom

You asked for the keyboard you use everywhere, so the field is `KeyboardType.Text`, not a
calculator keypad or number pad. Autocorrect and capitalisation are off, and the "Go" action
evaluates. The calculator-specific helpers (Tab, completions, history, search) live in an accessory
bar that sits on top of the keyboard, the way terminal apps do it. Details: INPUT.md.

## 6. Shell-like memory: fish autosuggestions + nushell/fzf search

* fish: gray inline suggestions from history (Tab/→ accepts), ↑/↓ filtered by what you typed, de-duplication.
* fzf/Ctrl+R: a fuzzy search sheet with highlighted matches and a recency tie-break.
* Implemented in pure Kotlin (`input/Completions.kt`, `input/Fuzzy.kt`) with JVM unit tests.

## 7. History: JSON in app-private storage, exportable

* JSON (kotlinx.serialization) rather than Room/SQLite: you asked for exportable JSON, the data is
  small (capped at 10 000 entries), and one human-readable file is easy to back up, diff and import.
  The internal file and the export use the same format.
* `AtomicFile` for crash safety. Export/import via the Storage Access Framework, so **no storage permissions**.
* Included in Android Auto Backup / device transfer. The Python cache is excluded.
* Format spec: HISTORY_FORMAT.md.

## 8. Toolchain versions ("latest, Android 17-ready")

| Component | Version | Why |
|---|---|---|
| Gradle | **9.9.2** (wrapper, SHA-256 pinned) | Latest release (2026-11-19). AGP 9.5 needs ≥ 9.6.0 |
| Android Gradle Plugin | **9.5.2** | Latest stable; supports API 37 |
| Kotlin | **2.4.21** | Latest stable. AGP 9 **built-in Kotlin**, so no `org.jetbrains.kotlin.android` plugin. The Compose compiler plugin has the same version as Kotlin |
| JDK | **Temurin 21.0.13 LTS** | AGP 9.5 needs JDK 17+; 21 is the LTS Android Studio ships |
| compileSdk | **37.2** (Android 17 QPR) | Compose 1.13 requires compiling against ≥ 37.1 |
| targetSdk | **37** (Android 17) | Opts into Android 17 behaviour. Minor SDK levels can't be targeted |
| minSdk | **26** (Android 8.0) | Chaquopy needs 24+. 26 gives `java.time` without desugaring |
| Compose BOM / Material 3 | **2026.11.01 / 1.5.0** | Latest stable |
| Chaquopy | **17.2.0** | Latest. Adds AGP 9.5 support |
| ABI | **arm64-v8a** | Every current phone. Python ≥ 3.12 is 64-bit only. x86_64 can be added for emulators with `-Pcalc.abis=arm64-v8a,x86_64` |

## 9. Release build

R8 minification + resource shrinking. Signed with a dedicated RSA-4096 key (PKCS12, valid until
2054) whose secrets live in a git-ignored `.env`; environment variables override it for CI.
APK Signature Scheme v2 (minSdk 26 doesn't need v1). See BUILD.md.

## 10. Small extras that came almost free

* `ans`, live preview tap-to-copy, long-press menu (copy result / any row / input, delete).
* Hardware-keyboard shortcuts (Tab, Ctrl+R, ↑/↓, Enter), handy with scrcpy.
* "Calculator" in the text-selection menu of other apps (`ACTION_PROCESS_TEXT`).
* `sinx` → `sin(x)` phone shortcut (found while testing with real Gboard key taps).

## 11. LaTeX input: a translator in front of the parser

LaTeX is rewritten into the engine's own syntax (`latex()` in `calc_engine.py`) before the Wolfram
translator and `clean()` run, the same way Wolfram Language is handled. SymPy's `parse_latex` was not
used: it needs the ANTLR runtime (or Lark), returns bare expressions without the natural-language
handlers (no `+ C`, no numeric fallback for definite integrals, no labels), and fails on partial input
while you type. The translator only runs when the input contains `\`, `^{` or `_{`, so existing input
cannot change meaning. A big operator that starts the input (`\int`, `\sum`, `\lim`, `\frac{d}{dx}`)
becomes the matching command (`int … from … to …`) so it gets the same answers as typed input.

## 12. Things deliberately left out

Custom keypad (against the brief), cloud sync, accounts, analytics, ads, plots, step-by-step solutions. These are good candidates for later. (Units were on this
list until 1.2.0, see 14. The network permission was on it until 1.3.0, see 17.)

## 13. Stored variables: `:=` like the TI-Nspire, kept by the app (2026-12-15)

* **Syntax.** `:=` stores (TI-Nspire, Maple, Pascal); `=` stays an equation, so nothing that worked
  before changes meaning. Also `Define f(x) = …` (TI), `f[x_] := …` (Wolfram), `delvar` (TI) and
  `clear` / `clear all` / `clearvars` (MATLAB). The TI "with" operator `|` was added for one-line values.
* **Evaluate once, at definition** (TI and MATLAB semantics) rather than storing a formula that is
  re-evaluated: what you see when you press Enter is what is stored. Names without a value stay
  symbols and are filled in later, so the order of definitions rarely matters.
* **The app owns the state, not the engine.** The engine process is killed on every timeout, so
  anything kept there would vanish. `variables.json` (AtomicFile, like the history) is sent with each
  request; the engine caches the parsed list while it is unchanged. Values are stored as SymPy text,
  readable in the file and parsed back with a restricted namespace.
* **Preview never stores.** The engine reports the change in quick mode too; the app applies it only after Enter.
* **The variable of a command is not replaced.** On a real TI, `x:=2` followed by `solve(x^2=4,x)` fails
  until `DelVar x`. Here the variable of `int`/`d/dx`/`series`/`solve` is chosen first and kept
  symbolic, so a stored `x` never breaks calculus.
* **Library tab "Vars"** is the workspace view (MATLAB/Octave): every definition with its value,
  tap to insert, ✕ to delete.

## 14. Units: Pint, offline, recognised without a mode (2026-12-15)

| Option | Verdict |
|---|---|
| **Pint 0.26 (pure Python)** ✅ | ~1000 units with every SI prefix, plurals and full names (`kilojoules per kilogram`), affine temperatures, dimensionality errors. Pure-Python wheels, so Chaquopy installs it like SymPy. BSD-3. Adds ~1 MB. Its own expression parser handles `5 ft + 3 in`. |
| `sympy.physics.units` | Already in the APK, but units are plain scale factors: no °C/°F offsets, few aliases, no plural/full-name parsing, and converting means building the unit expressions ourselves. |
| A web API | Needs network permission and sends queries off-device. Rejected for the same reasons as in 1: the calculator works offline. |

Pint loads in ~0.6 s on a desktop, so it is imported on a background thread after warm-up instead of
delaying start-up. Conversions are recognised only after every command failed to match, so no
existing input changes meaning. The calorie is the thermochemical one (4.184 J), which is what
nutrition labels use.

## 15. round() and the decimal under the preview (2026-12-15)

`round(x, n)` matches the TI-Nspire: `n` decimal places, ties away from zero (SymPy's own `round` is
banker's rounding: `round(2.5)` = `2`). It is a SymPy function, so it rounds the exact value and stays
symbolic until its argument has a value (`round(x, 2) | x = 1/3`). The engine already returned a decimal
row next to every exact fraction; the live preview now shows that second row, so `2279/3` gives its
decimal without pressing Enter.

## 16. How this release was built (process note)

The three features were written in one session, not by parallel sub-agents. Research on 2026-12-15:
Anthropic reports multi-agent runs use ~15× the tokens of a chat and calls coding "less
parallelizable" than research; Cognition argues parallel agents that don't share context make
conflicting decisions; community reports agree that git worktrees prevent file collisions but not
semantic conflicts. All three features change the same function (`interpret()`), the same parser
(`P()`) and the same library, and they interact (`to` for units vs `to 3 decimals` vs `sum 1 to 100`;
variable names vs unit names), so parallel agents would have re-read the same code and produced
overlapping edits to reconcile.

## 17. Chilean currencies: daily rates from findic.cl, cached, with two fallbacks (2026-12-15)

UF, dólar observado, euro and UTM change daily or monthly, so unlike units they cannot ship inside
the APK. This is the one place the app uses the network: `RatesStore.kt` downloads the values (a plain
GET, generic User-Agent, nothing you type) when the app opens or returns to the foreground and the last
download is more than 3 hours old, and keeps the last good one in `rates.json`. Conversions then work
offline, and when the rates are more than a day old the result says so. The engine gets the rates with
every request, like the stored variables (13), and converts them itself (they are not Pint units).

Tested on 2026-12-15 (live probes) and researched on Reddit (via `agy`) and GitHub:

| Source | Verdict |
|---|---|
| **findic.cl** ✅ primary | No key, no cost, and no usage limits, says the site; data from the Banco Central de Chile. One call returns UF, dólar, euro, UTM. Values matched the SII's UTM table and boostr. Used by other GitHub projects as the fallback to mindicador. |
| **api.boostr.cl** `/economy/indicators.json` ✅ fallback 1 | No key for the economy endpoints (other boostr APIs are paid), behind Cloudflare with a 4 h cache and rate limit headers. Used by the devsChile community bot (`devschile/huemul`). |
| **mindicador.cl** ✅ fallback 2 | The long-standing community API that most GitHub projects use, but on 2026-12-15 it accepted the TLS connection and never answered, and GitHub/Reddit reports describe frequent 5xx and stale values. Kept last. |
| CMF Chile API (`api.cmfchile.cl`) | Official regulator, but needs a personal API key with a 10 000 requests/month quota. A key inside a public APK would be shared by every install. |
| Banco Central BDE web services | The primary source, but requires a registered account (user and password) in every request. Same problem. |
| gael.cloud | No key, but returned a UTM of 69 542 when the SII says 72 802 for December 2026: stale. Rejected. |
| Fintual API | Its public endpoints are fund share prices, not UF or dollar values, and `real_assets/.../days` now needs a bearer token. |
| Global66 | No public unauthenticated rates endpoint (`exchange-rate/public` returns 403); its APIs are for business accounts. |
| Frankfurter, open.er-api, fawazahmed0 currency-api | No key, but only USD/EUR/CLP (no UF or UTM), and a market rate rather than the dólar observado. Not needed while the Chilean sources work. |

A download is accepted only if it has UF and USD in plausible ranges (a broken source must not change
your results); values outside their range are dropped. A bare `$` means pesos, as it does in Chile.

## Sources

* Gradle releases: https://docs.gradle.org/9.9.2/release-notes.html, https://services.gradle.org/versions/current
* AGP release notes / compatibility: https://developer.android.com/build/releases/gradle-plugin
* Built-in Kotlin (AGP 9): https://developer.android.com/build/migrate-to-built-in-kotlin
* Android 17 SDK setup: https://developer.android.com/about/versions/17/setup-sdk
* Compose BOM: https://developer.android.com/develop/ui/compose/bom/bom-mapping
* Material 3 for Compose releases: https://developer.android.com/jetpack/androidx/releases/compose-material3
* State-based text fields: https://developer.android.com/develop/ui/compose/text/migrate-state-based
* `InterceptPlatformTextInput`: https://developer.android.com/reference/kotlin/androidx/compose/ui/platform/InterceptPlatformTextInput.composable
* Material 3 guidelines (dynamic colour, chips, sheets): https://m3.material.io/
* Chaquopy docs and changelog: https://chaquo.com/chaquopy/doc/current/android.html, https://chaquo.com/chaquopy/doc/current/changelog.html
* SymPy integration internals: https://docs.sympy.org/latest/modules/integrals/integrals.html
* Pint: https://github.com/hgrecco/pint, https://pint.readthedocs.io/
* Anthropic, multi-agent research system: https://www.anthropic.com/engineering/multi-agent-research-system
* Cognition, "Don't Build Multi-Agents": https://cognition.ai/blog/dont-build-multi-agents
* Claude Code worktrees: https://code.claude.com/docs/en/worktrees
* findic.cl API: https://findic.cl/docs · boostr: https://boostr.cl · mindicador: https://mindicador.cl
* CMF API key quota: https://api.cmfchile.cl/uso-de-api-key.html · SII UTM 2026: https://www.sii.cl/valores_y_fechas/utm/utm2026.htm
