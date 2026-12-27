# diablo4-character-intelligence
Diablo IV character management, build analysis and performance simulation.

## Local experimental builder

Use Python 3.12 and a modern browser. No packages, accounts or network access beyond
loopback are required. From the repository root run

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
