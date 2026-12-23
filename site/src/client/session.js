import '../../../art/creatures/creatures.css'
import '../graph/world.css'
import '../styles/site.css'
import '../styles/session.css'
import { follow } from './session/follow.js'
import { timeline } from './session/timeline.js'

timeline(document.getElementById('timeline'))
document.getElementById('scrub').hidden = false
follow(document.getElementById('now'), [...document.querySelectorAll('.moments article')])
