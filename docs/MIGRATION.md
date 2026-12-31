# Reflux migration guide (v0.6.13 → current main: protocols 43/44)

For **reflux application and extension authors**. It covers the SDK/wire changes after
v0.6.13 and why some extensions show no UI after upgrading.

Short version:

- **The MVVM API did not change.** `Signal` / `Computed` / `Effect` / `.view()` / `.bind()`,
  `ctx.slot`, `ctx.data`, `@app.page`, `@app.island`, `h.island`, and `@app.on` / `sink=`
  landings have the same shapes and semantics. What changed is the **node wire shape**, the
  **generated SDK type/builder surface**, and the **`Source` / `Sink` import path**.
- The most common reason an extension has no UI: **`from reflux.sdk.types import Source` (or
  `Sink`) now fails** — protocol 43 moved these user-facing address classes out of the generated
  model into the hand-written `reflux.sdk` layer. The module import raises `ImportError`, so the
  extension/page never registers. Use:
  ```python
  from reflux.sdk import Source, Sink
  ```
  (`Accrete`, `InputKind`, etc. stay in `reflux.sdk.types`.)

## 1. Wire protocol: flat channel fields → `slot` / `dest` maps (protocol 43)

Protocol 43 folded the flat `source` / `sink` / `options` / `placeholder` / `data` / `updates` /
`view` / `open` fields into two maps:

```json
// old (<= 42)
{"type": "text", "source": {"default": "hi"}}
// new (>= 43)
{"type": "text", "slot": {"value": {"default": "hi"}}}
```

- Read side `slot`: `SlotBind {default?, name?, path?, scope?}`; channel keys are fixed per node:
  - `value`: text/image/path/loom/tiles/input/picker/upload/button/link/tag/chips
  - `options`: picker/tag
  - `placeholder`: input/upload
  - `data` / `updates`: addon/chart
  - `view`: tiles
  - `open`: frame (bound open state)
- Write side `dest`: `DestBind {name?, scope?, merge?}`; `value` is the old sink; tree-mode tiles
  add `move`/`delete`/`check`; live picker has `query`/`load`/`pick`; shaped loom staging has
  `remove`/`add`.
- The bind key on the wire is `name` (not the old `slot`/`dest` field names).
- `patch` paths move: `/source/default` → `/slot/value/default`.
- `Source` / `Sink` remain the SDK keyword/model surface (`h.text(source=...)`,
  `h.loom(sink=...)` keep working); `reflux.sdk._parse` folds builder keywords and hand-written
  dicts into the maps. **Hand-written raw frame JSON should still be migrated to `slot`/`dest`**
  rather than relying on the compatibility fold.

## 2. Vocabulary changes (landed after v0.6.13)

| Old API / wire | New API / wire | Note |
|---|---|---|
| `h.tree(...)`, `type: "tree"` | `h.tiles(..., tree=True, ...)`, `type: "tiles"` + `attrs.tree` | tree node retired; tree is a tiles mode; gestures use `dest` keys `move`/`delete`/`check` |
| `h.tiles(items=...)`, `h.picker(items=...)` | `roles=...` | row templates renamed to `roles` |
| `selector=` kwarg, `attrs.selector` | `role=`, `attrs.role` | node/entry/header/template hooks use `role`; `Field.selectors` (extra cell classes) is unchanged. **The renderer DOM attribute also moved from `data-selector` to `data-role`** — app CSS/browser gates must update `[data-selector="..."]` selectors or row styling (e.g. user/assistant chat rows) silently stops applying |
| `h.addon(tag=...)` | `h.addon(element=...)` | addon placeholder element renamed `element` |
| `h.frame(open=...)` | static bool/toggle in `attrs.open`; bound `Source` in `slot.open` | builder parameter remains, wire splits static vs bound |
| dead `Picker.children` | `picker.children` = default option rows; `roles` = row templates | ADR 0115 picker defaults |
| — | `h.loom(box=True, stack=True)` | shaped loom (border/radius/padding + vertical stack) |
| — | `h.tag(...)`, `h.chart(...)` | native tag / FoF chart nodes added after v0.6.13 |
| — | `h.chips(value=...)`, `type: "chips"` | protocol 44: string array as a segmented button group; `slot.value` accepts string or string[] (single string wrapped internally); no `/` splitting; `attrs.part` = `-1/0/1` selects last/all/first; display only, no `dest` |

