import '../figures/figure.css'
import '../styles/site.css'
import '../styles/code.css'
import '../styles/build.css'
import { anatomy } from './build/anatomy.js'
import { bench } from './build/bench.js'
import { ground } from './build/ground.js'
import { sockets } from './build/sockets.js'
import { enliven } from '../figures/figure.js'

const part = (name) => document.querySelector(`.${name}`)

ground(part('ground'))
bench(part('bench'))
enliven(document)
const draw = [anatomy(part('anatomy')), sockets(part('sockets'))]
const place = () => draw.forEach((step) => step())
addEventListener('resize', () => requestAnimationFrame(place))
document.fonts.ready.then(place)
place()
