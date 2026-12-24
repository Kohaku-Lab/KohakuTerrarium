import { animal, stillOf } from '../../figures/pictures.mjs'
import { plain } from '../../words/index.mjs'

/** What stands on the ground, and the layer its root reaches: 0 Studio, 1 Terrarium, 2 the creature itself. */
const THINGS = { web: 0, desktop: 0, phone: 0, vscode: 0, terminal: 1, bot: 1, service: 1, script: 2 }
const FIRST = 'service'
const LAYERS = ['studio', 'terrarium', 'creature']
const ICONS = {
  web: '<rect x="4" y="8" width="40" height="30" rx="4"/><path d="M4 16h40M9 12h.01M13 12h.01"/>',
  desktop: '<rect x="4" y="6" width="40" height="27" rx="4"/><path d="M24 33v6M15 40h18"/>',
  phone: '<rect x="14" y="4" width="20" height="36" rx="5"/><path d="M22 35h4"/>',
  vscode: '<rect x="4" y="8" width="40" height="30" rx="4"/><path d="M17 8v30M9 16h3M9 22h3M29 17l-5 6 5 6M34 17l5 6-5 6"/>',
  terminal: '<rect x="4" y="8" width="40" height="30" rx="4"/><path d="M11 17l6 5-6 5M21 28h9"/>',
  bot: '<path d="M8 8h32a4 4 0 0 1 4 4v17a4 4 0 0 1-4 4H23l-8 7v-7H8a4 4 0 0 1-4-4V12a4 4 0 0 1 4-4Z"/><path d="M15 20h.01M24 20h.01M33 20h.01"/>',
  service: '<rect x="8" y="6" width="32" height="14" rx="3"/><rect x="8" y="24" width="32" height="14" rx="3"/><path d="M14 13h.01M14 31h.01M22 13h12M22 31h12"/>',
  script: '<path d="M12 4h17l8 8v28H12Z"/><path d="M29 4v8h8M18 20h13M18 26h13M18 32h7"/>',
}

/* Heights in px. The picture is `WIDE` across and stretched to the page. */
const HEIGHTS = [128, 286, 112]
const TOPS = [0, HEIGHTS[0], HEIGHTS[0] + HEIGHTS[1]]
const DEEP = TOPS[2] + HEIGHTS[2]
const names = Object.keys(THINGS)
const WIDE = names.length * 100
const LEAN = [-7, 5, -5, 6, -6, 5, -5, 8]
const REACH = [36, TOPS[1] + 40, TOPS[2] + 40]
const on = (name) => (name === FIRST ? ' on' : '')

function wave(y, size, phase = 0) {
  const steps = Array.from({ length: 10 }, (_, i) => `q${WIDE / 20} ${(i + phase) % 2 ? size : -size} ${WIDE / 10} 0`)
  return `M0 ${y}${steps.join('')}`
}

function root(name, i) {
  const x = i * 100 + 50
  const end = REACH[THINGS[name]]
  const hairs = [0.35, 0.62, 0.85].map((part, j) => {
    const side = (i + j) % 2 ? 1 : -1
    return `M${x} ${end * part}q${side * 6} 7 ${side * 15} ${9 + j * 2}`
  })
  return `<g class="root${on(name)}" data-thing="${name}"><path class="stem" d="M${x} -6C${x + LEAN[i]} ${end * 0.3} ${x - LEAN[i]} ${end * 0.6} ${x} ${end}"/><path class="hair" d="${hairs.join('')}"/></g>`
}

const soil = `<svg class="soil" viewBox="0 0 ${WIDE} ${DEEP}" preserveAspectRatio="none" aria-hidden="true"><path class="loam" d="${wave(0, 5)}V${DEEP}H0Z"/><path class="aquifer" d="${wave(TOPS[1], 7, 1)}V${DEEP}H0Z"/><path class="rock" d="${wave(TOPS[2], 4)}V${DEEP}H0Z"/><path class="moss" d="${wave(0, 5)}"/>${names.map(root).join('')}</svg>`
const ends = names.map((name, i) => `<b class="root-end${on(name)}" data-thing="${name}" style="left:${((i * 100 + 50) / WIDE) * 100}%;top:${REACH[THINGS[name]]}px"></b>`).join('')