Protocol 44 also adds `dest.add` to the shaped **loom staging area**: children with
`role: removable` get hover `×` (loom's `dest.remove`, payload `{index}`); `dest.add` draws the
trailing `+` (payload `{}`). Delete/add belong to the loom's staging semantics, not to a child
component (an image in a product card has no `×`; the same image staged in the loom does).

The `h` builders keep the old keyword names (`source=`, `sink=`, `options=`, `placeholder=`,
`open=`, ...) and `_parse` folds them. **Hand-written raw dicts** should use the wire shape:
```python
# old raw shape sent through a slot
ctx.slot(name).set({"type": "text", "source": {"default": payload}})
# new raw shape
ctx.slot(name).set({"type": "text", "slot": {"value": {"default": payload}}})
```

## 3. `Source` / `Sink` import path and type layer

After protocol 43:

- Generated `reflux.sdk.types` **no longer contains** `Source` / `Sink` / `Open` /
  `TileViewSource`; the wire has `SlotBind` / `SlotMap` / `DestBind` / `DestMap` / `OpenAttr`.
- User-facing `Source` / `Sink` are hand-written Pydantic models in `reflux/sdk/_parse.py`,
  exported from `reflux.sdk`:
  ```python
  from reflux.sdk import Source, Sink
  ```
  Their fields are unchanged: `Source(slot?, scope="remote", path?, default?)`,
  `Sink(dest?, scope="remote", merge?)`.

**Checklist for “extension has no UI”:**
1. Search the extension source:
   ```bash
   grep -rn "from reflux.sdk.types import.*\(Source\|Sink\)" .
   ```
   Change hits to `from reflux.sdk import Source, Sink`. This fails at extension/page import time,
   so the route is missing or the page draws nothing.
2. Check for renamed APIs above (`h.tree`, `items=`, `selector=`, `addon(tag=)`).
3. Check hand-written raw nodes still using flat `source`/`sink`/`options`; use `h` or the
   `slot`/`dest` shape.
4. Refresh dependencies (`uv sync` / reinstall editable reflux); confirm the vendored fluxen
   bundle is the protocol-44 build (`python3 tools/vendor.py build --fluxen ../fluxen --no-build`).

## 4. MVVM API: unchanged

These are unchanged:

- `Signal[T]`, `Computed[T]`, `Effect`, `signals.batch()`, `.bind(slot)`, `.view(fn)`
- `ctx.slot(...)`, `ctx.data`, `ctx.root.patch(...)` (only the patch path shape moved to
  `/slot/value/default`)
- `@app.page` / `@app.island` / `h.island(component, key=..., props=...)`
- landing declaration and `@app.on(...)` / `@app.declare(...)` / `gated(...)`
- hooks table and `app.hooks.<name>` registration

Implementation-wise, `App._name_landings` now walks `dest` map entries carrying `__landing__` in
addition to the old `sink` field and writes the name back (needed for protocol 43's map shape).
Signal/island lifetimes, dependency tracking and device isolation are untouched. Extensions
losing UI is not an MVVM change.

## 5. Migration checklist

1. Import `Source`/`Sink` from `reflux.sdk`; remove `reflux.sdk.types` imports of them.
2. Rename builder calls to `roles=` / `role=` / `element=`; replace `h.tree` with
   `h.tiles(tree=True, ...)`; use `h.chips(value=...)` for string arrays.
3. Migrate hand-written wire dicts and test assertions to `slot`/`dest` maps
   (`node["slot"]["value"]["default"]`); change patch paths to `/slot/value/default`.
4. Re-sync schema/SDK and rebuild `reflux/_acc.so` (`bindings/acc-py` fluxen lock to protocol 44,
   `tools/build_acc.py`; `reflux.acc.PROTOCOL_VERSION` should read 44).
5. Update the locally vendored fluxen build; run unit tests and browser gates.
6. Reload extension pages: route exists, nodes draw, console has no import/parse errors.
