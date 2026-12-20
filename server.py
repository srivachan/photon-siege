#!/usr/bin/env python3
"""Photon Siege multiplayer server.

Serves index.html and runs multiplayer rooms over WebSocket on the same port.
Standard library only.  Run:  python3 server.py [port]
"""
import asyncio, base64, hashlib, json, os, random, socket, struct, sys, time

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get('PORT', 8765))
# public https address when hosted online (Render sets RENDER_EXTERNAL_URL automatically)
PUBLIC_URL = (os.environ.get('PUBLIC_URL') or os.environ.get('RENDER_EXTERNAL_URL') or '').rstrip('/')
ROOT = os.path.dirname(os.path.abspath(__file__))
GUID = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
TEAM_SIZE = 6                      # two teams, Red (0) and Blue (1)
MAX_PLAYERS = TEAM_SIZE * 2
LIMIT = {'team': 20}
TICK = 1 / 15
RESPAWN = {'arena': 3.0, 'real': 5.0}   # seconds; longer in the real world so players can move away
FIELDS = ('arena', 'real')            # virtual neon arena, or the players' real surroundings via camera
# spawn points (x, z) — kept clear of the cover blocks defined in index.html
SPAWNS = [(-17, -17), (17, 17), (-17, 17), (17, -17), (0, -17.5), (0, 17.5), (-17.5, 0), (17.5, 0),
          (-9, -17), (9, 17), (-17, 9), (17, -9)]
rooms = {}
next_id = 1


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


IP = lan_ip()


class Player:
    def __init__(self, pid, writer):
        self.id = pid
        self.w = writer
        self.name = 'Player'
        self.room = None
        self.team = 0
        self.tag = 0  # number of the printed/displayed tag this player wears (1-12)
        self.p = [0.0, 0.0, 0.0]
        self.yaw = 0.0
        self.pitch = 0.0
        self.sh = False
        self.reset()

    def reset(self):
        self.hp = 100.0
        self.dead = False
        self.respawn = 0.0
        self.score = 0
        self.deaths = 0
        self.last_hurt = 0.0


class Room:
    def __init__(self, code):
        self.code = code
        self.players = {}
        self.host = None
        self.mode = 'team'
        self.field = 'arena'
        self.phase = 'lobby'
        self.team_score = [0, 0]
        self.end_at = 0.0


def send(p, msg):
    data = json.dumps(msg, separators=(',', ':')).encode()
    n = len(data)
    if n < 126:
        hdr = bytes([0x81, n])
    elif n < 65536:
        hdr = bytes([0x81, 126]) + struct.pack('>H', n)
    else:
        hdr = bytes([0x81, 127]) + struct.pack('>Q', n)
    try:
        p.w.write(hdr + data)
    except Exception:
        pass


def bcast(room, msg, skip=None):
    for p in list(room.players.values()):
        if p is not skip:
            send(p, msg)


def roster(room):
    return [{'id': p.id, 'name': p.name, 'team': p.team, 'tag': p.tag} for p in room.players.values()]


def lobby_msg(room):
    return {'t': 'lobby', 'room': room.code, 'host': room.host, 'mode': room.mode, 'field': room.field, 'phase': room.phase,
            'ip': IP, 'port': PORT, 'url': PUBLIC_URL, 'max': MAX_PLAYERS, 'team_size': TEAM_SIZE, 'players': roster(room)}


def team_counts(room, exclude=None):
    counts = [0, 0]
    for q in room.players.values():
        if q is not exclude:
            counts[q.team] += 1
    return counts


def smaller_team(room, exclude=None):
    counts = team_counts(room, exclude)
    return 0 if counts[0] <= counts[1] else 1


def spawn(room, p):
    foes = [q for q in room.players.values()
            if q is not p and not q.dead and (room.mode == 'ffa' or q.team != p.team)]

    def safety(sp):
        d = [(sp[0] - q.p[0]) ** 2 + (sp[1] - q.p[2]) ** 2 for q in foes]
        return (min(d) if d else 0) + random.random() * 40

    sp = max(SPAWNS, key=safety)
    p.hp = 100.0
    p.dead = False
    p.p = [float(sp[0]), 0.0, float(sp[1])]
    bcast(room, {'t': 'spawn', 'id': p.id, 'p': p.p})


def start_msg(room):
    return {'t': 'start', 'mode': room.mode, 'field': room.field, 'limit': LIMIT[room.mode], 'players': roster(room)}


def start(room):
    room.phase = 'play'
    room.team_score = [0, 0]
    for p in room.players.values():
        p.reset()
    bcast(room, start_msg(room))
    for p in room.players.values():
        spawn(room, p)


