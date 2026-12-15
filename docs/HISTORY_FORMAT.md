# History storage and JSON format

## Where it lives

`/data/data/com.mattia.calculator/files/history.json`, which is app-private storage, so no
permission is needed and other apps can't read it.

* Written after every change with `android.util.AtomicFile` (write a temp file, then rename), so a
  crash or power loss mid-write cannot corrupt it. An unreadable file is copied to
  `history.json.corrupt` instead of being overwritten.
* Capped at 10 000 entries (oldest dropped).
* **Android backup**: `data_extraction_rules.xml` / `backup_rules.xml` include only `history.json`
  in Google cloud backup and device-to-device transfer, not the ~9 MB Python runtime cache Chaquopy extracts.

## Export / import

Menu ⋮ → **Export history…** opens the system file picker (Storage Access Framework) with a name
like `calculator-history-20261122-1705.json`. It can save to Downloads, Drive, a USB stick, etc.
**Import history…** reads such a file and **merges** it by `id`, so importing twice doesn't
duplicate. Importing also accepts a bare JSON array of entries.

## Format (version 1)

```json
{
  "app": "Calculator",
  "format": 1,
  "exportedAt": "2026-11-22T17:05:12-03:00",
  "entries": [
    {
      "id": "0350c5c4-299d-4c56-895c-ea23a18c28c1",
      "input": "solve x^2=2",
      "rows": [
        { "t": "x = -sqrt(2),  x = sqrt(2)", "s": "Solve  x^2 = 2  for x", "c": "x = -sqrt(2),  x = sqrt(2)" },
        { "t": "x ≈ -1.414213562,  x ≈ 1.414213562", "s": "Decimal approximation", "c": "x ≈ -1.414213562,  x ≈ 1.414213562" }
      ],
      "ok": true,
      "timestamp": 1795377488793,
      "ms": 11
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `app`, `format` | file identification / schema version (readers ignore unknown fields) |
| `exportedAt` | ISO-8601 time of export; `null` in the internal file |
| `entries[]` | oldest first |
| `id` | random UUID, used to merge imports |
| `input` | exactly what was typed |
| `rows[]` | engine answer lines. `t` = title shown, `s` = subtitle (what was computed), `c` = copy value (also what `ans` uses) |
| `ok` | `false` for errors and timeouts (kept so you can fix and re-run them) |
| `timestamp` | Unix epoch milliseconds |
| `ms` | engine compute time |

The row format is the same `{t, s, c}` the Flow Launcher plugin uses, so the two can share tooling.
For example, all inputs (Nushell): `open calculator-history-*.json | get entries.input`.

## Stored variables: `files/variables.json`

The definitions made with `:=` live in a second file, written the same atomic way and included in
Android backup / device transfer. They are not part of history exports.

```json
{
  "app": "Calculator",
  "format": 1,
  "vars": [
    { "name": "a", "params": [], "value": "3", "shown": "3" },
    { "name": "f", "params": ["x"], "value": "x**2 + 3", "shown": "x^2 + 3" },
    { "name": "m", "params": [], "value": "Matrix([[1, 2], [3, 4]])", "shown": "[[1, 2], [3, 4]]" }
  ]
}
```

| Field | Meaning |
|---|---|
| `name` | the variable or function name |
| `params` | parameter names of a function; empty for a variable |
| `value` | the value in SymPy syntax (`sstr`), as computed when it was defined; the engine parses it back |
| `shown` | the same value formatted for the screen |

The engine is stateless: the app sends the `vars` list with every request, and the engine answers a
`:=` or `delvar` with a `store` change (`{"set": {...}}`, `{"del": [names]}` or `{"clear": true}`)
that the app applies after Enter.
