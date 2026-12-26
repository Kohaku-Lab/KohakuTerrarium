/** Draws a recorded terminal screen as HTML text. */
import { escape } from './bits.mjs'

const NAMED = { black: '#0c0c0c', red: '#c50f1f', green: '#13a10e', brown: '#c19c00', blue: '#0037da', magenta: '#881798', cyan: '#3a96dd', white: '#cccccc' }
const BOLD = 1
const REVERSE = 8
const WIDE = /[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe4f\uff00-\uff60\uffe0-\uffe6⚡]/
/** Glyphs that may have another width in the reader's font, so each gets a cell of its own: all but ASCII and box lines. */
const ODD = /[^ -~\u2500-\u257f]/

const colour = (name) => NAMED[name] ?? (name === 'default' ? '' : `#${name}`)

function style([front, back, flags]) {
  let [text, ground] = [colour(front), colour(back)]
  if (flags & REVERSE) [text, ground] = [ground || '#16130f', text || '#d8d2ca']
  return [text && `color:${text}`, ground && `background:${ground}`, flags & BOLD ? 'font-weight:700' : ''].filter(Boolean).join(';')
}

function cell(chars) {
  const wide = WIDE.test(chars)
  if (!wide && !ODD.test(chars) && [...chars].length < 2) return escape(chars || ' ')
  return `<i${wide ? ' style="--n:2"' : ''}>${escape(chars)}${/[⚙⚡]/.test(chars) ? '\ufe0e' : ''}</i>`
}

/** `screen` holds `cols` and rows of runs: characters with their front colour, back colour and flags. The cell after a wide character is empty. */
export function terminal({ cols, cells }, label, className = '') {
  const rows = cells.map((runs) => {
    let wide = false
    return `<div>${runs.map(([chars, look]) => {
      const text = chars.map((char) => {
        if (char === '' && wide) {
          wide = false
          return ''
        }
        wide = WIDE.test(char)
        return cell(char)
      }).join('')
      const css = style(look)
      return css ? `<s style="${css}">${text}</s>` : text
    }).join('')}</div>`
  })
  return `<div class="tty ${className}" role="img" aria-label="${label}"><div style="--cols:${cols}">${rows.join('')}</div></div>`
}
