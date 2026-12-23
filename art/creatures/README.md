# Creatures

Draws a creature as SVG from the parts of its config and its state. No dependencies, no
build step, and nothing from the website or the app: `drawCreature()` returns a string,
for Node and the browser alike.

```js
import { drawCreature } from './index.mjs'
import './creatures.css'

const config = { tools: ['bash', 'read'], triggers: ['add_timer'], subagents: ['explore'], privileged: true }
element.innerHTML = drawCreature(config, { size: 48, state: 'working' })
```

| Config | Body |
|---|---|
| prompt | the coat |
| model | the branched horns |
| `tools` | the spines of the crest, nine at most |
| `triggers` | pairs of whiskers, three at most |
| `subagents` | small fish beside it, three at most |
| `privileged` | a pale spot on the shoulder |

`own` names the parts a creature did not inherit, for example
`{ prompt: true, tools: 1 }`. They are drawn in iolite.

| `state` | Pose | Colour |
|---|---|---|
| `idle` | asleep, curled up | amber |
| `working` | swims | aquamarine |
| `waiting` | stands up, raises a hand | amber |

| `coat` | Use |
|---|---|
| `state` | graphs, lists, anywhere a state is shown |
| `pale` | the mark, stickers, anywhere without a state |
| `plain` | grey, so that `own` stands out |

Up to 22 px only the head is drawn, with an outline of its own for each state. Each pose
can be told from the others without the colour.

`creatures.css` holds colours and movement. It uses the Kohaku gems tokens (`--kg-*`) and
has their values as fallbacks; dark colours follow `color-scheme`. Nothing moves with
reduced motion or with `still: true`.

Test: `npm test`
