# A chimney row with typed tools only

This example builds a hollow chimney shaft, repeats it along a roof, and cuts
course lines through it. It uses `create_objects`, `extrude_profile`,
`array_linear` and `contour_curves`, and no script tool. The three new
commands need plugin 0.5.3.

Units are millimetres. Ids are shortened to names such as `<outer>`; in a real
run they are the GUIDs the previous call returned.

## 1. Draw the profile

One closed outer rectangle, 1200 × 600, and two closed 300 × 300 flues inside
it. A polyline is closed by repeating its first point.

```json
{"type": "create_objects", "params": {
  "outer":  {"type": "POLYLINE", "name": "shaft outline", "params": {"points":
             [[0, 0, 0], [1200, 0, 0], [1200, 600, 0], [0, 600, 0], [0, 0, 0]]}},
  "flue_a": {"type": "POLYLINE", "name": "flue A", "params": {"points":
             [[150, 150, 0], [450, 150, 0], [450, 450, 0], [150, 450, 0], [150, 150, 0]]}},
  "flue_b": {"type": "POLYLINE", "name": "flue B", "params": {"points":
             [[750, 150, 0], [1050, 150, 0], [1050, 450, 0], [750, 450, 0], [750, 150, 0]]}}
}}
```

Keep the three ids from the result.

## 2. Extrude the profile with its two openings

```json
{"type": "extrude_profile", "params": {
  "outer_curve_id": "<outer>",
  "inner_curve_ids": ["<flue_a>", "<flue_b>"],
  "direction": [0, 0, 1],
  "length": 2400,
  "name": "chimney shaft"
}}
```

```json
{
  "id": "<shaft>",
  "is_solid": true,
  "face_count": 14,
  "inner_loop_count": 2,
  "extrusion_vector": [0, 0, 2400],
  "volume": 1296000000.0,
  "message": "Extruded one closed solid with 2 through-opening(s)"
}
```

Check the answer against the request instead of trusting success:

- `is_solid` is true and `inner_loop_count` is 2: one closed solid with two
  through-openings.
- `face_count` is 14: 4 outer walls, 4 walls per flue, 2 caps.
- `volume` is (1200 × 600 − 2 × 300 × 300) × 2400 = 1 296 000 000 mm³.

The three source curves are still in the document. A flue that touched the
other flue or the outline, a curve off the profile plane, a zero `direction`
or a `direction` lying in the profile plane would have been refused with
nothing added.

`extrude_curve` cannot do this step: it takes one curve and has no holes.

## 3. Repeat the shaft along the roof

Three chimneys at 3000 centres. `count` is the total including the original.

```json
{"type": "array_linear", "params": {
  "object_ids": ["<shaft>"],
  "step": [3000, 0, 0],
  "count": 3
}}
```

```json
{
  "copy_count": 2,
  "step": [3000, 0, 0],
  "count": 3,
  "copies": [
    {"source_id": "<shaft>", "step_index": 1, "offset": [3000, 0, 0], "id": "<shaft_2>"},
    {"source_id": "<shaft>", "step_index": 2, "offset": [6000, 0, 0], "id": "<shaft_3>"}
  ],
  "message": "Made 2 copies of 1 object(s) across 2 step(s)"
}
```

Each copy keeps its source's name, layer, colour, material and user strings.
`copies` maps every new id back to its source and step, so no follow-up query
is needed to find which object sits where. With several `object_ids` the rows
are ordered by source, then step; objects × (`count` − 1) may be at most 1000.

## 4. Cut course lines through all three shafts

Four horizontal planes, the first at z = 300, then every 600.

```json
{"type": "contour_curves", "params": {
  "object_ids": ["<shaft>", "<shaft_2>", "<shaft_3>"],
  "origin": [0, 0, 300],
  "normal": [0, 0, 1],
  "spacing": 600,
  "count": 4
}}
```

```json
{
  "normal": [0, 0, 1],
  "spacing": 600,
  "count": 4,
  "curve_count": 36,
  "contours": [
    {"source_id": "<shaft>", "planes": [
      {"index": 0, "offset": 0,    "curve_ids": ["...", "...", "..."], "closed_count": 3, "open_count": 0},
      {"index": 1, "offset": 600,  "curve_ids": ["...", "...", "..."], "closed_count": 3, "open_count": 0},
      {"index": 2, "offset": 1200, "curve_ids": ["...", "...", "..."], "closed_count": 3, "open_count": 0},
      {"index": 3, "offset": 1800, "curve_ids": ["...", "...", "..."], "closed_count": 3, "open_count": 0}
    ]},
    {"source_id": "<shaft_2>", "planes": ["..."]},
    {"source_id": "<shaft_3>", "planes": ["..."]}
  ],
  "message": "Added 36 contour curve(s) from 3 object(s) at 4 plane(s)"
}
```

Every plane cuts each shaft in three closed curves: the outline and the two
flues. `offset` is measured from `origin` along the normal, so plane 3 is at
z = 300 + 1800 = 2100. A fifth plane at z = 2700 would be above the shafts and
would come back with `"curve_ids": []` rather than an error. The curves are on
the layer of the shaft they were cut from.

`section_profile` answers a different question: it measures a section (area,
perimeter, centroid) and adds nothing to the document.

## What each call costs

Each of the three calls is one undo step, so three Undos return the document
to the bare profile curves. Wrap the whole sequence in `begin_undo_group` /
`end_undo_group` to make it a single step.
