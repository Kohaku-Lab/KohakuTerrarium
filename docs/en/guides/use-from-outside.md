---
title: Use from outside
summary: Use the KT on your computer from a phone or tablet. A switch opens a guarded address, a QR code pairs the device, and you allow it at the computer.
tags:
  - guides
  - deployment
  - mobile
---

# Use from outside

This page is for using your KT on a phone, a tablet or another computer, and for ending that again.
The creatures stay on this computer; to let them run on a second one too, see
[Laboratory](laboratory.md).

A switch at the computer opens an address for other devices. You scan a QR code with the
phone, compare a number, and allow the phone. No password is involved.

The switch is off by default. After a restart of KT, only a [fixed address](#the-ways-in) that
was open opens again by itself.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Open or close it | Settings → **Use from outside** | | `kt serve tunnel`, `kt serve tunnel close` |
| Choose another way in | Settings → **Use from outside** | | `kt serve tunnel --way <way>` |
| Allow a new device | The question on the computer | | The question of `kt serve tunnel` |
| See and remove devices | Settings → **Use from outside** → **Paired devices** | | `kt serve tunnel status`, `kt serve tunnel remove <id>` |

## Turn it on

1. At the computer, open **Settings → Use from outside** and press **Open** next to
   **Home network**. KT checks that nobody gets in without pairing, then shows a QR code.
2. Scan the code with the camera of the phone. The phone shows a number.
3. The computer asks whether to allow the phone. Compare the number and allow it. If you
   close the question, the phone keeps waiting for up to five minutes; answer it in the same
   place in the settings.

In a terminal, for example over SSH:

```bash
kt serve tunnel                  # open, print the QR code, ask about the phone
kt serve tunnel status           # address and paired devices
kt serve tunnel remove <id>      # remove a device
kt serve tunnel close            # close it
kt serve tunnel --way ngrok      # open another way than the home network
kt serve tunnel allow-public     # let your own tunnel in without a login of KT
kt serve tunnel refuse-public    # undo that
kt serve tunnel page             # let the page of another KT use this one
```

KT has to be running (`kt serve start` or the desktop app). The commands work when KT asks
for a login too: they use a key file in the config folder that only you can read.

A code is valid for 5 minutes and for one device. After five wrong codes it is void.

## The ways in

| Way | Address | Encrypted |
|---|---|---|
| Home network | `http://<address of the computer>:8031` | No |
| Temporary Cloudflare address (experimental) | `https://<random words>.trycloudflare.com` | Yes, up to Cloudflare |
| Your own domain at Cloudflare | `https://<name you choose>` | Yes, up to Cloudflare |
| ngrok | the fixed address of your ngrok account | Yes, up to ngrok |

**Home network** is for devices on the same Wi-Fi or cable network. The connection is not
encrypted: somebody else on that network could read along and copy the pairing. Use it only
on a network you trust. If the phone does not reach the computer, check that the firewall of
the computer lets Python accept connections on private networks.

**Temporary Cloudflare address** works from anywhere and needs no account. In a terminal:
`kt serve tunnel --way cloudflare-quick`.

- It needs `cloudflared`, a program by Cloudflare. KT asks before it downloads it from
  Cloudflare's releases on GitHub (20 to 56 MB) and starts it only when its fingerprint is
  the published one. A `cloudflared` you installed yourself is used as it is.
- The address is a new one every time. Closing it, a restart of KT, or the end of
  `cloudflared` ends it, and its devices have to pair again. It does not close by itself
  when nobody uses it.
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
before the first visit. If `kt mcp-serve` already uses the same ngrok address, only one of
the two can be open.

For both fixed addresses:

- One that was open opens again by itself when KT starts, and when the connection was lost.
  **Close** ends that.
- When two KT servers share a config folder, only one of them has the address open. The other
  one takes over when the first one stops.
- Everything passes through the company, which can read it.
- **Set up again** (`kt serve tunnel forget <way>`) closes the address and removes its setup
  and devices from KT. The tunnel and the DNS entry stay in your Cloudflare account, and the
  login stays in `.cloudflared`. KT uses that tunnel again for the next name; delete what you
  do not need any more there.

## What a paired device can do

Everything you do at the computer: the terminal, API keys, accounts, MCP servers, updates, and
this switch itself. Only one thing stays at the computer: allowing a new device. So allow only
devices you would hand your keyboard to.

A device that closes the address it uses, or opens another way, cuts itself off until somebody
opens it again. A page that is still open says so when its address was closed; after a lost
connection it comes back by itself.

If KT has [user accounts](authentication.md), pairing comes first and the login after it.

## Paired devices

The list shows each device and when it was here last. **Remove** disconnects it at once. A
device stays paired until you remove it; one that was not used for 90 days is marked. On the device itself,
**Settings → Use from outside → Unpair** does the same.

## Pages of another KohakuTerrarium

The page of one KT can use another KT: **Add a server** in its server list. When the page
comes from the internet, for example `https://kt.example.com`, and the KT you add has no
login, that KT does not answer it until you allow the page. Otherwise any website you visit
could use your computer. Pages on your own network need nothing.

1. At the computer of the KT you want to use, open **Settings → Use from outside** and press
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
- KT visits its own address like a stranger before it shows the code, and again every 30
  minutes. If it gets in, it closes the address.
- KT stores only a hash of a device's secret.

## Tunnels you run yourself

Without a login, KT refuses requests that arrive from the internet, for example through your
own `cloudflared` or `ngrok`. Otherwise anybody with the address could use your computer. See
[Requests from the internet](authentication.md#requests-from-the-internet).

If your tunnel or proxy already checks who gets in, open **Settings → Use from outside** at the
computer after such a request was refused, and press **I protect it myself**. On a server
without a screen, run `kt serve tunnel allow-public`. **Refuse again** undoes it.
