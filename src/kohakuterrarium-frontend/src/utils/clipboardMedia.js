/** Copy and save text and pictures. */

export function copyText(text) {
  if (!navigator.clipboard?.writeText) return Promise.reject(new Error("Clipboard unavailable"))
  return navigator.clipboard.writeText(text)
}

/** The picture as PNG, the one image type browsers put on the clipboard. */
async function toPng(blob) {
  if (blob.type === "image/png") return blob
  const url = URL.createObjectURL(blob)
  try {
    const image = new Image()
    image.src = url
    await image.decode()
    const canvas = document.createElement("canvas")
    canvas.width = image.naturalWidth
    canvas.height = image.naturalHeight
    canvas.getContext("2d").drawImage(image, 0, 0)
    return await new Promise((resolve, reject) =>
      canvas.toBlob((png) => (png ? resolve(png) : reject(new Error("Copy failed"))), "image/png"),
    )
  } finally {
    URL.revokeObjectURL(url)
  }
}

/** Copy the picture `blob` (a promise) resolves to; the write starts within the click. */
export function copyImage(blob) {
  if (!navigator.clipboard?.write || typeof ClipboardItem !== "function")
    return Promise.reject(new Error("Clipboard unavailable"))
  return navigator.clipboard.write([
    new ClipboardItem({ "image/png": Promise.resolve(blob).then(toPng) }),
  ])
}

export function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
