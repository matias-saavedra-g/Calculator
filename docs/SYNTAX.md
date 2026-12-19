# Syntax reference

Type with the normal keyboard. Spaces are optional almost everywhere; `*` is optional
(`2x`, `3 sin x`, `x y`). `^` or `**` is power. Case does not matter for words (`Sin x` = `sin x`),
except Wolfram Language calls, which must be capitalised (`Sin[x]`).

## Numbers and arithmetic

| Input | Result |
|---|---|
| `2^64`, `5!`, `1/3 + 1/6` | exact: `18446744073709551616`, `120`, `1/2` |
| `sqrt(2)`, `√16`, `cbrt 27` | `sqrt(2)` + decimal `1.414213562`, `4`, `3` |
| `15% of 200`, `10 mod 3` | `30`, `1` |
| `pi to 50 digits`, `N[E, 30]`, `numeric sqrt 2` | arbitrary precision decimals |
| `e^(i pi)`, `(3+4i)(1-2i)` | complex numbers: `-1`, `11 - 2i` |
| `sin(30 deg)`, `sin(30°)` | degrees: `1/2` |
| `log(8, 2)`, `ln e^3`, `log10 1000` | logarithms |
| `255 in hex`, `0xff + 1`, `bin 10` | bases |
| `factor 360`, `is 97 prime` | `2^3 × 3^2 × 5`, `Yes` |
| `what is 3 times 4 plus 2` | natural language: `14` |
| `ans * 2` | `ans` = the last successful result |
| `round(2279/1.5, 3)` · `2279/1.5 to 3 decimals` | `1519.333` (see [round](#round)) |

Functions: `sin cos tan cot sec csc asin acos atan sinh cosh tanh ln log log2 log10 exp sqrt cbrt
abs round floor ceil gcd lcm binomial factorial gamma erf zeta max min mod re im arg conjugate isprime
prime fibonacci totient`. Constants: `pi` (π), `e`, `i`, `oo`/`infinity` (∞), `phi`, `tau`, `deg`.

**Phone shortcut:** a function name followed directly by one letter is applied to it:
`sinx` = `sin(x)`, `lnx` = `ln(x)`, `cos2x` = `cos(2x)`, `sinhx` = `sinh(x)`.

A fraction result also shows its decimal value right under the live preview (`2279/3` →
`= 2279/3` and `≈ 759.6666667`), and a decimal result shows its exact fraction, without pressing Enter.

## round

`round(x, n)` rounds to `n` decimal places, like `round(` on the TI-Nspire. `x` can be any
expression that gives a number. Ties go away from zero (`round(2.5)` = `3`, `round(0.125, 2)` = `0.13`):
the exact value is rounded, never a binary float, so there are no `2.675 → 2.67` surprises.

| Input | Result |
|---|---|
| `round(2279/1.5, 3)` | `1519.333` |
| `round(pi, 10)` · `round(2.5)` · `round(-2.5)` | `3.1415926536`, `3`, `-3` |
| `round(1234.5, -2)` | `1200` (negative `n`: tens, hundreds…) |
| `round(sqrt(2) + i/3, 4)` | `1.4142 + 0.3333i` (real and imaginary parts) |
| `2279/1.5 to 3 decimals` · `1/7 rounded to 4 decimal places` | the same in words |
| `pi to 30 digits` · `N[E, 30]` | significant digits instead of decimal places |

Trailing zeros are dropped (`round(2.5, 3)` → `2.5`), as on the TI in Auto mode.

## Variables and functions (`:=`)

`:=` stores a value **until you delete it**, like on the TI-Nspire (and like a MATLAB workspace).
It survives closing the app. `=` keeps its old meaning: an equation to solve, or a value for one line only.

| Input | Meaning |
|---|---|
| `a := 3` | store 3 in `a`. From now on `2a` → `6`, `solve a x = 6` → `x = 2` |
| `f(x) := x^2 + a` · `Define f(x) = x^2 + a` · `f[x_] := x^2` | a function: `f(4)` → `19`, `f(t)` → `t^2 + 3` |
| `g(x, y) := x y` | several parameters: `g(2, 5)` → `10` |
| `r := int t^2 from 0 to 3` · `s := solve 2w = 3` | store the result of a command (`9`, `3/2`) |
| `m := [[1,2],[3,4]]` | matrices: `det m`, `m^2` |
| `x := x + 1` | redefine using the old value |
| `delvar a, f` · `DelVar a` · `clear a` · `Clear[a]` | delete |
| `clear all` · `clearvars` · `clear` | delete everything |
| `x^2 + 1 \| x = 5` · `x^2 + 1 where x = 5` | a value for this line only (TI "with" operator); nothing is stored |

* The right-hand side is evaluated **once**, when you press Enter, with the values that exist then
  (TI behaviour). A name that has no value yet stays a symbol: after `b := c + 1` and `c := 4`, `b` → `5`.
* The variable of a command is never replaced: with `x := 2` stored, `int x^2` is still `x^3/3 + C`,
  `d/dx x^3` is `3x^2` and `solve x^2 = 4` is `x = ±2`. Other stored names are replaced (`int a x` → `3x^2/2 + C`).
* The live preview shows the value but stores nothing; Enter stores it.
* Names: a letter, then letters, digits or `_` (`a`, `v0`, `mass`, `x_1`, `θ`). Built-in names
  (`pi`, `e`, `i`, `sin`, `ans`, words like `to`, `in`, `for`…) can't be redefined.
* Library → **Vars** lists everything stored: tap to insert a name, ✕ to delete it. Tab also completes your names.

## Units

`<amount> <unit> to <unit>` converts. No mode to switch: it is recognised when the text before
`to` is an amount with a unit and the text after it is a unit. `in`, `into`, `as` and `▸` also work.

| Input | Result |
|---|---|
| `1 mm to in` · `mm to in` | `0.03937007874 in` |
| `227 kJ/kg to kcal/kg` · `227 kilojoules per kilogram to kilocalories per kilogram` | `54.2543021 kcal/kg` |
| `100 °C to °F` · `100 C to F` · `-40 F to C` · `300 K to C` | temperatures (with their offsets): `212 °F`, `-40 °C`, `26.85 °C` |
| `60 mph to km/h` · `50 km/h ▸ m/s` | `96.56064 km/h`, `13.88888889 m/s` |
| `20 m² to ft²` · `1 kWh to MJ` · `1 atm to psi` · `1 GiB to MB` | area, energy, pressure, data |
| `5 ft + 3 in to cm` | sums of amounts → `160.02 cm` |
| `2279/1.5 kJ to kcal` · `sqrt(2) m to ft` · `L m to ft` | the amount is any expression, or a stored variable |
| `1 mm to kg` | error: "Can't convert millimeter [length] to kilogram [mass]" |

* Every SI prefix works with every unit (`µm`, `MJ`, `GPa`, `ns`), as do full names and plurals
  (`kilometers per hour`), `^2`/`²`, `/` and `per`.
* `cal`/`kcal` is the **thermochemical** calorie, 4.184 J (the food-label calorie). The
  international-table calorie is `cal_it` (4.1868 J).
* `C` and `F` alone mean °C and °F when converting temperatures (not coulomb / farad).
* The result keeps the full precision in "More digits" and the copy value (and `ans`) is the
  number alone, so `ans * 2` works. A "Conversion factor" row shows what 1 unit is.
* Library → **Units** has the common units to tap in.

## Chilean currencies (CLP, UF, USD, UTM, EUR)

Converted with the day's values (UF, dólar observado, euro, UTM), which the app downloads when it
opens with internet and keeps for offline use (see DECISIONS.md §17). Names are case-insensitive and
Spanish works: `pesos`, `dólares`, `euros`, `unidades de fomento`, `en`, `a`.

| Input | Result |
|---|---|
| `3 uf to clp` · `3 uf en pesos` | `124 650.06 CLP` and the rate `1 UF = 41 550.02 CLP` |
| `1 uf` · `2 utm` · `100000 clp` | no target: in pesos (pesos: in UF, USD and UTM) |
| `50000 pesos en dólares` · `$1000000 to uf` · `1000 to usd` | a bare `$` or bare number is pesos |
| `US$ 20 to clp` · `20 euros a pesos` | |
| `3 uf + 200 usd to clp` · `2*(3 uf - 1 utm) ▸ usd` | any expression mixing currencies |
| `10 uf to usd, eur` | several targets |
| `rates` · `tasas` | today's values and when they were downloaded |

* The subtitle shows the date each value is valid for and where it came from; if the last download
  is more than a day old, a row says the rates are offline and how old they are.
* A stored variable with the same name (`uf := 2`) wins over the currency.
* Amounts in pesos are rounded to the peso unless they have cents (1 UF); the copy value keeps every digit.

## solve

Any input containing `=`, `<`, `>`, `<=`, `>=` is solved automatically; `solve` makes it explicit.

| Input | Result |
|---|---|
| `2x + 2 = 0`, `solve x^2 - 4 = 0` | `x = -1`;  `x = -2,  x = 2` |
| `(5.51 + x) 0.5 = 6`, `x^2 = 2` | `x = 649/100` with `x ≈ 6.49` under it: every answer that is not a whole number also shows its decimal |
| `solve x^2 = 4 for x`, `ax^2 + bx + c = 0 for x` | choose the variable |
| `x^2 + y^2 = 25, x - y = 1` | systems (comma or `and`) |
| `x^2 < 4`, `2x + 3 >= 7` | inequalities: `-2 < x < 2` plus interval notation |
| `sin(x) = 1/2` | principal solutions **and** the general solution with n ∈ ℤ |
| `cos(x) = x`, `x^5 - x + 1 = 0` | numeric roots when no closed form exists |
| `roots of x^3 - 6x^2 + 11x - 6` | `x = 1, 2, 3` |

## int (integrals)

| Input | Meaning |
|---|---|
| `int x^2` · `integrate x^2` · `integral of x^2` · `antiderivative of x^2` | indefinite → `x^3/3 + C` |
| `int x e^x dx` · `int x*y dy` · `int x*y wrt y` · `int x^2, x` | choose the variable |
| `int x^2 from 0 to 1` · `int x^2 dx from 0 to 1` · `int x^2 from x=0 to 1` | definite → `1/3` |
| `int_0^1 x^2 dx` · `int_(0)^(pi/2) cos x` | sub/superscript style bounds |
| `int x^2 x=0..3` · `int x^2, x, 0, 3` · `int x^2 over 0..3` | other definite forms |
| `int e^(-x^2) from -oo to oo` · `int 1/x^2 from 1 to oo` | improper integrals |
| `int 1/x from 1 to oo` | `∞` + "The integral diverges" |
| `int x^x from 0 to 1` | no closed form → numeric `0.7834305107…` |
| `Integrate[f, x]` · `Integrate[f, {x, a, b}]` · `∫ x^2` | Wolfram / symbol forms |

## sum / prod

| Input | Meaning |
|---|---|
| `sum 1 to 100` · `sum 1..100` · `sum from 1 to 100` | every integer from 1 to 100 → `5050` |
| `sum of all numbers between 1 and 100` | same, in words (bounds inclusive) |
| `sum 1 to 99 step 2` | 1 + 3 + … + 99 → `2500` |
| `sum 1 to 10^9` | instant (closed form) → `500000000500000000` |
| `sum k^2 from 1 to 10` · `sum k^2, k, 1, 10` | a series, variable inferred → `385` |
| `sum 1/n^2 from n=1 to oo` · `sum i for i = 1 to 100` | explicit variable, infinite series → `π^2/6` |
| `sum 3, 5, 7` · `sum [1, 2, 3]` | a list of values |
| `prod 1 to 5` · `product of k from k=1 to 5` | products → `120` |
| `Sum[k, {k, 1, 100}]` · `∑` | Wolfram / symbol forms |

## Derivatives, limits, series, algebra

| Input | Result |
|---|---|
| `d/dx x^3 e^x` · `derivative of sin(x)^2` · `diff x^2 y wrt y` | derivatives |
| `second derivative of x^4` · `3rd derivative of …` · `d^2/dx^2 …` | higher order |
| `derivative of x^2 at x=3` | evaluated → `6` |
| `lim x->0 sin(x)/x` · `limit of (1+1/x)^x as x->oo` · `limit of 1/x as x -> 0+` | limits, one-sided with `+`/`-` |
| `taylor series of cos x` · `series e^x at 0 order 4` | series |
| `factor x^3 - 8` · `expand (x+1)^4` · `simplify sin(x)^2 + cos(x)^2` | algebra |
| `partial fractions 1/(x^2-1)` | `apart` |
| `x^2 + y where x = 3, y = 1` · `x^2 + y \| x = 3, y = 1` | substitution (this line only) |
| `x^2 - 5x + 6` (bare expression) | simplified, expanded, factored, roots, derivative, integral |

## Matrices

`det [[1,2],[3,4]]`, `inverse of [[1,2],[3,4]]`, `transpose …`, `eigenvalues of [[2,1],[1,2]]`,
`rank …`. Typing a bare square matrix also shows its determinant and inverse.

## Wolfram Language subset

Capitalised `Head[args]` calls are translated (lists `{…}` become matrices / specs):

`Solve[x^2 == 2, x]`, `Solve[{x + y == 3, x - y == 1}, {x, y}]`, `Integrate[f, x]`,
`Integrate[f, {x, a, b}]`, `D[f, x]`, `D[f, {x, n}]`, `Sum[f, {k, a, b}]`, `Product[…]`,
`Limit[f, x -> a]`, `Series[f, {x, a, n}]`, `Factor[…]`, `Expand[…]`, `Simplify[…]`,
`FullSimplify[…]`, `Apart[…]`, `N[x]`, `N[x, digits]`, `FactorInteger[n]`, `PrimeQ[n]`,
`Det[m]`, `Inverse[m]`, `Transpose[m]`, `Eigenvalues[m]`, `MatrixRank[m]`, `BaseForm[n, 16]`,
and functions `Sin[x]`, `Sqrt[x]`, `Log[x]`, `Exp[x]`, `ArcTan[x]`, `Abs[x]`, `Gamma[x]`, …
Constants `Pi`, `E`, `I`, `Infinity`, `Degree`, `GoldenRatio`. Nested calls work:
`1 + Integrate[x, {x, 0, 2}]` → `3`.

## LaTeX

Math written in LaTeX is accepted as typed. It's detected by a backslash (or `^{` / `_{`), so
plain and Wolfram input are unaffected. Surrounding `$…$`, `$$…$$`, `\(…\)` and `\[…\]` are ignored.

| Input | Result |
|---|---|
| `\frac{1}{2} + \frac{1}{3}` · `\sqrt{16}` · `\sqrt[3]{27}` · `2^{10}` | `5/6`, `4`, `3`, `1024` |
| `e^{i\pi}` · `\left( \frac{1}{2} \right)^{2}` · `\left| -5 \right|` | `-1`, `1/4`, `5` |
| `\int x^2\,dx` · `\int_0^1 x^2 \, dx` · `\int_{-\infty}^{\infty} e^{-x^2} \mathrm{d}x` | `x^3/3 + C`, `1/3`, `sqrt(π)` |
| `\sum_{n=1}^{\infty} \frac{1}{n^2}` · `\prod_{k=1}^{5} k` | `π^2/6`, `120` |
| `\lim_{x \to 0} \frac{\sin x}{x}` · `\lim_{x \to 0^+} \frac{1}{x}` | `1`, `∞` |
| `\frac{d}{dx} x^3` · `\frac{d^2}{dx^2} x^4` · `\frac{\partial}{\partial y} x y^2` | `3x^2`, `12x^2`, `2x*y` |
| `\sin^2 x + \cos^2 x` · `\log_{2} 8` · `\ln e^{3}` · `\binom{5}{2}` | `1`, `3`, `3`, `10` |
| `x^2 \leq 4` · `3 \cdot 4 \times 2` · `6 \div 4` · `90^\circ` | `-2 ≤ x ≤ 2`, `24`, `3/2`, `π/2` |
| `\begin{vmatrix} 1 & 2 \\ 3 & 4 \end{vmatrix}` · `\det \begin{pmatrix} … \end{pmatrix}` | determinant `-2` |
| `\text{factor } x^2 - 1` | text is passed through as words |

Supported: `\frac \dfrac \tfrac \sqrt \binom \int \sum \prod \lim \frac{d}{dx}`, `\left \right`,
`\cdot \times \div \le \leq \ge \geq \neq \to \infty \pi \circ`, `\lfloor \rfloor \lceil \rceil`,
`\sin \cos \tan \ln \log \log_b \exp …`, `\mathrm{} \text{} \operatorname{}`, every Greek letter
(`\alpha` … `\Omega`), the spacing commands `\, \; \quad`, and `matrix pmatrix bmatrix vmatrix array`.
An unknown command is reported (`unsupported LaTeX command \foo`) instead of guessed.
Typing `\fr` + Tab completes `\frac{}{}`.

## Greek letters

`α β γ … ω` and `Γ Δ … Ω` (from the library, LaTeX, or a Greek keyboard) are ordinary variables:
`solve 2θ - π = 0` → `θ = π/2`, `d/dθ sin(θ)^2`, `int cos θ dθ`, `λ^2 - 4 = 0`.
`π` is the constant pi. Adjacent letters multiply as usual (`αx` = `α·x`).
