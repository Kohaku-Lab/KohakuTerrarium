/** What one writes, what runs by itself, and where it comes out. */
import { ink } from './ink.mjs'

const WORDS = {
  title: ['What you write, the terrarium that runs by itself, and where it comes out', '你寫的，自己會跑的生態瓶，和出來的地方', '你写的，自己会跑的生态瓶，和出来的地方'],
  write: ['you write', '你寫', '你写'],
  run: ['it runs by itself', '牠們自己跑', '它们自己跑'],
  out: ['it comes out', '從這裡出來', '从这里出来'],
  creature: ['a creature', '一隻生物', '一只生物'],
  tool: ['a tool', '一個工具', '一个工具'],
  channel: ['a channel', '一條頻道', '一条频道'],
  spawned: ['spawned', '自己生的', '自己生的'],
  machine: ['another computer', '另一台電腦', '另一台电脑'],
  places: [
    ['web and desktop', 'terminal', 'phone', 'your Python', 'Discord, Telegram'],
    ['網頁和桌面程式', '終端機', '手機', '你的 Python', 'Discord、Telegram'],
    ['网页和桌面应用', '终端', '手机', '你的 Python', 'Discord、Telegram'],
  ],
  session: ['one session file', '一個 session 檔', '一个 session 文件'],
  again: ['goes on from there', '下次接著做', '下次接着做'],
}

export function columns({ theme, lang, tall }) {
  const { write, box, line, dot, creature, pill, page } = ink(theme, lang)
  const t = (key) => WORDS[key][['en', 'zh', 'zh-CN'].indexOf(lang)]
  const head = (x, y, text) => write(x, y, text, { size: 17, bold: true })
  const card = (x, y, w, colour, name, code) => [
    box(x, y, w, 82),
    dot(x + 17, y + 20, 5, colour),
    write(x + 30, y + 25, name, { bold: true }),
    code.map((row, n) => write(x + 14, y + 49 + n * 19, row, { size: 13.5, mono: true, colour: 'quiet' })),
  ]
  const given = (x, y, w) => [
    card(x, y, w, 'amber', t('creature'), ['clerk/config.yaml', 'clerk/system.md']),
    card(x, y + 95, w, 'iolite', t('tool'), ['@kt.tool', 'def check_stock(item): …']),
    card(x, y + 190, w, 'aquamarine', t('channel'), ['engine.connect(clerk,', '  gardener, channel="care")']),
  ]
  const jar = (x, y, w) => {
    const [left, right, high] = [x + 66, x + w - 74, y + 78]
    return [
      box(x, y, w, 272, { round: 30, wide: 2 }),
      box(x + w - 136, y + 14, 124, 244, { colour: 'sapphire', round: 18, tint: true }),
      write(right, y + 243, t('machine'), { size: 13.5, colour: 'quiet', at: 'middle' }),
      line(`M${left + 40} ${high}H${right - 40}`, { colour: 'aquamarine', arrow: 'start end' }),
      pill((left + right) / 2, high, 58, '#care'),
      line(`M${left} ${high + 52}V${y + 164}`, { colour: 'amber', dashed: true, arrow: 'end' }),
      creature(left, high, 32),
      box(left - 42, high - 40, 15, 15, { colour: 'iolite', round: 4, tint: true }),
      dot(left - 34.5, high - 32.5, 3, 'iolite'),
      creature(right, high, 32),
      creature(left, y + 200, 28, { fresh: true }),
      write(left, high + 48, 'clerk', { size: 13.5, at: 'middle' }),
      write(right, high + 48, 'gardener', { size: 13.5, at: 'middle' }),
      write(left + 38, y + 197, 'packer', { size: 13.5 }),
      write(left + 38, y + 214, t('spawned'), { size: 13.5, colour: 'quiet' }),
    ]
  }
  const places = (x, y, w) => [
    box(x, y, w, 172),
    t('places').map((name, n) => [write(x + 16, y + 28 + n * 32, name), n ? line(`M${x + 16} ${y + 7 + n * 32}H${x + w - 16}`, { wide: 1 }) : '']),
  ]
  const saved = (x, y, w) => [
    box(x, y, w, 82),
    line(`M${x + 18} ${y + 22}h11l7 7v28h-18zM${x + 29} ${y + 22}v7h7`, { colour: 'quiet' }),
    write(x + 50, y + 36, t('session'), { bold: true }),
    write(x + 50, y + 57, t('again'), { size: 13.5, colour: 'quiet' }),
  ]
  if (tall)
    return page(358, 1000, t('title'), [
      head(0, 17, t('write')), given(0, 32, 358),
      line('M179 316V340', { colour: 'quiet', arrow: 'end' }),
      head(0, 366, t('run')), jar(0, 381, 358),
      line('M179 665V689', { colour: 'quiet', arrow: 'end' }),
      head(0, 715, t('out')), places(0, 730, 358), saved(0, 915, 358),
    ])
  return page(830, 306, t('title'), [
    head(0, 17, t('write')), given(0, 32, 236),
    line('M246 168H264', { colour: 'quiet', arrow: 'end' }),
    head(274, 17, t('run')), jar(274, 32, 322),
    line('M606 118H624', { colour: 'quiet', arrow: 'end' }),
    line('M606 263H624', { colour: 'quiet', arrow: 'start end' }),
    head(634, 17, t('out')), places(634, 32, 196), saved(634, 222, 196),
  ])
}
