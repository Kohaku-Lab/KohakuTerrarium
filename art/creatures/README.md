# Creatures

Draws a creature as SVG from what its config gives it. No dependencies, no build step, and
nothing from the website or the app: `drawCreature()` returns a string, for Node and the
browser alike.

```js
import { drawCreature } from './index.mjs'

drawCreature({ plan: 'isopod', tools: 6, senses: 2, young: 1, privileged: true }, { size: 64, state: 'working' })
```

| Config | Body |
|---|---|
| family (`base_config`) | `plan`: the body all relatives share |
| groups of tools | `tools`: legs, tentacles or spots |
| triggers and inputs | `senses`: antennae, rim beads or gills |
| sub-agents | `young` |
| privileged node | `privileged`: a pale spot |
| what differs from the parent | `own`: `tool`, `sense` or `young`, drawn in iolite |

`state` is `idle`, `working` or `waiting`: a posture, a movement and a colour, so it can be
read without the colour. `size` picks one of three levels of detail (up to 22, up to 44,
larger).

`creatures.css` holds colours and movement. It uses the Kohaku gems tokens (`--kg-*`) and
has their values as fallbacks. Nothing moves with reduced motion or with `still: true`.

A new body is a module in `plans/` that takes the body and `{ state, detail }` and returns
SVG inside a 100 × 100 box.

Test: `node --test art/creatures/creatures.test.mjs`
