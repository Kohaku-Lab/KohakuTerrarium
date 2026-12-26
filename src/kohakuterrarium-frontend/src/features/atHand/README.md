# At hand

What the page and the phone want of each other in the KT app for Android. In a browser none of it is loaded.

| File           | What it does                                                                                                                                   |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `useAtHand.js` | Starts the two below, once                                                                                                                     |
| `people.js`    | Leaves the app the conversations used last with a face each: for the share sheet, the home screen, a long press on the icon, and notifications |
| `wanted.js`    | Goes where a notification, a widget, a shortcut, a tag or the tile leads, and takes what another app shared                                    |
| `ToWhom.vue`   | Which conversation gets it, where that was not said                                                                                            |

Its settings are `features/settings/remote/AtHandRows.vue`. The other side is `packaging/android/template` (`AtHand.java`, `Door.java`); the calls between are `hand` and `onHand` in
`platform/device/phoneHands.js`. What was shared goes into the message box through `state/newSession/firstMessage.js`, and nothing
is sent by itself.
