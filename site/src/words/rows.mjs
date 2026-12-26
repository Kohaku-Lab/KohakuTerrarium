/** Checks the rows of three texts, English, zh-TW and zh-CN, that the words of the pages are made of. */
const HAN = /\p{Script=Han}/u

/** The characters of a Chinese character set: Big5 holds the traditional ones, GB 2312 the simplified ones. */
function characters(encoding, first, last, second) {
  const decoder = new TextDecoder(encoding)
  const found = new Set()
  for (let a = first; a <= last; a += 1) for (let b = 0x40; b <= 0xfe; b += 1) if (second(b)) found.add(decoder.decode(Uint8Array.of(a, b)))
  return found
}
const TRADITIONAL = characters('big5', 0xa4, 0xf9, (b) => b < 0x7f || b > 0xa0)
const SIMPLIFIED = characters('gbk', 0xb0, 0xf7, (b) => b > 0xa0)

/** The rows in `value`, at any depth, with a text that is not of its language: [where, the characters]. */
export function strangers(value, where = '') {
  if (!value || typeof value !== 'object') return []
  if (!Array.isArray(value) || value.length !== 3 || value.some((one) => typeof one !== 'string')) return Object.entries(value).flatMap(([key, one]) => strangers(one, where ? `${where} ${key}` : key))
  const [en, tw, cn] = value.map((text) => [...text].filter((one) => HAN.test(one)))
  const odd = [...en, ...tw.filter((one) => !TRADITIONAL.has(one)), ...cn.filter((one) => !SIMPLIFIED.has(one))]
  return odd.length ? [[where, odd.join('')]] : []
}
