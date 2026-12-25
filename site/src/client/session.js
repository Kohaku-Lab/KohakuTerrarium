import '../figures/figure.css'
import '../graph/world.css'
import '../styles/site.css'
import '../styles/tty.css'
import '../styles/session.css'
import { screens } from './screens/screens.js'
import '../styles/spots.css'
import { follow } from './session/follow.js'
import { timeline } from './session/timeline.js'

const button = document.getElementById('play')
timeline(document.getElementById('timeline'), button)
button.hidden = document.getElementById('scrub').hidden = false
screens()
follow(document.getElementById('now'), [...document.querySelectorAll('.moments article')])
