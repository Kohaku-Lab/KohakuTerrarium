# Looks

A look is the small dragon girl that stands for a creature or a Gems and acts out what it is doing.
`src/kohakuterrarium/looks/` says which there are and gives them out; this folder draws them.

| Folder      | What is in it                                                                                                                                                                                                                                                                                            |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `store/`    | the set (`catalog.js`, fetched after the first screen), what the account has made (`madeLooks.js`), the switch for all, the one for faces, and the figure in the chat with its sizes, and whether they move (`shown.js`)                                                                                 |
| `choose/`   | the choice of a look: `LookChoice.vue` for a Gems, a creature that runs (`askForLook()` opens `CreatureLook.vue`) and one in Studio                                                                                                                                                                      |
| `own/`      | where a user makes one: `useMaker.js` holds the draft, `example/` is what `scripts/looks/example.py` makes                                                                                                                                                                                               |
| `play/`     | what a figure acts (`situation.js`), when it plays what (`tempo.js`), what one without movement shows (`still.js`), small moves of a whole picture (`moves.js`) and which of them each look likes (`nature.js`), when it notices the pointer (`visit.js`), how many of a crowd move at once (`stage.js`) |
| `figure/`   | the figure itself, the face for small places, the clock all of them move by; it sleeps until a picture is due                                                                                                                                                                                            |
| `chat/`     | the figure leaning on the composer                                                                                                                                                                                                                                                                       |
| `graph/`    | the figure on or in a card of the graph                                                                                                                                                                                                                                                                  |
| `helpers/`  | an axolotl for each sub-agent, a fish for each command in the background                                                                                                                                                                                                                                 |
| `pictures/` | what `scripts/looks/build.py` makes of the drawings; never edited by hand                                                                                                                                                                                                                                |

## Who has which

A creature gets one at random (`looks/choice.py`), or what `look:` in its config names. What the user
chooses for a running one goes before both: `POST /api/sessions/active/{session}/creatures/{creature}/look`
gives it to the creature on its machine (`terrarium/creature/looks.py`), saves it with the graph and tells
every window by the event `creature_look`. The look of a Gems is kept with the Gems, and its creature follows.

## Pictures

`pictures/girls/<id>/` holds, all with a transparent ground:

- `still.webp`: the figure leaning on the lower edge, 480 × 480
- `face.webp`: the face, 96 × 96, shown round on the colour of the look
- `work`, `busy`, `wait`, `idle`, `sleep` `.webp`: the frames of a loop in rows of four. Only `work`
  or `busy` has to be there; for what is missing the still picture stands and moves as a whole.
- an act of one picture, named in `looks.json` with its mood (`glad`, `sorry` or `idle`) and what
  it means: a loop of a single frame

`pictures/girls/loops.json` says of each loop how long every frame stays (`ms`), and in sizes of the
still picture how large a frame is drawn (`width`, `height`) and how far up the drawing reaches (`tall`).

The page fetches a picture when it is drawn. The size of all of them is part of the wheel, of the
desktop app and of the VS Code extension.

They have a licence of their own, `LICENSE-figures.md` at the top of the repository; a build carries
it as `web_dist/licenses/figures.md`, and the choice of a look shows it (`store/licence.js`).

## What moves when

- At work: the quiet loop `work`; the strong one `busy` at the beginning and again every 20 to 40 seconds.
- Waiting for the user: `wait` at once, again after 20 seconds, then each time twice as late.
- In the quiet loop the hands go on (`again` in `loops.json`) and rest; the little event of the loop
  happens every 8 to 18 seconds.
- Work is done: a glad act when it took 20 seconds or more, else a nod; nothing when the user stopped it.
  A failure: a sorry act, again every 15 to 40 seconds. A look without such an act bobs or slumps.
- An act of one picture that is wider than the room beside her moves over by what would not fit.
- While she does nothing else she breathes, each at her own pace, also where others have the places.
- Idle: the still picture; every 15 to 40 seconds `idle`, an idle act or a move of her nature, never
  the same twice in a row.
- Three minutes without anything, stopped or away: `sleep`. A Gems sleeps in its quiet hours, not by day.
- A Gems shows the act it chose (`figure` of its row) while nothing happens, until it wakes.
- The user is back after ten minutes without a sign (`away.js`): she wakes up and greets.
- Idle, and the pointer stays on her for 150 ms: one of `idle`, `work` and `busy` at once, another one
  than the last; `wait` is kept for a question. One that has fallen asleep wakes up, stands still for a
  moment and moves. It happens once until the pointer has left her box. A tap that meets no control does
  the same. At work, waiting, stopped or away she does not answer.
- Out of view or in a hidden tab: the leaning picture, and nothing runs.
- In the graph she stays for nine seconds after work, to be glad or sorry. Three move at once; one that waits for the user goes first, then the one the pointer is on.

## Without movement

The user chooses it in Settings or in the menu of the figure (`looksAnimated` in `store/shown.js`); until
then the motion setting of the system decides. Each figure then shows one picture for what happens
(`play/still.js`): at work that of `work` and that of `busy` take turns, one for each piece of work; after
20 seconds of work or more a glad act, after a failure a sorry one, both until the next thing happens.

`src/kohakuterrarium/looks/stills.json` is the one table of the frames, as `"loop/number"` counted from 1. A
look without the loop `wait` has a frame of another loop there. In a look a user has made
the first frame of each loop stands for it.

The picture is cut out of the sheet of its loop, which is let go right after. So there is no second set of files,
a change of the picture costs one decoding of a sheet, and between two changes there is no timer and
nothing is drawn. She does not answer the pointer then and does not slide.

## Where they stand

- In the chat the figure leans on the composer and the conversation ends above it. It goes below the
  edge while the reader is further up, unless the last line is still in view and none stands behind her, or she would take more than two thirds of the conversation, as above the
  keyboard of a tablet on its side: in a low window she is smaller, in steps and down to her size on a phone, whatever is written and
  however large the letters are; a long message in the composer lifts her. The pointer goes through it: she looks where it is
  (`figure/pointer.js`) and whether that is on what is drawn of her (`figure/shape.js`).
- The user can carry her (`chat/figureDrag.js`) along the composer or into the free space beside it, where
  she stands on the lower edge of the chat and the conversation needs no room for her (`chat/ground.js`). The place
  is kept on the device as a share of the width of the chat (`chatPlace` in `store/shown.js`). She makes way for the
  dock and its window from there too. While she is carried the conversation keeps the room it had.
- In the graph it is there while its creature works or waits, or while the pointer is on the card or on her. It
  stands on the card where all of it has room, above the head of a group on the edge of the group, else in the
  card with its feet on the lower edge. Where no loop has room only the still picture stands there.
  Nothing marked `data-words` is covered; what is marked `data-soft` fades while it stands there. It
  never touches the card of another, the head of a group, a port or the end of a line, and is never smaller than 64 px.
- The rows of the network and of the flow lie so far apart that each figure has room over its card
  (`graph/model/layout/place/figures.js`), unless the whole team would then be shown below 80 % of its size.

## Looks a user makes

Their ids begin with `own-`. `src/kohakuterrarium/looks/made/` reads a zip file or single pictures, says
what is wrong with them (`faults.py`; the page has the same codes in every language) and draws the same
kind of pictures as those above. One picture is enough; each picture with a name
of its own becomes an act called so. A look in the making is a draft on the server, so the page shows it as it
will be. The pictures come through the API with the login of the page, one by one when they are first
drawn. A look that is gone
is drawn as one of KT's own, always the same for the same id; a Gems gets another one at once.
