/** From the computers down to the parts of one creature, each a closer look at the one before. */
import { ink } from './ink.mjs'

const WORDS = {
  title: ['A laboratory holds terrariums, a terrarium holds creatures, a creature is made of parts', 'laboratory 裡有生態瓶，生態瓶裡有生物，生物由各個部分組成', 'laboratory 里有生态瓶，生态瓶里有生物，生物由各个部分组成'],
  lab: ['laboratory', 'laboratory', 'laboratory'],
  'lab.p': ['your computers', '你的幾台電腦', '你的几台电脑'],
  jar: ['terrarium', '生態瓶', '生态瓶'],
  'jar.p': ['a team', '一隊生物', '一队生物'],
  creature: ['creature', '生物', '生物'],
  'creature.p': ['an agent', '一個 agent', '一个 agent'],
  parts: ['inside', '內部', '内部'],
  'parts.p': ['change any part', '每一塊都能換', '每一块都能换'],
  names: [
    ['prompt', 'model', 'tools', 'plugins', 'memory', 'triggers', 'sub-agents', 'in, out'],
    ['提示詞', '模型', '工具', '外掛', '記憶', '觸發器', '子代理', '輸入輸出'],
    ['提示词', '模型', '工具', '插件', '记忆', '触发器', '子代理', '输入输出'],
  ],
}
const SIDE = 170
/** Empty space below the picture. */
const FOOT = 20

export function layers({ theme, lang, tall }) {
  const { write, box, line, dot, creature, page } = ink(theme, lang)
  const t = (key) => WORDS[key][['en', 'zh', 'zh-CN'].indexOf(lang)]
  const lab = (x, y) => [
    box(x, y, SIDE, SIDE, { round: 16 }),
    [0, 1, 2].map((n) => box(x + 14 + n * 50, y + 34, 42, 102, { colour: 'sapphire', round: 7, tint: true })),
    box(x + 22, y + 62, 126, 46, { colour: 'aquamarine', round: 23, wide: 2, tint: true }),
    [0, 1, 2].map((n) => dot(x + 35 + n * 50, y + 85, 7, 'amber')),
  ]
  // The one that is drawn large next stands where the dashed lines begin.
  const [right, low] = tall ? ['rubellite', 'kt'] : ['kt', 'rubellite']
  const jar = (x, y) => [
    box(x, y, SIDE, SIDE, { colour: 'aquamarine', round: 34, wide: 2, tint: true }),
    line(`M${x + 66} ${y + 54}H${x + 104}`, { colour: 'aquamarine', arrow: 'start end' }),
    line(`M${x + 58} ${y + 79}L${x + 72} ${y + 99}`, { colour: 'aquamarine', arrow: 'end' }),
    line(`M${x + 112} ${y + 79}L${x + 98} ${y + 99}`, { colour: 'aquamarine', arrow: 'start' }),
    creature(x + 42, y + 54, 22, 'fluorite'), creature(x + 128, y + 54, 22, right), creature(x + 85, y + 122, 22, low),
  ]
  const one = (x, y) => [box(x, y, SIDE, SIDE, { colour: 'amber', round: 85, wide: 2, tint: true }), creature(x + 85, y + 85, 58, 'kt', { bare: true })]
  const parts = (x, y) =>
    t('names').map((name, n) => {
      const [left, top] = [x + (n % 2) * 88, y + Math.floor(n / 2) * 44]
      return [box(left, top, 82, 38, { colour: 'iolite', round: 8, tint: true }), write(left + 41, top + 24, name, { size: 13.5, at: 'middle' })]
    })
  const drawn = [lab, jar, one, parts]
  const names = ['lab', 'jar', 'creature', 'parts']
  if (tall) {
    const step = 206
    const sides = [[[22, 88, 6, 14], [148, 88, 164, 14]], [[63, 124, 25, 25], [107, 124, 145, 25]], [[30, 149, 2, 2], [140, 149, 168, 2]]]
    return page(324, 3 * step + SIDE + FOOT, t('title'), [
      sides.map((pair, n) => pair.map(([x, y, to, down]) => line(`M${x} ${n * step + y}L${to} ${(n + 1) * step + down}`, { colour: 'trace', dashed: true }))),
      drawn.map((draw, n) => draw(0, n * step)),
      names.map((name, n) => [write(196, n * step + 82, t(name), { size: 17, bold: true }), write(196, n * step + 104, t(`${name}.p`), { size: 14, colour: 'quiet' })]),
    ])
  }
  const step = 220
  return page(830, 226 + FOOT, t('title'), [
    line(`M148 72L${step + 12} 12`, { colour: 'trace', dashed: true }), line(`M148 98L${step + 12} 158`, { colour: 'trace', dashed: true }),
    line(`M${step + 143} 37L${2 * step + 60} 5`, { colour: 'trace', dashed: true }), line(`M${step + 143} 71L${2 * step + 34} 152`, { colour: 'trace', dashed: true }),
    line(`M${2 * step + 128} 12L${3 * step} 2`, { colour: 'trace', dashed: true }), line(`M${2 * step + 128} 158L${3 * step} 168`, { colour: 'trace', dashed: true }),
    drawn.map((draw, n) => draw(n * step, 0)),
    names.map((name, n) => [write(n * step + 85, 198, t(name), { size: 17, bold: true, at: 'middle' }), write(n * step + 85, 219, t(`${name}.p`), { size: 14, colour: 'quiet', at: 'middle' })]),
  ])
}
