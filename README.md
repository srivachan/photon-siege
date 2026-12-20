# Photon Siege

A camera shooter for phones that runs in the browser (three.js, no build step). Your real home, seen through the rear camera, is the battlefield. There is no virtual arena.

- **Solo:** drones fly around your room over the camera view. Turn your body to aim, shoot them and their orbs, raise your barrier, throw EMPs and buy upgrades between waves. Every 5th wave brings a boss.
- **Team battle:** Red vs Blue, up to 6 players per team. Hide around the house, find the other team through your camera and shoot them.

## Weapon

The Photon P9 pistol: 12-round magazine, about 1.5 s reload (automatic when empty), AIM zooms 2×.

Controls on phones: **FIRE**, **AIM**, **RELOAD**, hold **SHIELD**, and **EMP** in solo. On a computer: left click fire, right click aim, R reload, Shift shield, G EMP, Tab scoreboard.

The camera and motion aim need HTTPS, so play from the GitHub Pages site or the Render address.

## How team hits work

- Put the crosshair on a person and fire. The phone detects people with TensorFlow.js (COCO-SSD, loaded in the lobby). A body hit scores **+1** for your team, at most one per second per player.
- Each player can also wear a numbered QR tag on their chest (**Print all tags** in the lobby, or **Show my tag** on a second screen). When a tag is readable, the hit takes 25 health from that player; at 0 they are knocked out for 5 seconds and your team scores **+3**.
- A readable teammate's tag blocks the shot, so allies are protected. A person without a readable tag counts as an opponent.
- First team to **30** wins. Tags read best within about 3 metres in good light.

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
