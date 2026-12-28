# diablo4-character-intelligence
Diablo IV character management, build analysis and performance simulation.

## Local experimental builder

Use Python 3.12 and a modern browser with `JSON.rawJSON` and `JSON.parse`
reviver source support. The editor stays disabled until those features work
and the local catalog loads. If startup fails, update the browser or check
the local server as indicated, then reload. No packages, accounts or network
access beyond loopback are required. From the repository root run

```sh
python -m unittest -v
python builder_server_v11.py
```

Open http://127.0.0.1:8765/ and stop with Ctrl+C. Use `--port 8767` if needed.
Use one server process per checkout. Keep the server local. No simulation or
gameplay validation is provided.

### Try a comparison

1. Select Training build. Expand Whirlwind rank to see 15 purchased and two grants of 3.
2. Under Equipment slots change the Hands value to `null`. Recalculate. Rank drops
   from 21 to 18. The illustrative coefficient changes from 2.1 to 1.8.
   Expand Sources for forward and reverse links. The rank table reads the effective rank through a typed rule edge. There is no interpolation.
3. Reset draft restores the selected revision. Save a copy creates an independent
   build from your current draft. Save revision appends to the loaded revision if it is still current.
   Compare with any earlier revision of the same class, version and scenario.
   Selection changes discard unsaved edits. A blank change means no comparable value.
4. Select the unimplemented class to try shared statistics. New character starts
   empty. Enter a name and class, edit the JSON sections and click Create character.
   Missing base stats hold totals. Use explicit zeros where known.

Saved revisions live in `.local/characters.json`. Back up this file separately.
The examples in `characters.json` are never modified by the server. All values,
coefficients, ranges and examples are synthetic. The editor stores manual inputs.
It cannot establish in-game legality, full coverage or patch applicability.

### Move a single saved configuration

Select a revision and click **Export saved revision**. The server reads that
exact revision from storage. Save changes first to include them. Select
**Import configuration** to open a JSON file as a fresh local character at
revision 1. This replaces the active draft. It never updates the source, even
when the same file is imported twice. Use **Save revision**, **Save a copy**,
**Reset draft** and **Compare with** as usual. To try a clean destination,
stop the server and restart with `python builder_server_v11.py --store PATH`
using a new empty folder. Reuse that folder to reopen the import.

The UTF-8 JSON object has these fields.

| Field | Version 1 contract |
| --- | --- |
| `format`, `version` | `"character-builder/configuration"` and integer `1` |
| `source` | Saved `id` and positive integer `revision`, treated as unverified labels |
| `origin` | Optional earliest reported source, retained across exports |
| `configuration` | Character `schema` 1, `name`, `class`, `client`, `mechanics` and input sections |

The input sections are `base`, `equipment`, `assignments`, `skills`, `paragon`,
`scenario` and `class_config`. See `characters.json` for examples before
local metadata is removed. Optional inputs include `skill_budget`, `conditions`,
`difficulty`, `environment`, `profile`, `gear_overrides`, `attachments`,
`glyphs`, `point_budget`, `paragon_limit` and an `extensions` object for
additional inert JSON data. Unknown top-level fields fail validation. Numeric
values retain precision through editing and storage. Use decimal strings for
stats when trailing zeros matter. Keep unknown values as JSON null.
Use each JSON key only once within an object, including escaped spellings
of the same key. Range endpoints are ordered by exact decimal value.
Advanced numeric controls preserve decimal input and require safe whole
numbers for integer edits. Correct invalid edits before saving.

Version 1 validates the input shapes before checking for missing dependencies.

- Items and Paragon nodes contain stat maps, optional tooltip lines, grants
  and a condition name. Items also carry a slot and can include an ID, name,
  unique identity and two ordered range endpoints.
- Profiles may store item affixes, weapon cards, ranks, set membership and
  charm capacity. Skills may include rank, legacy modifier count and
  modifier ranks. Paragon may be a list of node IDs. Board attachments
  describe order, paired links and rotations. Glyphs carry an ID, radius
  and level index. Profile scenario values and conditions are scalars or null.
- Use `extensions` for bounded, inert JSON. Class-specific settings outside
  weapon, technique and expertise rank, and environment and difficulty
  details, are opaque to the portable editor. They remain subject to the
  same size, depth, type and reserved-name checks. New fields in structured
  items, nodes, allocations or boards require a schema mapping or their
  own supported `extensions` object.

A missing pack or different client holds calculation. Unsupported classes
retain shared calculations where defined. The editor retains unequipped
items in unfamiliar slots and flags them without changing supported results.
An equipped item in an unknown slot holds calculation until unassigned or
supported. Invalid assignments are rejected. Imported profiles use the generic
editor and stay held because a file cannot establish a trusted local binding.
Portable inputs cannot activate advanced panels, extension code or measurements.
For non-default installed packs only compatible shared rules are used on
portable records without a profile. An extension with a different source
schema needs an explicit mapping before export.

Limits include 256 KiB per file and encoded export, 32 levels and 10,000
values in the configuration, 256 characters per identifier and 16,384 per
text value. Numeric inputs allow up to 100 characters and adjusted decimal
exponents from −100 through 40. Duplicate keys, nonfinite numbers, unsupported
format versions, unsafe field names and embedded local metadata are rejected.
The size check for each imported record, copy and revision includes the
final local ID, revision and reported origin before the store changes.
Files omit local ancestry, locks, results, receipts and runtime permissions.
Recognized local fields, including credential and calculated-total aliases,
are excluded on export and rejected on import, even in nested extension data.
The checks cannot identify secrets disguised as ordinary values.
Review free text, input fields and source identifiers before sharing. Keep
credentials and private information out of character inputs.

### Inputs and limitations

Each equipment key identifies one instance. Use its exact slot for assignment.
Each item has a slot, stats and grants. Optional fields include unique (a shared
identity), range (weapon card endpoints), and when (a boolean scenario key).
Paragon entries have stats and optional when. Omission of a contribution means
it is absent from this illustration. An explicit null base value is unknown.
An unresolved condition holds affected rules. Skill purchases are separate from
item grants. Technique is stored only. No other class rules are registered.

For single-line comparison tests an item can supply a lines dictionary instead
of a direct stat value, e.g. `"lines":{"Strength":"+160 Strength [140-180]"}`.
Use one of stats or lines per stat. Exact labels, units and optional ordered bands
are required. Ambiguous or qualified text holds the affected stat. This narrow
format does not parse general tooltips or infer equipment eligibility.

The HTTP layer delegates to `builder_v11.evaluate` with an explicit class handler.
The graph retains decimal inputs and uses half-even display rounding. Deltas use
displayed values. Percent change from zero is undefined. Derived totals are
partial and do not imply optimal gear. Missing rules remain unsupported.
Trusted local Python extensions can register additional definitions, panels,
character inputs and class rule emitters with the same application. Start with
`--extension PACKAGE` and use a separate `--store PATH` outside the checkout
for private records. Extensions execute Python with your user privileges.
Only enable trusted code. Use `--measurements` only to authorize the installed
extension's explicitly bound contexts. A new manual character uses the default
illustration pack. Copy an imported record to use its profile and advanced
panels. A copy receives a new identity. Switching records loads the selection
immediately. Reset restores the loaded revision.

`mechanics.json` is pinned by SHA-256 in `builder_v11.py`. For a deliberate new
synthetic version, change the revision, update the character mechanics keys,
review the data and update the pin. Never relabel examples as real game data.
