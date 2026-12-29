---
title: Use from outside
summary: Use the KT on your computer from a phone or tablet, or let an agent such as ChatGPT use the computer. A switch opens a guarded address, a QR code pairs the device, and you allow it by comparing a number.
tags:
  - guides
  - deployment
  - mobile
  - phone
  - remote
---

# Use from outside

Scan a code, and your phone is in the same KT: you see every session, answer what a creature asks, look at its
changes and give it new work, at home or on the way. The creatures, files and keys stay on the computer.

- **A phone, a tablet or another computer**: open an address at the computer, scan its QR code, compare a number,
  allow the device. At home it goes over your own network, elsewhere over Cloudflare or ngrok; see
  [The ways in](#the-ways-in).
- **The [Android app](#the-android-app)** adds notifications you can answer, sharing into KT, a widget, and KT on the
  phone itself, without a computer.
- **An agent such as ChatGPT or Claude** can [work in your folders](#let-an-agent-use-this-computer).

The address is closed until you open it. What you opened, the home network or a [fixed address](#the-ways-in),
opens again by itself after every restart of KT, until you close it. To let creatures run on a second computer too, see
[Several computers](laboratory.md).

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Open or close it | Settings → **Phone and remote** | | `kt serve tunnel`, `kt serve tunnel close` |
| Open one more address beside it, or close one of them | Settings → **Phone and remote** | | `kt serve tunnel --way <way>`, `kt serve tunnel close --way <way>` |
| Allow a new device | The question on the computer or on a paired device | | The question of `kt serve tunnel` |
| See and remove devices | Settings → **Phone and remote** → **Paired devices** | | `kt serve tunnel status`, `kt serve tunnel remove <id>` |
| Let an agent such as ChatGPT in, see what it did, remove it | Settings → **Phone and remote** → **Agents** | | [`kt mcp-serve`](mcp-server.md) |

## Turn it on

1. At the computer, open **Settings → Phone and remote** and press **Open** next to
   **Home network**. KT shows a QR code.
2. Scan the code with the camera of the phone. The phone shows a number.
3. The computer asks whether to allow the phone. Compare the number and allow it. A paired
   device and the page of an administrator who signed in ask the same, so you can add one
   while you are out. If you close the question, the phone keeps waiting for up to five minutes; answer it in the same
   place in the settings.

<img class="when-light" src="../pictures/pair-3-allow-light.webp#gh-light-mode-only" alt="The question on the computer whether to allow a phone, with the number both must show" width="416">
<img class="when-dark" src="../pictures/pair-3-allow-dark.webp#gh-dark-mode-only" alt="The question on the computer whether to allow a phone, with the number both must show" width="416">

In a terminal, for example over SSH:

```bash
kt serve tunnel                  # open, print the QR code, ask about the phone
kt serve tunnel status           # address and paired devices
kt serve tunnel remove <id>      # remove a device
kt serve tunnel close            # close every address; --way ngrok: only that one
kt serve tunnel --way ngrok      # open ngrok, beside what is open already
kt serve tunnel allow-public     # let your own tunnel in without a login of KT
kt serve tunnel refuse-public    # undo that
kt serve tunnel page             # let the page of another KT use this one
```

KT has to be running (`kt serve start` or the desktop app). The commands work when KT asks
for a login too: they use a key file in the config folder that only you can read.

A code is valid for 5 minutes and for one device. After five wrong codes it is void.

### The Android app

The app shows one KT at a time, and asks at its first start where that runs:

- **Connect to my computer**: KT runs on the computer, with its files and programs, Claude Code and Antigravity too. The
  phone is the screen. There are two ways to it:
  - **Scan the QR code**: open the home network on the computer as above and hold the QR code in the frame, or type the
    address and the eight characters beside it. Compare the number, and allow the phone at the computer. Without KT on
    the computer, the app has the one-line install to send to yourself.
  - **Enter its address**: for a KT that opens in a browser already, on a server of your own, through Tailscale or at a
    domain. Its page asks for the host token or the login if the server wants one, and keeps it for the next time.
- **Run on this phone**: KT and its creatures run in the app, and their files lie on the phone. The app
  brings bash and Git, and Claude Code and Antigravity can be [installed there](connect-agents.md#in-the-android-app-without-a-computer).
  There are no other programs of a computer, and no browser for creatures.

A line at the top of the first page says where KT runs. Tap it to change places; Settings → **Phone and remote** →
**Where KT runs** does the same. The list has this phone and every computer you ever connected, on whichever of them you
are, with whether it answers; one tap opens it. A computer leaves the list only when you remove it there, and its logins on
this phone go with it. The app opens at the one used last. While that is a computer, KT does not run on the phone.

What you save in the app, a file, a picture or a session, goes to the folder Downloads of the phone. **+** beside the
message field adds files, pictures and photos of the phone.

**What creatures write on the phone** is in Android's Files app: tap the menu at the top left, then KohakuTerrarium. There you
can open, change, rename, copy and delete the files, and creatures see it. Any other app that lets you choose a file reaches them
too. In KT, **Open in Files** stands in the menu of a project and below a file. Keys, logins and sessions are not shown. A cable
does not reach these files. To take a whole project along, press its folder long and choose **Copy to…** in the menu: in Documents or
Downloads the copy is a folder like any other. **Uninstalling KohakuTerrarium deletes them**, with your
sessions and settings; an update keeps them.

When the computer does not answer, the app says so and offers the phone meanwhile; it goes back by itself once the
computer answers again. When [several addresses](#the-ways-in) are open, the app learns each of them by itself while it is
connected, and takes the one that answers, the home network first. If the connection is lost while you write, a button changes
over, so that your text stays. A code scanned with the camera app of the phone opens in the browser, not in the app: the pairing
of each is its own.

What the app adds to the phone, for the KT it shows, on a computer or on the phone:

- **Notifications you can answer.** Switch them on in Settings → **Notifications**. A question shows who asks and its
  options: press one, or write. The answer goes out also when the app is not running, and waits when the computer cannot be
  reached. What needs your permission, and work that is handed in, opens in KT. While a creature works on what you asked for
  and you are elsewhere, a silent notification says who and for how long.
- **Sharing.** Choose KT in the share sheet of any app, or a creature in its first row; for marked text, the menu of the
  selection has **Give to KohakuTerrarium**, behind its three dots; an app that does not show it there has **Share**. It ends in
  the message field, and you send it.
- **Home screen and quick settings.** Settings → **Phone and remote** adds a widget that shows who waits for you, a
  creature whose conversation opens with a tap, and a tile to write to KT. A long press on the icon of KT shows the creatures
  you used last.
- **Speaking.** The microphone in the message field records, and the KT the app shows has a [model](voice.md) write it down;
  the recording is not kept. Without such a model the speech screen of the phone opens instead: then KT gets only the text
  and hears nothing. Answers are read aloud with the voices of the phone.

The figure in the chat leans with the phone; it stands still with **Remove animations** in Android's settings.

**Permissions.** With KT on the phone, a creature that needs the position, the microphone or the camera makes Android ask you, while
KT is on the screen. What you allow, every creature on this phone that runs code can use. Settings → **Phone and remote** → **What
Android lets KT use** shows it and leads to the page of Android where you take it back.

**The phone works for the computer.** On the page of a computer that [lets machines join](laboratory.md#let-machines-join-from-the-page),
Settings → **Phone and remote** → **This phone works for the computer** makes the phone one of its machines: choose it under **Run
on** for a new session, and the creature has the files, programs and network of the phone. It goes on while the app is closed and
after the phone was restarted, and a notification with **Turn off** shows it. Android lets a phone on its battery sleep; for that
time the computer shows it as away, and what it does goes on afterwards. The phone uses the keys of the computer for this, and its
own KT beside it keeps its own. Only one computer at a time. Whoever may use KT on that computer can then run commands on the
phone, in the folder of the app. The sessions and keys of the phone's own KT lie there too; other apps and their data stay out of
reach, but what Android lets KT use, such as the position, does not.

**The phone wakes a creature.** Charging, unplugging, the touch of an NFC tag, and arriving at or leaving a place are told to every KT the
app has opened, and wake the [creatures](creatures.md) and [Gems](gems.md) that wait for it.

- **NFC tags (experimental)**: Settings → **Phone and remote** → **Write an NFC tag** puts a name on a tag that can be written, for
  example an NTAG213 sticker. Touch it with the unlocked phone. It can open a conversation too. Only the name is on the tag, so
  another phone with the app may use the same one.
- **Places (experimental)**: at the place itself, Settings → **Phone and remote** → **Name this place** gives it a name and a circle
  of 100 m to 1 km. Android has to allow the position **all the time**, and creatures on this phone that run code can then read it too. It comes some minutes late, on a phone without Google's
  services up to half an hour, and a place you only pass may not be noticed. Only the name goes to KT; the position stays on
  the phone.
- **Charging** is told at once while a KT runs on the phone or the phone works for a computer. Otherwise Android starts the app
  for it, about a quarter of an hour after you plugged in, or at once with the battery above 90 %. Unplugging before that is not
  noticed then.
- **The phone's own KT** ends when you swipe the app away. Its creatures are woken only while it runs, so leave the app with
  the home button; a computer hears of it in both cases.
- What cannot be told within an hour is dropped.

### On the home screen

Add KT to the home screen of the phone or tablet, and it opens without the bars of the browser:

- **iPhone, iPad**: in Safari tap **Share**, then **Add to Home Screen**. KT on the home screen is
  a device of its own, so it asks for a code once when you open it. Press **Show a code** at the
  computer and type the eight characters. Notifications of KT need this way too.
- **Android**: in the menu of Chrome tap **Add to Home screen**. It uses the pairing of Chrome.

Do this with a [fixed address](#the-ways-in) or in the home network. A temporary address is another
one after each opening, and the icon would lead nowhere.

### Notifications while KT is closed

A phone can tell you that a creature waits for your answer, that a turn you asked for has ended,
what your [Gems](gems.md#how-it-tells-you) found out, or that somebody [gave you a copy](give-a-copy.md), while the page is closed and the phone is locked. On that phone open Settings → **Notifications**
and switch on **Also when KT is closed**; **Try it** sends one at once. A tap opens the question. **When an answer is finished**, **When a Gems has a result**
and, on a server with other accounts, **When somebody gives you a copy** can be switched off by themselves. In a browser you answer in KT, in the [Android app](#the-android-app) on the notification itself.

- The Android app needs no `https`: it works with every address, also in the home network. In a browser the page needs an `https` address: your own domain at Cloudflare, ngrok, or a proxy of your own.
  The browser on the computer KT runs on needs none. The home network has no `https`, so a phone that comes in there gets no
  notifications, and the page says so. A temporary address works until it is opened again, then a tap leads nowhere.
- On an iPhone or iPad (iOS 16.4 or later) it works only for KT [on the home screen](#on-the-home-screen):
  switch it on there.
- An answer on one device takes the notification away on the others. A device on which KT is open in front of you gets none. A question that somebody has open on another device is sent only when they leave it unanswered.
- When the browser changes its address at the push service, it tells KT by itself, also while no page is open.
- Do several servers use one KT folder, such as the desktop app and `kt serve`? The device hears once of what happens in
  any of them. A tap opens the server at which you switched it on: there you can read what is new, and answer a question
  once its session is not open in another server any more.
- A device gets nothing any more once you switch it off, remove it (on any device, on the same page), sign out
  there, or remove its pairing.

**What others get to see.** KT sends to no push service before you switched this on. From then on each
notification goes through the push service of the browser's maker: Google for Chrome, Mozilla for Firefox,
Apple for Safari, Microsoft for Edge. For the Android app that is Google too; on a phone without Google's services an app
for UnifiedPush such as [ntfy](https://ntfy.sh) does it, once it is installed. From the KT on the phone itself nothing leaves the phone. The service sees the internet address of your computer, which subscription a message is for, when it was sent
and roughly how long it is. It cannot read the text: that is encrypted for your browser (Web Push, RFC 8291).
As the sender KT names the address of its project, nothing of you. KT keeps its key and the list
of devices in the folder `push` of the [config folder](settings.md).

## The ways in

| Way | Address | Encrypted |
|---|---|---|
| Home network | `http://<address of the computer>:8031` | No |
| Temporary Cloudflare address (experimental) | `https://<random words>.trycloudflare.com` | Yes, up to Cloudflare |
| Your own domain at Cloudflare | `https://<name you choose>` | Yes, up to Cloudflare |
| ngrok | the fixed address of your ngrok account | Yes, up to ngrok |

Several can be open side by side, each with its own **Open** and **Close**: the home network at
home and an address on the internet for the way, for example. **Close** ends only that address,
and what came in through it. One pairing code is good at every open address; with two or more
open, the card lets you choose where its QR code leads.

A phone is paired once and stands in the list once. In its browser, **Settings → Phone and
remote** shows the other open addresses; **Open** beside one leads there without pairing again. KT on the home
screen of an iPhone keeps to the address it was added from; add it once more from the other one
and type its code. With [user accounts](authentication.md) you log in once at each address.

**Home network** is for devices on the same Wi-Fi or cable network. The connection is not
encrypted: somebody else on that network could read along and copy the pairing. Use it only
on a network you trust. If the phone does not reach the computer, check that the firewall of
the computer lets Python accept connections on private networks.

Once opened, it opens again by itself whenever KT starts, until you press **Close**, and paired devices
stay paired. Without a network it waits for one, and it opens in whichever network the computer is in
then: close it before you take a laptop to one you do not trust.

**Temporary Cloudflare address** works from anywhere and needs no account. In a terminal:
`kt serve tunnel --way cloudflare-quick`.

- It needs `cloudflared`, a program by Cloudflare. KT downloads it from
  Cloudflare's releases on GitHub (20 to 56 MB) and starts it only when its fingerprint is
  the published one. A `cloudflared` you installed yourself is used as it is.
- The address is a new one every time, and opening it takes up to a minute. Closing it,
  a restart of KT, or the end of `cloudflared` ends it. A device that knows only this address
  has to pair again; one that can use another address too stays paired until you remove it. The
  address does not close by itself when nobody uses it.
- Everything passes through Cloudflare, which can read it.
- Cloudflare offers such addresses for testing, does not promise that they keep working, and
  allows 200 requests at a time. [Its terms](https://www.cloudflare.com/website-terms/)
  apply.

**Your own domain at Cloudflare** keeps its address, so paired devices stay paired. You need
a Cloudflare account (the free one is enough) that manages a domain of yours, and
`cloudflared` as above. In a terminal: `kt serve tunnel --way cloudflare-fixed`.

1. Press **Set up**, then **Log in**. Cloudflare's page opens in the browser of the computer;
   choose your domain there. `cloudflared` keeps the login in the `.cloudflared` folder of
   your user. A login that is already there is used.
2. Enter a name that is still free, for example `kt.example.com`. KT creates a tunnel and the
   DNS entry in your account. It never replaces an entry that exists.

**ngrok** also keeps its address. [Install ngrok](https://ngrok.com/download) yourself; KT
does not download it. In a terminal: `kt serve tunnel --way ngrok`.

1. Press **Set up** and paste the
   [key of your account](https://dashboard.ngrok.com/get-started/your-authtoken). KT keeps it
   in its config folder and does not show it again.
2. Leave the address empty to use the free one of your account, or enter one of a paid plan.

The free plan of ngrok has a monthly limit (20,000 requests and 1 GB) and shows a notice
before the first visit.

For both fixed addresses:

- One that was open opens again by itself when KT starts, and when the connection was lost.
  **Close** ends that.
- If `kt mcp-serve` has the same address open, both say so; see
  [One address, two programs](mcp-server.md#one-address-two-programs).
- When two KT servers share a config folder, only one of them has the address open. The other
  one takes over when the first one stops.
- Everything passes through the company, which can read it.
- **Set up again** (`kt serve tunnel forget <way>`) closes the address and removes its setup
  and devices from KT. The tunnel and the DNS entry stay in your Cloudflare account, and the
  login stays in `.cloudflared`. KT uses that tunnel again for the next name; delete what you
  do not need any more there.

## What a paired device can do

Everything you do at the computer: the terminal, API keys, accounts, MCP servers, updates, and
this switch itself, allowing a new device included. So allow only devices you would hand your keyboard to.

A device that closes the address it uses cuts itself off there until somebody opens it again;
at the other addresses it goes on. A page that is still open says so when its address was closed; after a lost
connection it comes back by itself.

If KT has [user accounts](authentication.md), pairing comes first and the login after it.

Everybody with an account brings their own phone: **Settings → Phone and remote** shows them the
code and the address while an administrator has one open, they allow the phone by its number
themselves, and remove it there again. The phone can do what the account it logs in with may do;
opening, closing and setting up an address stays with administrators. While no address is open,
the page shows its own one, which works in the same network.

## Paired devices

The list shows each device and when it was here last. **Remove** disconnects it at once, at every address. A
device stays paired until you remove it; one that was not used for 90 days is marked. On the device itself,
**Settings → Phone and remote → Unpair** does the same.

## Let an agent use this computer

ChatGPT, Claude, Claude Code and other agents that speak MCP can work in folders on this
computer: read and change files, and run commands. Everything is under
**Settings → Phone and remote → Agents**; no terminal is needed.

1. Choose one or more folders. Commands an agent runs can also reach the rest of the computer;
   a folder is where it works, not a wall around it.
2. Choose how agents reach the computer: one of [the ways in](#the-ways-in) that lead to the
   internet. The home network is not offered, because a sign-in needs an encrypted address.
3. Press **Open**. The address appears, with the steps for ChatGPT, Claude and others. More of
   them can be open side by side; an agent stays with the address it was added with.
4. The agent opens a page with a number. The computer shows the same number and asks; press
   **Same number, allow**. This happens once per agent.

For 15 minutes after **Open** or **Show the steps** the question opens by itself. Later it is a
row on the same page. An agent that asks waits for ten minutes.

| Agent | How it comes in |
|---|---|
| ChatGPT, claude.ai | Paste the address where the steps on the page say, and allow it |
| Claude Code | `claude mcp add --transport http kt <address>`, then sign in with `/mcp` |
| One that cannot sign in | **Others → Make an address**: an address of its own with a key in it. Whoever has that address gets in |

Your account must be allowed to add a server of its own:

- ChatGPT: certain on [Business, Enterprise and Edu](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta);
  on Business an admin or owner adds it. OpenAI does not say it for other plans: press **+** at
  `chatgpt.com/plugins`, and without **Add custom MCP server** your account cannot do it yet.
- Claude: [on every plan, one on the free plan](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp).
  On Team and Enterprise an owner adds it first.

**The temporary address** is a new one every time. When KT or the connection ends, remove KT in
ChatGPT or Claude, add it with the new address, and allow it again. With your own domain or
ngrok the address opens again by itself after a restart, and nobody is asked again.

**OpenAI's tunnel** (experimental) is a way for ChatGPT alone, without a public address.

1. At the OpenAI Platform, create a [tunnel](https://platform.openai.com/settings/organization/tunnels)
   and a [key](https://platform.openai.com/settings/organization/api-keys) with the tunnel rights
   **Read** and **Use**.
2. Download [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) and unpack
   it. KT does not download it. On a Mac, start it once in a terminal: macOS may first ask whether
   it may run.
3. Choose **OpenAI's tunnel** and enter the ID of the tunnel, the key and where the program lies.
   KT keeps the key in its config folder and does not show it again. Then press **Open**.
4. In ChatGPT, choose **Tunnel** under **Connection** instead of pasting an address.

Nobody signs in there, so there is no question: whoever may use the tunnel at OpenAI gets in.
ChatGPT has a row like every agent; **Remove** also closes the tunnel. Give the
page and `kt mcp-serve` a tunnel each: with one for both, OpenAI may send a request to
[either of them](mcp-server.md#one-address-two-programs), and both say so.

Each allowed agent has a row with its last use. **Details** lists its last 50 calls since KT
started, and has two switches:

| Switch | What the agent gets |
|---|---|
| **Use a screen** | A desk of its own in the places chosen for [computer use](computer-use.md) |
| **Manage KT** | The whole KT, like a [Symbiont](symbionts.md) that manages it: sessions, creatures, their questions |

After a change, refresh the tools of KT in ChatGPT or Claude; they do not look by themselves.
**Remove** shuts one agent out at once, ends the commands it started and deletes their results;
it has to be allowed again to come back. **Close** does this to all of them.

Each agent sees the results of its own commands only. Of the others it sees what runs right now,
without the output, and may stop what is in its way. Scripts that use the same key count as one
agent.

Phones and agents are separate: each side is opened and closed by itself. They may use the same
way, and then share its address, or two different ones. An agent never reaches KT's own pages,
and a paired phone is a stranger at an address that is open for agents only.

[`kt mcp-serve`](mcp-server.md) does the same from a terminal, without a KT server. Both use the
same list of folders. Both can be open at the same time with addresses of their own; one fixed
address belongs to whichever opened it first.

## Pages of another KohakuTerrarium

The page of one KT can use another KT: **Add a server** in its server list. When the page
comes from the internet, for example `https://kt.example.com`, and the KT you add has no
login, that KT does not answer it until you allow the page. Otherwise any website you visit
could use your computer. Pages on your own network need nothing.

1. At the computer of the KT you want to use, open **Settings → Phone and remote** and press
   **Show a code** at **Allow another page** (`kt serve tunnel page` in a terminal).
2. On the other page, add this KT as a server and enter the code.
3. The computer asks whether to allow the website. Compare the number and allow it.

If you enter the address of the other page (`kt serve tunnel page https://kt.example.com`), you
also get a link that opens it with the code filled in, and a QR code when other devices reach
this KT.

The code works for 5 minutes and for one page. A website never makes the question appear by
itself: it needs the code. The page is allowed in that browser only and stands under **Paired
devices**, where **Remove** cuts it off at once. It can do what a paired device can.

The desktop app has no such code: it answers no web page but its own window.

With a [host token or required accounts](authentication.md), or after **I protect it myself**,
no page needs a code.

## How it is guarded

- The address leads to a port of its own that checks every request. The port KT itself
  listens on is never exposed.
- A device that is not paired gets the pairing page and nothing else, whatever path it asks
  for.
- [Computers of another network](laboratory.md#let-a-computer-of-another-network-join) that run creatures have an entrance
  of their own. Opening one does not open the other: where only they may come in, a phone gets nothing, not even
  the pairing page.
- KT stores only a hash of a device's secret.

## A login of Cloudflare in front

KT checks every request itself. With your own domain you can also let Cloudflare ask for a login before
anybody sees KT (Cloudflare Access, part of Zero Trust).

1. Open the address in KT first.
2. At [dash.cloudflare.com](https://dash.cloudflare.com), open **Zero Trust**. The first time it
   asks for a team name and a plan; the free plan asks for payment details and costs nothing.
3. **Access controls → Applications → Create new application → Self-hosted and private → Add
   public hostname**: choose the address of KT.
4. Add a policy with the action **Allow** for **Emails**, and enter your own.
5. For agents, open the application again: **Edit → Destinations → Manage public paths**. Add
   `/agents/*` and `/.well-known/*`, and `/api/link/*` for agents that come with `kt-link`. There KT
   checks alone; the page with the number stays behind the login.

## Tunnels you run yourself

Without a login, KT refuses requests that come through a tunnel, such as your own `cloudflared`
or `ngrok`, or under a public host name. That does not replace a login: set one before others can
reach your KT, or anybody with the address can use your computer. See
[Requests from the internet](authentication.md#requests-from-the-internet).

If your tunnel or proxy already checks who gets in, open **Settings → Phone and remote** at the
computer after such a request was refused, and press **I protect it myself**. On a server
without a screen, run `kt serve tunnel allow-public`. **Refuse again** undoes it. The desktop app
lets in that one address only, and lists it there with **Remove**.

With Tailscale, on the computer of KT:

1. Run `tailscale serve --bg 8001`. It prints an address such as `https://my-pc.tail1234.ts.net`; `8001` is the port in the address that KT shows.
2. Open that address on the other device. A KT from `kt serve` is there at once.
3. The desktop app refuses the first time and says so: press **I protect it myself** there, as above. From then on, it answers at this address, and every device of your Tailscale network that may reach this computer can use KT.
