# Photon Siege

A first-person neon arena shooter that runs in the browser (three.js, no build step).

- **Solo:** hold off endless drone waves, shoot incoming orbs, raise your barrier, throw EMPs and buy upgrades between waves. Every 5th wave brings a boss.
- **Multiplayer:** Red vs Blue team battles, up to 6 players per team, over your local network.

## Play solo

Open the GitHub Pages site, or open `index.html` in any modern browser.

Controls: mouse to aim, left click to fire, right click / Shift for the barrier, Q or the mouse wheel to swap weapons, G for the EMP. On phones, use the on-screen buttons. Motion aim and the camera backdrop need HTTPS.

## Battlefields

- **Virtual arena:** a neon arena with cover. Move with WASD (or drag on the left side of a phone screen).
- **My surroundings (camera):** play in your real home. Each phone shows its rear camera, and every player wears a numbered QR tag on their chest (use **Print all tags** in the lobby, or **Show my tag** on a second screen). Aim the crosshair at an opponent's tag and fire. Tags read best within about 3 metres in good light; bigger prints read from farther away. Needs HTTPS (the GitHub Pages site or the Render address).

## Play multiplayer online

The multiplayer server runs on [Render](https://render.com) from `render.yaml` (free plan, HTTPS and WebSockets). Both the server's own address and the GitHub Pages site connect to it. On the free plan the server sleeps after about 15 idle minutes, and the first player to arrive waits up to a minute while it wakes. Rooms live in memory, so a restart clears them.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/srivachan/photon-siege)

If the service ends up at a different address, update `MP_SERVER` in `index.html`.

## Play multiplayer (same Wi-Fi)

Multiplayer needs the small game server (Python 3, standard library only):

```bash
python3 server.py
```

It prints a link such as `http://192.168.x.x:8765`. Everyone on the same network opens it, picks **Multiplayer**, and joins the same room code. The first team to 20 tags wins.

