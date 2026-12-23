---
title: Use from outside
summary: Use the KT on your computer from a phone or tablet. A switch opens a guarded address, a QR code pairs the device, and you allow it at the computer.
tags:
  - guides
  - deployment
  - mobile
---

# Use from outside

A switch at the computer opens an address for other devices. You scan a QR code with the
phone, compare a number, and allow the phone. No password is involved.

The switch is off by default, and off again after KT restarts.

## Turn it on

1. At the computer, open **Settings → Use from outside** and press **Open** next to
   **Home network**. KT checks that nobody gets in without pairing, then shows a QR code.
2. Scan the code with the camera of the phone. The phone shows a number.
3. The computer asks whether to allow the phone. Compare the number and allow it.

In a terminal, for example over SSH:

```bash
kt serve tunnel                  # open, print the QR code, ask about the phone
kt serve tunnel status           # address and paired devices
kt serve tunnel remove <id>      # remove a device
kt serve tunnel close            # close it
kt serve tunnel --way ngrok      # open another way than the home network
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
  `cloudflared` ends it, and its devices have to pair again. It also closes when no device
  used it for 12 hours.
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

- They open only when you press **Open**, also after a restart of KT. They stay open when no
  device uses them.
- Everything passes through the company, which can read it.
- **Set up again** (`kt serve tunnel forget <way>`) closes the address and removes its setup
  and devices from KT. The tunnel and the DNS entry stay in your Cloudflare account, and the
  login stays in `.cloudflared`. KT uses that tunnel again for the next name; delete what you
  do not need any more there.

## What a paired device can do

Everything you do on the page, **the terminal included**. These stay at the computer:

- use from outside itself, and the list of devices
- accounts, access tokens and the host token
- API keys, provider logins, MCP servers and config files
- updates

This list guards the page and its API. Somebody with the terminal can change files on the
computer, so allow only devices you would hand your keyboard to.

If KT has [user accounts](authentication.md), pairing comes first and the login after it.

## Paired devices

The list shows each device and when it was here last. **Remove** disconnects it at once. A
device that is not used for 30 days is removed. On the device itself,
**Settings → Use from outside → Unpair** does the same.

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