def board(room):
    rows = [{'id': p.id, 'name': p.name, 'team': p.team, 'score': p.score, 'deaths': p.deaths}
            for p in room.players.values()]
    return sorted(rows, key=lambda r: (-r['score'], r['deaths']))


def end(room, winner):
    room.phase = 'end'
    room.end_at = time.time() + 10
    bcast(room, {'t': 'end', 'winner': winner, 'mode': room.mode, 'board': board(room), 'teams': room.team_score})


def vec3(v):
    try:
        return [round(float(x), 2) for x in v[:3]]
    except Exception:
        return [0.0, 0.0, 0.0]


def on_hit(room, a, msg):
    if room.phase != 'play' or a.dead:
        return
    if msg.get('tag') is not None:  # real-world hit: resolve the tag the camera read
        v = next((q for q in room.players.values() if q.tag and q.tag == msg.get('tag')), None)
    else:
        v = room.players.get(msg.get('v'))
    if not v or v is a or v.dead:
        return
    if room.mode == 'team' and v.team == a.team:
        return
    try:
        dmg = max(0.0, min(float(msg.get('d', 0)), 160.0))
    except Exception:
        return
    if v.sh:
        dmg *= 0.25
    v.hp -= dmg
    v.last_hurt = time.time()
    send(v, {'t': 'hurt', 'hp': v.hp, 'from': a.id, 'd': dmg})
    if v.hp <= 0:
        v.dead = True
        v.deaths += 1
        v.respawn = time.time() + RESPAWN[room.field]
        a.score += 1
        if room.mode == 'team':
            room.team_score[a.team] += 1
        bcast(room, {'t': 'kill', 'k': a.id, 'v': v.id})
        lim = LIMIT[room.mode]
        if room.mode == 'ffa' and a.score >= lim:
            end(room, a.id)
        elif room.mode == 'team' and room.team_score[a.team] >= lim:
            end(room, a.team)


def join(p, msg):
    p.name = str(msg.get('name') or 'Player').strip()[:14] or 'Player'
    code = str(msg.get('room') or '').strip().upper()[:6]
    if code and code not in rooms:
        send(p, {'t': 'error', 'msg': 'Room %s not found' % code})
        return
    if not code:
        while True:
            code = ''.join(random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(4))
            if code not in rooms:
                break
        rooms[code] = Room(code)
    r = rooms[code]
    if len(r.players) >= MAX_PLAYERS:
        send(p, {'t': 'error', 'msg': 'Room %s is full: both teams have %d players' % (code, TEAM_SIZE)})
        return
    p.reset()
    p.team = smaller_team(r)
    used = {q.tag for q in r.players.values()}
    p.tag = next(n for n in range(1, MAX_PLAYERS + 1) if n not in used)
    r.players[p.id] = p
    p.room = r
    if r.host is None:
        r.host = p.id
    send(p, {'t': 'welcome', 'id': p.id})
    bcast(r, lobby_msg(r))
    if r.phase == 'play':  # late join drops straight into the match
        bcast(r, start_msg(r))
        spawn(r, p)


def leave(p):
    r = p.room
    if not r:
        return
    r.players.pop(p.id, None)
    p.room = None
    if not r.players:
        rooms.pop(r.code, None)
        return
    if r.host == p.id:
        r.host = next(iter(r.players))
    bcast(r, {'t': 'left', 'id': p.id})
    bcast(r, lobby_msg(r))
    if r.phase == 'play':
        counts = team_counts(r)
        if 0 in counts:  # a team emptied out: the other team wins
            end(r, 0 if counts[0] else 1)


def on_msg(p, msg):
    t = msg.get('t')
    r = p.room
    if t == 'join':
        if not r:
            join(p, msg)
        return
    if not r:
        return
    if t == 's':
        p.p = vec3(msg.get('p') or [0, 0, 0])
        p.yaw = float(msg.get('y') or 0)
        p.pitch = float(msg.get('x') or 0)
        p.sh = bool(msg.get('sh'))
    elif t == 'shot':
        bcast(r, {'t': 'shot', 'id': p.id, 'a': vec3(msg.get('a') or []), 'b': vec3(msg.get('b') or []),
                  'w': 1 if msg.get('w') else 0}, skip=p)
    elif t == 'hit':
        on_hit(r, p, msg)
    elif t == 'emp':
        bcast(r, {'t': 'emp', 'p': vec3(msg.get('p') or [])}, skip=p)
    elif t == 'team' and r.phase == 'lobby':
        other = 1 - p.team
        if team_counts(r)[other] >= TEAM_SIZE:
            send(p, {'t': 'error', 'msg': '%s team is full (%d players max)' % (('Red', 'Blue')[other], TEAM_SIZE)})
            return
        p.team = other
        bcast(r, lobby_msg(r))
    elif t == 'field' and p.id == r.host and r.phase == 'lobby' and msg.get('field') in FIELDS:
        r.field = msg['field']
        bcast(r, lobby_msg(r))
    elif t == 'tag' and r.phase == 'lobby':
        try:
            n = int(msg.get('tag'))
        except (TypeError, ValueError):
            return
        if not 1 <= n <= MAX_PLAYERS:
            return
        if any(q.tag == n for q in r.players.values() if q is not p):
            send(p, {'t': 'error', 'msg': 'Tag %d is already taken' % n})
            return
        p.tag = n
        bcast(r, lobby_msg(r))
    elif t == 'start' and p.id == r.host and r.phase == 'lobby' and 0 not in team_counts(r):
        start(r)
    elif t == 'leave':
        leave(p)


