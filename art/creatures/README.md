# Creatures

Draws a creature as SVG from what its config gives it. No dependencies, no build step, and
nothing from the website or the app: `drawCreature()` returns a string, for Node and the
browser alike.

```js
import { drawCreature } from './index.mjs'

drawCreature({ plan: 'dragon', tools: 6, senses: 2, young: 1, privileged: true }, { size: 64, state: 'working' })
```

| Config | Body |
|---|---|
| family (`base_config`) | `plan`: the body all relatives share; for `fish` also `outline`: `arrow`, `moon`, `lantern`, `ribbon` or `sail` |
| groups of tools | `tools`: spines of the crest, rays of the back fin, tentacles, spots or legs |
| triggers and inputs | `senses`: whiskers, barbels, rim beads, gills or antennae |
| sub-agents | `young`; for `dragon` `youngAs`: `fish` or `larva` |
| privileged node | `privileged`: a pale spot |
| colours | `coat`: none for state colours all over, `pale` for a pale body with dark blue horns and the state only on belly, muzzle and small gills |
| what differs from the parent | `own`: `tool`, `sense` or `young`, drawn in iolite |

`state` is `idle`, `working` or `waiting`: a posture, a movement and a colour, so it can be
read without the colour. `size` picks one of three levels of detail (up to 22, up to 44,
larger). `dragon` is drawn as its head alone up to 22; `part: 'whole'` or `part: 'head'`
picks one at any size.

`creatures.css` holds colours and movement. It uses the Kohaku gems tokens (`--kg-*`) and
has their values as fallbacks. Nothing moves with reduced motion or with `still: true`.

A new body is a module in `plans/` that takes the body and `{ state, detail }` and returns
SVG inside a 100 × 100 box.

Test: `node --test art/creatures/creatures.test.mjs`
