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
```

KT has to be running (`kt serve start` or the desktop app). The commands work when KT asks
for a login too: they use a key file in the config folder that only you can read.

A code is valid for 5 minutes and for one device. After five wrong codes it is void.

## The ways in

| Way | Address | Encrypted |
|---|---|---|
| Home network | `http://<address of the computer>:8031` | No |

**Home network** is for devices on the same Wi-Fi or cable network. The connection is not
encrypted: somebody else on that network could read along and copy the pairing. Use it only
on a network you trust. If the phone does not reach the computer, check that the firewall of
the computer lets Python accept connections on private networks.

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
