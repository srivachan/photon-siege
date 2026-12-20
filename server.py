#!/usr/bin/env python3
"""Photon Siege multiplayer server.

Serves index.html and runs Red vs Blue camera battles over WebSocket on the same port.
Players fight in their real surroundings; each phone reports two kinds of hit:
  * body hit - a person was under the crosshair but no tag was readable: +1 for the team
  * tag hit  - the person's chest tag was read: that player loses health; a knockout is +3

Standard library only.  Run:  python3 server.py [port]
"""
import asyncio, base64, hashlib, json, os, random, socket, struct, sys, time

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get('PORT', 8765))
# public https address when hosted online (Render sets RENDER_EXTERNAL_URL automatically)
PUBLIC_URL = (os.environ.get('PUBLIC_URL') or os.environ.get('RENDER_EXTERNAL_URL') or '').rstrip('/')
ROOT = os.path.dirname(os.path.abspath(__file__))
GUID = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
TEAM_SIZE = 6                 # two teams, Red (0) and Blue (1)
MAX_PLAYERS = TEAM_SIZE * 2   # also the number of printable tags
TARGET = 30                   # first team to this many points wins
BODY_POINTS = 1
KO_POINTS = 3
BODY_COOLDOWN = 1.0           # seconds between body-hit points from one shooter
MAX_DAMAGE = 60               # most damage one tag hit may claim
RESPAWN = 5.0                 # seconds out after a knockout
SIG_LEN = 56     # outfit signature: 2 body regions x 28 colour bins
TICK = 1 / 10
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
        self.tag = 0       # number of the printed / displayed tag this player wears (1-12)
        self.sh = False    # barrier raised
        self.look = None   # outfit colour signature from the lobby scan (list of SIG_LEN floats)
        self.reset()

    def reset(self):
        self.hp = 100.0
        self.dead = False
        self.respawn = 0.0
        self.kos = 0
        self.hits = 0
        self.deaths = 0
        self.last_hurt = 0.0
        self.last_body = 0.0

    @property
    def score(self):
        return self.kos * KO_POINTS + self.hits * BODY_POINTS


class Room:
    def __init__(self, code):
        self.code = code
        self.players = {}
        self.host = None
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
    return [{'id': p.id, 'name': p.name, 'team': p.team, 'tag': p.tag, 'look': p.look} for p in room.players.values()]


def lobby_msg(room):
    return {'t': 'lobby', 'room': room.code, 'host': room.host, 'phase': room.phase, 'ip': IP, 'port': PORT,
            'url': PUBLIC_URL, 'team_size': TEAM_SIZE, 'target': TARGET, 'players': roster(room)}


def start_msg(room):
    return {'t': 'start', 'target': TARGET, 'ko': KO_POINTS, 'body': BODY_POINTS, 'players': roster(room)}


def team_counts(room, exclude=None):
    counts = [0, 0]
    for q in room.players.values():
        if q is not exclude:
            counts[q.team] += 1
    return counts


def revive(room, p):
    p.hp = 100.0
    p.dead = False
    bcast(room, {'t': 'spawn', 'id': p.id})


def start(room):
    room.phase = 'play'
    room.team_score = [0, 0]
    for p in room.players.values():
        p.reset()
    bcast(room, start_msg(room))
    for p in room.players.values():
        revive(room, p)


def board(room):
    rows = [{'id': p.id, 'name': p.name, 'team': p.team, 'tag': p.tag, 'score': p.score, 'kos': p.kos,
             'hits': p.hits, 'deaths': p.deaths} for p in room.players.values()]
    return sorted(rows, key=lambda r: (-r['score'], r['deaths']))


def end(room, winner):
    room.phase = 'end'
    room.end_at = time.time() + 12
    bcast(room, {'t': 'end', 'winner': winner, 'board': board(room), 'teams': room.team_score})


def add_points(room, team, pts):
    room.team_score[team] += pts
    if room.team_score[team] >= TARGET:
        end(room, team)


def on_player_hit(room, a, msg):
    """The shooter's camera identified an enemy under the crosshair, by their tag or by their outfit."""
    try:
        dmg = max(0.0, min(float(msg.get('d', 0)), MAX_DAMAGE))
        if 'tag' in msg:
            tag = int(msg.get('tag'))
            v = next((q for q in room.players.values() if q.tag == tag), None)
        else:
            v = room.players.get(int(msg.get('id')))
    except (TypeError, ValueError):
        return
    if not v or v is a or v.dead or v.team == a.team:
        return
    if v.sh:
        dmg *= 0.25
    v.hp -= dmg
    v.last_hurt = time.time()
    send(v, {'t': 'hurt', 'hp': v.hp, 'from': a.id, 'd': round(dmg, 1)})
    send(a, {'t': 'confirm', 'v': v.id, 'hp': max(0, round(v.hp))})
    if v.hp <= 0:
        v.dead = True
        v.deaths += 1
        v.respawn = time.time() + RESPAWN
        a.kos += 1
        bcast(room, {'t': 'ko', 'k': a.id, 'v': v.id, 'pts': KO_POINTS})
        add_points(room, a.team, KO_POINTS)


def on_body_hit(room, a):
    """A person was under the crosshair but no tag could be read: the hit scores for the team."""
    now = time.time()
    if now - a.last_body < BODY_COOLDOWN:
        return
    a.last_body = now
    a.hits += 1
    bcast(room, {'t': 'body', 'k': a.id, 'pts': BODY_POINTS})
    add_points(room, a.team, BODY_POINTS)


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
    counts = team_counts(r)
    p.team = 0 if counts[0] <= counts[1] else 1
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
        revive(r, p)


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
        p.sh = bool(msg.get('sh'))
    elif t in ('taghit', 'hit'):
        if r.phase == 'play' and not p.dead:
            on_player_hit(r, p, msg)
    elif t == 'look':
        try:
            target = r.players.get(int(msg.get('id')))
            sig = [round(min(1.0, max(0.0, float(x))), 3) for x in msg.get('sig')]
        except (TypeError, ValueError):
            return
        if target and len(sig) == SIG_LEN:
            target.look = sig
            bcast(r, lobby_msg(r))
    elif t == 'bodyhit':
        if r.phase == 'play' and not p.dead:
            on_body_hit(r, p)
    elif t == 'team' and r.phase == 'lobby':
        other = 1 - p.team
        if team_counts(r)[other] >= TEAM_SIZE:
            send(p, {'t': 'error', 'msg': '%s team is full (%d players max)' % (('Red', 'Blue')[other], TEAM_SIZE)})
            return
        p.team = other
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
    elif method in ('GET', 'HEAD') and route in ('/', '/index.html'):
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
                        revive(r, p)
                    elif not p.dead and p.hp < 100 and now - p.last_hurt > 5:
                        p.hp = min(100.0, p.hp + 6 * TICK)
                bcast(r, {'t': 'snap', 'ts': r.team_score, 'pl': [
                    [p.id, p.name, p.team, p.tag, 1 if p.sh else 0, round(p.hp), 1 if p.dead else 0,
                     p.score, p.kos, p.hits, p.deaths] for p in r.players.values()]})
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
