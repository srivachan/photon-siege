# Photon Siege

A camera shooter for phones that runs in the browser (three.js, no build step). Your real home, seen through the rear camera, is the battlefield. There is no virtual arena.

- **Solo:** drones fly around your room over the camera view. Turn your body to aim, shoot them and their orbs, raise your barrier, throw EMPs and buy upgrades between waves. Every 5th wave brings a boss.
- **Team battle:** Red vs Blue, up to 6 players per team. Hide around the house, find the other team through your camera and shoot them.

## Weapon

The Photon P9 pistol: 12-round magazine, about 1.5 s reload (automatic when empty), AIM zooms 2×.

Controls on phones: **FIRE**, **AIM**, **RELOAD**, hold **SHIELD**, and **EMP** in solo. On a computer: left click fire, right click aim, R reload, Shift shield, G EMP, Tab scoreboard.

The camera and motion aim need HTTPS, so play from the GitHub Pages site or the Render address.

## How team hits work

1. **Scan outfits in the lobby.** Tap **SCAN** next to a player and point a phone at them (whole body in view, 2–3 metres away) for about a second. Anyone can scan anyone. The scan keeps only a colour summary of their top and bottom, never a photo, and it's gone when the room closes.
2. **In the match** the phone finds people with TensorFlow.js (COCO-SSD) and compares their clothes to the scans, then marks each person **red** or **blue** with their name.
3. **Shoot an enemy** to take 25 health. At 0 they are knocked out for 5 seconds and your team scores **+3**. Shots at teammates are blocked.
4. First team to **30** wins.

Tips: wear clothes that look different from the other team's (two players in plain black can't be told apart, and the lobby warns you about look-alikes). Rescan anyone who changes clothes. Very dark rooms cause mistakes.

If an enemy was never scanned, any person the phone can't recognise counts as a body hit worth **+1**. Numbered QR tags (**Print all tags** / **Show my tag**) are an optional extra: a readable tag always identifies the player.

Play in a cleared space. Walk, don't run, and take care on stairs.

## Play multiplayer online

The multiplayer server runs on [Render](https://render.com) from `render.yaml` (free plan, HTTPS and WebSockets). Both the server's own address and the GitHub Pages site connect to it. On the free plan the server sleeps after about 15 idle minutes, and the first player to arrive waits up to a minute while it wakes. Rooms live in memory, so a restart clears them.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/srivachan/photon-siege)

If the service ends up at a different address, update `MP_SERVER` in `index.html`.

## Run the server yourself

The game server is Python 3, standard library only:

```bash
python3 server.py
```

It prints a link such as `http://192.168.x.x:8765`. Phones need HTTPS for the camera, so a plain LAN address only works for testing on a computer.