/** A creature that leans on its card, with the dot of its state on it. */
const put = (asset, name, state, x, y, size = 74) => `<image href="${stillOf(asset, name)}" x="${x - size / 2}" y="${y - size / 2}" width="${size}" height="${size}"/><rect class="card" x="${x - size * 0.42}" y="${y + size / 2}" width="${size * 0.84}" height="13" rx="5"/><circle class="${state}" cx="${x - size * 0.42 + 9}" cy="${y + size / 2 + 6.5}" r="3.2"/>`
const swims = (asset, x, y) => animal(asset, 'axolotl', 22).replace('<img ', '<image ').replace(' src=', ' href=').replace(/ (alt|loading|decoding|class)="[^"]*"/g, '').replace('>', ` x="${x}" y="${y}"/>`)
const channel = (x, y, width) => `<g class="pill"><rect x="${x - width / 2}" y="${y - 11}" width="${width}" height="22" rx="11"/><text x="${x}" y="${y + 4}">#tasks</text></g>`
const line = (path, begin) => `<path class="ch" d="${path}"/>${begin === undefined ? '' : `<circle class="bead" r="3.6"><animateMotion dur="2.8s" begin="-${begin}s" repeatCount="indefinite" path="${path}"/></circle>`}`
const paper = (x, y, word) => `<g class="paper"><path d="M${x} ${y}h18l8 8v26h-26Z"/><path d="M${x + 18} ${y}v8h8"/></g><text class="start" x="${x + 34}" y="${y + 22}">${word}</text>`

/** The life in the middle layer, once for wide screens and once for a phone. */
const life = (t, asset) => `<svg class="life wide" viewBox="0 0 880 200" role="img" aria-label="${plain(t('life.alt'))}">
<path class="glass" d="M50 14H432Q472 14 472 54V144Q472 186 432 186H50Q10 186 10 144V54Q10 14 50 14Z"/>
${line('M106 72L214 84', 0)}${line('M378 68L294 82')}${line('M222 112L242 97', 1.4)}
${put(asset, 'root', 'working', 66, 66)}${put(asset, 'reviewer', 'idle', 418, 68)}${put(asset, 'swe', 'working', 190, 128)}${swims(asset, 240, 148)}${swims(asset, 278, 154)}${channel(254, 84, 74)}
<path class="joining" d="M528 62Q500 66 462 78"/>${put(asset, 'tester', 'idle', 560, 52, 70)}<text x="560" y="122">${t('life.any')}</text>
${line('M292 92C390 160 540 176 684 146', 0.6)}
<rect class="machine" x="686" y="22" width="180" height="136" rx="10"/><path class="machine" d="M776 158v12M746 171h60"/>${put(asset, 'researcher', 'working', 776, 82, 88)}
<text x="776" y="194">${t('life.else')}</text>${paper(34, 136, t('life.file'))}</svg>
<svg class="life slim" viewBox="0 0 360 178" role="img" aria-label="${plain(t('life.alt'))}">
<path class="glass" d="M36 14H188Q214 14 214 40V132Q214 162 188 162H36Q10 162 10 132V40Q10 14 36 14Z"/>
${line('M66 60L112 86', 0)}${line('M160 126L122 96')}${put(asset, 'root', 'working', 54, 50, 62)}${put(asset, 'reviewer', 'idle', 170, 114, 60)}${channel(116, 88, 66)}
${line('M149 84Q210 70 250 84', 0.8)}<rect class="machine" x="250" y="44" width="100" height="78" rx="9"/><path class="machine" d="M300 122v10M280 133h40"/>${put(asset, 'researcher', 'working', 300, 77, 58)}
<text x="300" y="152">${t('life.else')}</text>${paper(24, 116, t('life.file'))}</svg>`

/** The things people build, and how deep each one stands. */
export function ground(t, asset) {
  const things = names.map((name) => `<button type="button" data-thing="${name}" data-depth="${THINGS[name]}" aria-pressed="${name === FIRST}"><svg class="sign" viewBox="0 0 48 44" aria-hidden="true">${ICONS[name]}</svg><span>${t(`thing.${name}`)}</span></button>`)
  const layers = LAYERS.map((name, i) => `<div class="layer${i >= THINGS[FIRST] ? ' used' : ''}" style="top:${TOPS[i]}px;height:${HEIGHTS[i]}px"><h2>${t(`layer.${name}`)}</h2><p>${t(`layer.${name}.p`)}</p>${i === 1 ? life(t, asset) : ''}</div>`)
  const sayings = names.map((name) => `<div class="say${on(name)}" data-thing="${name}"><h3>${t(`thing.${name}.h`)}</h3><p>${t(`thing.${name}.p`)}</p><p class="go">${t(`thing.${name}.go`)}</p></div>`)
  return `<section class="ground" aria-labelledby="ground-h"><header><h1 id="ground-h"><span>${t('build.h.a')}</span> <span>${t('build.h.b')}</span></h1><p class="lead">${t('build.lead')}</p></header>
<div class="earth picked"><div class="things" role="group" aria-label="${plain(t('build.things'))}">${things.join('')}</div><div class="below" style="height:${DEEP}px">${soil}${layers.join('')}${ends}</div></div>
<div class="sayings" aria-live="polite">${sayings.join('')}<p class="hint">${t('build.hint')}</p></div></section>`
}
