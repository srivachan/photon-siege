# Photon Siege

A first-person neon arena shooter that runs in the browser (three.js, no build step).

- **Solo:** hold off endless drone waves, shoot incoming orbs, raise your barrier, throw EMPs and buy upgrades between waves. Every 5th wave brings a boss.
- **Multiplayer:** Red vs Blue team battles, up to 6 players per team, over your local network.

## Play solo

Open the GitHub Pages site, or open `index.html` in any modern browser.

Controls: mouse to aim, left click to fire, right click / Shift for the barrier, Q or the mouse wheel to swap weapons, G for the EMP. On phones, use the on-screen buttons. Motion aim and the camera backdrop need HTTPS.

## Play multiplayer (same Wi-Fi)

Multiplayer needs the small game server (Python 3, standard library only):

```bash
python3 server.py
```

It prints a link such as `http://192.168.x.x:8765`. Everyone on the same network opens it, picks **Multiplayer**, and joins the same room code. The first team to 20 tags wins.

GitHub Pages can't run the server, so multiplayer doesn't work on the Pages site.