async def recv(reader):
    h = await reader.readexactly(2)
    op = h[0] & 0x0F
    n = h[1] & 0x7F
    if n == 126:
        n = struct.unpack('>H', await reader.readexactly(2))[0]
    elif n == 127:
        n = struct.unpack('>Q', await reader.readexactly(8))[0]
    if n > 65536:
        raise ConnectionError('frame too large')
    mask = await reader.readexactly(4) if h[1] & 0x80 else b''
    data = await reader.readexactly(n)
    if mask:
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    return op, data


async def ws_loop(reader, writer):
    global next_id
    p = Player(next_id, writer)
    next_id += 1
    try:
        while True:
            op, data = await recv(reader)
            if op == 8:
                break
            if op == 9:
                writer.write(bytes([0x8A, len(data)]) + data)
            elif op == 1:
                try:
                    msg = json.loads(data)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    try:
                        on_msg(p, msg)
                    except Exception as e:
                        print('message error:', e)
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError, OSError):
        pass
    finally:
        leave(p)
        writer.close()


async def handle(reader, writer):
    try:
        head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 10)
        lines = head.decode('latin1').split('\r\n')
        method, path, _ = lines[0].split(' ', 2)
        hdrs = {}
        for line in lines[1:]:
            if ':' in line:
                k, v = line.split(':', 1)
                hdrs[k.strip().lower()] = v.strip()
    except Exception:
        writer.close()
        return
    if hdrs.get('upgrade', '').lower() == 'websocket' and path.startswith('/ws'):
        key = hdrs.get('sec-websocket-key', '').encode()
        acc = base64.b64encode(hashlib.sha1(key + GUID).digest()).decode()
        writer.write(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                      'Sec-WebSocket-Accept: %s\r\n\r\n' % acc).encode())
        await ws_loop(reader, writer)
        return
    route = path.split('?')[0]
    if route == '/health':  # lets the GitHub Pages copy of the game wake a sleeping server
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\n'
                     b'Access-Control-Allow-Origin: *\r\nCache-Control: no-store\r\nConnection: close\r\n\r\nok')
        try:
            await writer.drain()
        finally:
            writer.close()
        return
    if method in ('GET', 'HEAD') and route in ('/', '/index.html'):
        with open(os.path.join(ROOT, 'index.html'), 'rb') as f:
            body = f.read()
        writer.write(('HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\n'
                      'Cache-Control: no-store\r\nConnection: close\r\n\r\n' % len(body)).encode())
        if method == 'GET':
            writer.write(body)
    else:
        writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
    try:
        await writer.drain()
    finally:
        writer.close()


async def ticker():
    while True:
        await asyncio.sleep(TICK)
        now = time.time()
        for r in list(rooms.values()):
            if r.phase == 'play':
                for p in r.players.values():
                    if p.dead and now >= p.respawn:
                        spawn(r, p)
                    elif not p.dead and p.hp < 100 and now - p.last_hurt > 4:
                        p.hp = min(100.0, p.hp + 8 * TICK)
                bcast(r, {'t': 'snap', 'ts': r.team_score, 'pl': [
                    [p.id, p.name, p.team, p.p[0], p.p[1], p.p[2], round(p.yaw, 3), round(p.pitch, 3),
                     1 if p.sh else 0, round(p.hp), 1 if p.dead else 0, p.score, p.deaths]
                    for p in r.players.values()]})
            elif r.phase == 'end' and now >= r.end_at:
                r.phase = 'lobby'
                bcast(r, lobby_msg(r))


async def main():
    server = await asyncio.start_server(handle, '0.0.0.0', PORT)
    asyncio.ensure_future(ticker())
    print('Photon Siege server running')
    print('  this computer:  http://localhost:%d' % PORT)
    print('  same Wi-Fi:     http://%s:%d' % (IP, PORT))
    if PUBLIC_URL:
        print('  online:         %s' % PUBLIC_URL)
    sys.stdout.flush()
    async with server:
        await server.serve_forever()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
