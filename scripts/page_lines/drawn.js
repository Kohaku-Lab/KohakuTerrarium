/*
 * What a page draws, where it is drawn, and which of it nearly lines up.
 *
 * Text counts by the ink of its characters, an icon by its ink and a box by its border or
 * ground; the invisible room of a button or a line counts nowhere. Runs in the page and
 * returns { found, drawn }, all in CSS px.
 */
async ({ skip, inside, near, far, off }) => {
  const TEXT_OFF = /^(SCRIPT|STYLE|TEXTAREA|NOSCRIPT|OPTION)$/
  const pen = document.createElement("canvas").getContext("2d")
  const say = (e) => {
    const test = e.closest("[data-test]")?.getAttribute("data-test")
    return `${e.tagName.toLowerCase()}${test ? `[${test}]` : ""}`
  }
  const opaque = (c) => c && c !== "transparent" && !/(,|\/)\s*0\)$/.test(c)
  const styles = new Map()
  const style = (e) => styles.get(e) || (styles.set(e, getComputedStyle(e)), styles.get(e))

  /* The part of a rectangle that no scrolling parent cuts off; null when little is left. */
  function shown(el, r) {
    let [l, t, rr, b] = [Math.max(r.left, 0), Math.max(r.top, 0), Math.min(r.right, innerWidth), Math.min(r.bottom, innerHeight)]
    for (let p = el; p && p !== document.body; p = p.parentElement) {
      const s = style(p)
      if (s.overflowX === "visible" && s.overflowY === "visible") continue
      const c = p.getBoundingClientRect()
      if (p === el) continue
      l = Math.max(l, c.left); t = Math.max(t, c.top); rr = Math.min(rr, c.right); b = Math.min(b, c.bottom)
    }
    if (rr - l < 1 || b - t < 1) return null
    return { left: l, top: t, right: rr, bottom: b, cutX: l > r.left + 1 || rr < r.right - 1, cutY: t > r.top + 1 || b < r.bottom - 1 }
  }
  function visible(el) {
    if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false
    for (let p = el; p; p = p.parentElement) if (+style(p).opacity < 0.05) return false
    return !el.closest(skip || "[data-never]")
  }
  function covered(el, x, y) {
    const hit = document.elementFromPoint(x, y)
    if (!hit || hit.contains(el) || el.contains(hit)) return false
    for (let p = hit; p && !p.contains(el); p = p.parentElement) if (/fixed|absolute|sticky/.test(style(p).position)) return true
    return false
  }

  /* The ink of an icon as shares of its box. */
  const inks = new Map()
  function ink(url) {
    if (!inks.has(url)) {
      inks.set(url, new Promise((done) => {
        const img = new Image()
        img.onload = () => {
          const n = 96
          const c = Object.assign(document.createElement("canvas"), { width: n, height: n }).getContext("2d")
          c.drawImage(img, 0, 0, n, n)
          let [l, t, r, b] = [n, n, 0, 0]
          try {
            const d = c.getImageData(0, 0, n, n).data
            for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (d[(y * n + x) * 4 + 3] > 60) { l = Math.min(l, x); r = Math.max(r, x + 1); t = Math.min(t, y); b = Math.max(b, y + 1) }
          } catch { return done(null) }
          done(r > l ? { l: l / n, t: t / n, r: r / n, b: b / n } : null)
        }
        img.onerror = () => done(null)
        img.src = url
      }))
    }
    return inks.get(url)
  }

  const drawn = []
  const add = (el, kind, r, more = {}) => {
    if (r.right - r.left < 1 || r.bottom - r.top < 1) return
    const s = shown(el, r)
    if (!s || covered(el, (s.left + s.right) / 2, (s.top + s.bottom) / 2)) return
    drawn.push({ el, kind, l: r.left, t: r.top, r: r.right, b: r.bottom, cutX: s.cutX, cutY: s.cutY, ...more })
  }

  const dialogs = [...document.querySelectorAll("[role=dialog],[role=menu],[role=listbox],.el-popper")].filter((e) => e.offsetWidth && visible(e))
  const root = inside ? document.querySelector(inside) : dialogs.at(-1) || document.body
  if (!root) throw new Error(`nothing on the page matches ${inside}`)
  const tasks = []
  for (const el of [root, ...root.querySelectorAll("*")]) {
    if (el.namespaceURI !== "http://www.w3.org/1999/xhtml" && el.tagName !== "svg") continue
    if (!el.getClientRects().length || !visible(el)) continue
    const s = style(el), r = el.getBoundingClientRect()
    const mask = s.maskImage && s.maskImage !== "none" ? s.maskImage : s.webkitMaskImage
    const url = /^url\("?(data:.*?)"?\)$/s.exec(mask || "")?.[1]
    if (url || el.tagName === "svg") {
      let from = url
      if (!from) {
        const copy = el.cloneNode(true)
        copy.setAttribute("xmlns", "http://www.w3.org/2000/svg"); copy.setAttribute("width", 96); copy.setAttribute("height", 96); copy.style.color = "#000"
        from = "data:image/svg+xml," + encodeURIComponent(new XMLSerializer().serializeToString(copy))
      }
      tasks.push(ink(from).then((k) => { const i = k || { l: 0, t: 0, r: 1, b: 1 }; add(el, "icon", { left: r.left + i.l * r.width, right: r.left + i.r * r.width, top: r.top + i.t * r.height, bottom: r.top + i.b * r.height }, { mid: (r.top + r.bottom) / 2 }) }))
      continue
    }
    if (/^(IMG|CANVAS|VIDEO)$/.test(el.tagName)) { add(el, "picture", r); continue }
    const sides = ["Left", "Right", "Top", "Bottom"].map((k) => parseFloat(s[`border${k}Width`]) > 0 && s[`border${k}Style`] !== "none" && opaque(s[`border${k}Color`]))
    let under = null
    for (let p = el.parentElement; p && !under; p = p.parentElement) if (opaque(style(p).backgroundColor)) under = style(p).backgroundColor
    const ground = opaque(s.backgroundColor) && s.backgroundColor !== under
    if (ground || (sides[0] && sides[1])) add(el, "box", r, { ground })
    else if (sides[0] || sides[1]) drawn.push({ el, kind: "edge", l: r.left, r: r.right, t: r.top, b: r.bottom })
    const words = /^(INPUT|TEXTAREA)$/.test(el.tagName) ? el.value || el.placeholder : ""
    if (words && !/checkbox|radio|range|color|file/.test(el.type)) {
      const line = parseFloat(s.lineHeight) || parseFloat(s.fontSize) * 1.2
      const left = r.left + parseFloat(s.borderLeftWidth) + parseFloat(s.paddingLeft)
      const top = el.tagName === "INPUT" ? (r.top + r.bottom) / 2 - line / 2 : r.top + parseFloat(s.borderTopWidth) + parseFloat(s.paddingTop)
      write(el, s, words, { left, right: Math.min(left + 9999, r.right - parseFloat(s.paddingRight)), top, bottom: top + line }, { open: true })
    }
    if (TEXT_OFF.test(el.tagName)) continue
    for (const node of el.childNodes) {
      if (node.nodeType !== 3 || !node.data.trim()) continue
      const range = document.createRange()
      range.selectNodeContents(node)
      const rects = [...range.getClientRects()].filter((q) => q.width > 1)
      if (!rects.length) continue
      const first = rects[0], box = { left: Math.min(...rects.map((q) => q.left)), right: Math.max(...rects.map((q) => q.right)), top: first.top, bottom: rects.at(-1).bottom }
      write(el, s, node.data.trim(), box, { lines: rects.length, line: first })
    }
  }
  function write(el, s, words, box, more) {
    pen.font = `${s.fontStyle} ${s.fontWeight} ${s.fontSize} ${s.fontFamily}`
    const all = pen.measureText(words), sign = pen.measureText(/[\u3040-\u9fff]/.test(words) ? "國" : "H"), line = more.line || box
    const height = all.fontBoundingBoxAscent + all.fontBoundingBoxDescent
    const base = (line.top + line.bottom) / 2 - height / 2 + all.fontBoundingBoxAscent
    const bearing = Math.max(-2, Math.min(3, -all.actualBoundingBoxLeft))
    add(el, "text", { left: box.left + bearing, right: box.right, top: box.top, bottom: box.bottom }, { words: words.slice(0, 30), base, mid: base - (sign.actualBoundingBoxAscent - sign.actualBoundingBoxDescent) / 2, size: parseFloat(s.fontSize), lines: more.lines || 1, open: more.open })
  }
  await Promise.all(tasks)

  /* A region is a box, or a column with a side line, that is narrower than the region it lies in. */
  const boxes = new Map()
  for (const d of drawn) if (d.kind === "box" || d.kind === "edge") boxes.set(d.el, d)
  const regions = new Map()
  const regionOf = (el) => {
    for (let p = el; p; p = p.parentElement) {
      const b = boxes.get(p)
      if (p === root) return p
      if (!b || b.b - b.t < 60 || b.r - b.l < 120) continue
      let up = p.parentElement
      while (up && up !== root && !boxes.has(up)) up = up.parentElement
      const w = (up || root).getBoundingClientRect()
      if (b.l - w.left > 2 || w.right - b.r > 2) return p
    }
    return root
  }
  const things = drawn.filter((d) => d.kind !== "edge")
  const wide = (d, home) => { const h = home.getBoundingClientRect(); return d.kind === "box" && d.r - d.l > 0.6 * (h.right - h.left) }
  for (const d of things) {
    const home = regionOf(d.kind === "box" ? d.el.parentElement || root : d.el)
    d.inside = things.some((o) => o !== d && o.kind === "box" && o.el !== home && o.el.contains(d.el) && home.contains(o.el) && !wide(o, home))
    if (d.kind === "box") { const r = home.getBoundingClientRect(); if (d.l - r.left < 1 && r.right - d.r < 1) continue }
    if (!regions.has(home)) regions.set(home, [])
    regions.get(home).push(d)
  }

  const found = []
  const name = (d) => `${d.kind} ${d.words ? `"${d.words}"` : say(d.el)}`
  const flat = (d) => ({ l: +d.l.toFixed(1), t: +d.t.toFixed(1), r: +d.r.toFixed(1), b: +d.b.toFixed(1), name: name(d) })
  for (const [home, all] of regions) {
    /* The outline of a wide row and the ink in it are two lines, each compared with its own kind. */
    for (const kind of [true, false]) {
      const parts = all.filter((d) => !d.inside && wide(d, home) === kind).sort((a, b) => a.t - b.t)
      const rows = []
      for (const d of parts) {
        const row = rows.find((q) => Math.min(q.b, d.b) - Math.max(q.t, d.t) > 0.5 * Math.min(q.b - q.t, d.b - d.t))
        if (row) { row.of.push(d); row.t = Math.min(row.t, d.t); row.b = Math.max(row.b, d.b) } else rows.push({ t: d.t, b: d.b, of: [d] })
      }
      for (const side of ["l", "r"]) {
        const h = home.getBoundingClientRect(), edge = side === "l" ? h.left : h.right
        const ends = rows.map((q) => q.of.reduce((a, d) => ((side === "l" ? d.l < a.l : d.r > a.r) ? d : a))).filter((d) => !d.cutX && Math.abs(d[side] - edge) < 72 && !(side === "r" && (d.open || (d.kind === "text" && style(d.el).textAlign !== "right" && style(d.el).textAlign !== "end" && !d.el.closest("button")))))
        const lines = []
        for (const d of ends) { const at = lines.find((q) => Math.abs(q.at - d[side]) < near); at ? at.of.push(d) : lines.push({ at: d[side], of: [d] }) }
        lines.sort((a, b) => b.of.length - a.of.length)
        for (const q of lines.slice(1)) {
          const main = lines.slice(0, lines.indexOf(q)).find((o) => Math.abs(o.at - q.at) <= far)
          if (main) found.push({ rule: side === "l" ? "left" : "right", by: +(q.at - main.at).toFixed(1), region: say(home), a: main.of.slice(0, 4).map(flat), b: q.of.slice(0, 4).map(flat), at: [main.at, q.at], count: [main.of.length, q.of.length] })
        }
      }
    }
    /* A filled button in a corner is as far from the side as from the edge above or below it. */
    if (boxes.has(home) && home !== document.body) {
      const h = home.getBoundingClientRect()
      for (const d of all) {
        if (d.kind !== "box" || !d.ground || d.b - d.t > 60 || d.cutX || d.cutY || !d.el.closest("button,[role=button]")) continue
        const [side, up] = [Math.min(h.right - d.r, d.l - h.left), Math.min(h.bottom - d.b, d.t - h.top)]
        if (side >= 0 && up >= 0 && side < 28 && up < 28 && Math.abs(side - up) >= near) found.push({ rule: "corner", by: +(side - up).toFixed(1), region: say(home), a: [flat(d)], b: [{ l: h.left, t: h.top, r: h.right, b: h.bottom, name: say(home) }], count: [1, 1] })
      }
    }
  }
  /* What stands in one row sits on one middle, or its words on one line. */
  const middles = new Map()
  for (const d of things) {
    if (d.lines > 1 || d.kind === "picture" || d.cutY) continue
    let row = d.kind === "box" ? d.el.parentElement : d.el, child = d.el
    for (; row && row !== root; child = row, row = row.parentElement) if (/flex/.test(style(row).display) && /^row/.test(style(row).flexDirection) && /center|baseline/.test(style(row).alignItems) && row.childElementCount > 1 && child !== row) break
    if (!row || row === root || style(child).position === "absolute") continue
    const tall = d.kind === "box" ? d.b - d.t : d.size || d.b - d.t
    if (tall > 48 || (d.kind !== "box" && child.getBoundingClientRect().height > 2.4 * tall + 14)) continue
    if (!middles.has(row)) middles.set(row, new Map())
    const own = { ...d, mid: d.mid ?? (d.t + d.b) / 2 }
    const had = middles.get(row).get(child)
    if (had && d.kind !== "box" && had.kind !== "box" && Math.abs(had.mid - own.mid) > 4) {
      const [t, b] = [Math.min(had.t, d.t), Math.max(had.b, d.b)]
      middles.get(row).set(child, { ...had, t, b, mid: (t + b) / 2, base: undefined, stack: true })
    } else if (!had || (d.kind !== "box" && had.kind === "box")) middles.get(row).set(child, own)
  }
  for (const [row, of] of middles) {
    const parts = [...of.values()]
    for (let i = 1; i < parts.length; i++) {
      const [a, b] = [parts[i - 1], parts[i]]
      if (a.stack || b.stack) continue
      const by = b.mid - a.mid
      if (Math.abs(by) <= off || Math.abs(by) > 14) continue
      if (a.base !== undefined && b.base !== undefined && Math.abs(a.base - b.base) <= off) continue
      found.push({ rule: "middle", by: +by.toFixed(1), region: say(row), a: [flat(a)], b: [flat(b)], at: [a.mid, b.mid], count: [1, 1] })
    }
  }
  return { found, drawn: things.map(flat) }
}
