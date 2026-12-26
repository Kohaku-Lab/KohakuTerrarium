/* Runs beside the page: hands what the microphone hears to it, in pieces of 4096 samples. */
/* global AudioWorkletProcessor, registerProcessor */

class Listener extends AudioWorkletProcessor {
  constructor() {
    super()
    this.piece = new Float32Array(4096)
    this.filled = 0
    this.port.onmessage = () => {
      this.port.postMessage(this.piece.slice(0, this.filled))
      this.port.postMessage(null)
      this.filled = 0
    }
  }

  process([channels]) {
    const heard = channels?.[0]
    if (!heard) return true
    for (const one of heard) {
      this.piece[this.filled++] = one
      if (this.filled < this.piece.length) continue
      this.port.postMessage(this.piece.slice())
      this.filled = 0
    }
    return true
  }
}
registerProcessor("kt-listener", Listener)
