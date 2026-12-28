"""Owner-authorized Web Push with durable event claims and explicit receipts.

The HTTP transport accepting a message is not evidence of device display.
Subscription endpoints never appear in API responses or logs.
"""
from __future__ import annotations
import base64
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import unicodedata
import uuid
from urllib.parse import urlsplit
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def decode(value, size):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}', value):
        raise ValueError('invalid_push_key')
    raw = base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
    if len(raw) != size: raise ValueError('invalid_push_key')
    return raw


def subscription(value):
    if not isinstance(value, dict) or set(value) - {'endpoint', 'keys', 'expirationTime'}:
        raise ValueError('invalid_subscription')
    endpoint = value.get('endpoint')
    if not isinstance(endpoint, str) or not 20 <= len(endpoint) <= 2048:
        raise ValueError('invalid_push_endpoint')
    parsed = urlsplit(endpoint)
    host = parsed.hostname or ''
    allowed = (host == 'web.push.apple.com' or bool(re.fullmatch(r'[a-z0-9-]+\.push\.apple\.com', host))
               or host in {'fcm.googleapis.com', 'updates.push.services.mozilla.com'})
    if (parsed.scheme != 'https' or not allowed or parsed.port not in (None, 443)
            or parsed.username or parsed.password or parsed.fragment or parsed.query
            or not parsed.path.startswith('/') or len(parsed.path) < 2):
        raise ValueError('unsupported_push_service')
    keys = value.get('keys')
    if not isinstance(keys, dict) or set(keys) != {'p256dh', 'auth'}: raise ValueError('invalid_push_key')
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), decode(keys['p256dh'], 65))
    decode(keys['auth'], 16)
    return {'endpoint': endpoint, 'keys': keys}


def configuration(env):
    private = env.get('ARGUS_WEB_PUSH_PRIVATE_KEY', '')
    subject = env.get('ARGUS_WEB_PUSH_CONTACT', '')
    if not private or not subject: return {'configured': False}
    try:
        raw = decode(private, 32)
        key = ec.derive_private_key(int.from_bytes(raw, 'big'), ec.SECP256R1())
        if not (re.fullmatch(r'mailto:[^\s@]+@[^\s@]+', subject) or
                (urlsplit(subject).scheme == 'https' and urlsplit(subject).hostname and not urlsplit(subject).path and not urlsplit(subject).query and not urlsplit(subject).fragment and not urlsplit(subject).username and not urlsplit(subject).port)):
            raise ValueError('invalid_contact')
        public = base64.urlsafe_b64encode(key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)).decode().rstrip('=')
        return {'configured': True, 'publicKey': public, 'privateKey': private, 'contact': subject}
    except Exception: return {'configured': False}


# 2026-11-15 owner 「警報を通知で」: security alerts reach every enabled device,
# whatever the news/SQ/watchlist switches say, at most once per type an hour.
SECURITY_INTERVAL_SECONDS = 3600
# A device whose registration expired is reported to the others for three days.
EXPIRY_NOTICE_SECONDS = 3 * 86400
SECURITY_ALERT_LABELS = {
    'admin_token_mismatch': '違う鍵で管理の操作が試されました',
    'bridge_signature_rejected': '橋(AWS)からの署名が合わない送信を拒みました',
}


def security_proposals(alerts, now):
    """Notices for recorded security alerts (no address or key in the text)."""
    out = []
    for alert in alerts or ():
        kind, at = alert.get('type'), alert.get('at')
        if (kind not in SECURITY_ALERT_LABELS or isinstance(at, bool)
                or not isinstance(at, (int, float)) or not 0 <= now - at < SECURITY_INTERVAL_SECONDS):
            continue
        local = datetime.fromtimestamp(at, _JST)
        when = f'{local.month}/{local.day} {local:%H:%M}'
        country = str(alert.get('country') or '')
        body = (f'{when}(日本時間)に拒みました。'
                + (f'接続元の国: {country}。' if re.fullmatch(r'[A-Z]{2}', country) else '')
                + '同じ種類は1時間に1回まで知らせます。')
        out.append({'key': f'security:{kind}:{int(at)}', 'kind': 'security',
                    'title': 'ARGUS 警報｜' + SECURITY_ALERT_LABELS[kind], 'body': body,
                    'hash': '#settings', 'due': at, 'expires': at + SECURITY_INTERVAL_SECONDS})
    return out


# 2026-11-21 (owner, 起こし直す・見張りも足す): from 11/14 to 11/20 the bridge's
# heartbeat kept arriving while no US price did, and nobody noticed for six
# days. When that state lasts 30 minutes into the regular session, every
# enabled device is told once a day (the key holds the Japanese date).
US_PRICE_STALL_SECONDS = 1800


def us_price_stall_proposals(note, now):
    """One notice a day while no US price arrives (2026-12-02: with or without
    the bridge's heartbeat; the body says which)."""
    if not isinstance(note, dict):
        return []
    at = note.get('at')
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not 0 <= now - at < SECURITY_INTERVAL_SECONDS:
        return []
    local = datetime.fromtimestamp(at, _JST)
    when = f'{local.month}/{local.day} {local:%H:%M}'
    if note.get('heartbeat', True):
        body = (f'{when}(日本時間)の時点で、橋の心拍は届いていますが、米国株の値段が'
                '30分以上届いていません。OpenD のログインと橋の様子を確かめてください。'
                '1日に1回まで知らせます。')
    else:
        beat = note.get('lastHeartbeatAt')
        if isinstance(beat, (int, float)) and not isinstance(beat, bool) and beat > 0:
            last = datetime.fromtimestamp(beat, _JST)
            since = f'橋の心拍も {last.month}/{last.day} {last:%H:%M} から届いていません。'
        else:
            since = '橋の心拍も届いていません。'
        body = (f'{when}(日本時間)の時点で、米国株の値段が30分以上届いていません。{since}'
                'Mac mini の OpenD が動いているかと、橋の様子を確かめてください。'
                '1日に1回まで知らせます。')
    return [{'key': f'bridge-us-prices:{local:%Y-%m-%d}', 'kind': 'security',
             'title': 'ARGUS 警報｜米国株の値段が届いていません', 'body': body,
             'hash': '#settings', 'due': at, 'expires': at + SECURITY_INTERVAL_SECONDS}]


# 2026-12-28 (owner, 係数の見張り): a Nikkei factor change that was never entered
# left the contributions without numbers for three months. The watch
# (jp_index_factor_watch) tells every enabled device once, in the daytime, and
# again every seven days until the change is entered.
NIKKEI_FACTOR_HOURS = range(8, 21)
NIKKEI_FACTOR_REPEAT_DAYS = 7


def nikkei_factor_proposals(note, now, names=None):
    """At most one notice for the changes the watch found; [] outside 8:00-20:59 JST."""
    if not isinstance(note, dict):
        return []
    local = datetime.fromtimestamp(now, _JST)
    try:
        since = datetime.strptime(str(note.get('since')), '%Y-%m-%d').date()
    except ValueError:
        return []
    age = (local.date() - since).days
    if local.hour not in NIKKEI_FACTOR_HOURS or age < 0:
        return []
    codes = sorted({code for row in note.get('changes') or () for code in row.get('splitCodes') or ()}
                   | set(note.get('membersWithoutFactor') or ()))
    labels = [' '.join(filter(None, (code, str((names or {}).get(code) or '')[:20]))) for code in codes[:3]]
    if labels:
        what = '、'.join(labels) + (f' ほか{len(codes) - 3}銘柄' if len(codes) > 3 else '') + 'の変更が、まだ入っていません。'
    elif note.get('changes'):
        what = '日経平均の計算が合わなくなりました。銘柄の入れ替えか係数の変更が、まだ入っていません。'
    else:
        what = f'株価が2日続けて無い銘柄が{int(note.get("membersWithoutPrice") or 0)}つあります。銘柄の入れ替えかもしれません。'
    body = (f'{since.month}/{since.day}から: {what}'
            '「日経平均を動かした銘柄」とPERの推計がずれます。'
            'Claudeのチャットで「日経の係数を足して」と伝えてください。')
    return [{'key': f'nikkei-factor:{since}:{age // NIKKEI_FACTOR_REPEAT_DAYS}', 'kind': 'security',
             'title': 'ARGUS 警報｜日経平均の係数の足し忘れ', 'body': body,
             'hash': '#settings', 'due': now, 'expires': now + SECURITY_INTERVAL_SECONDS}]


def _per_kind(events, limit=20):
    """Up to `limit` events of each kind, so a burst of news never pushes a stock move out (2026-10-23)."""
    seen = {}
    out = []
    for event in events:
        kind = event.get('kind')
        if seen.get(kind, 0) < limit:
            seen[kind] = seen.get(kind, 0) + 1
            out.append(event)
    return out


class NoRedirectSession:
    """pywebpush transport: fixed validated service, no redirect or proxy route."""
    def post(self, *args, **kwargs):
        import requests
        kwargs['allow_redirects'] = False
        kwargs['timeout'] = 12
        with requests.Session() as session:
            session.trust_env = False
            return session.post(*args, **kwargs)


def deliver(sub, payload, config, ttl):
    from pywebpush import webpush
    return webpush(subscription_info=subscription(sub), data=json.dumps(payload, ensure_ascii=False),
                   vapid_private_key=config['privateKey'], vapid_claims={'sub': config['contact']},
                   ttl=ttl, timeout=12, requests_session=NoRedirectSession(),
                   headers={'Urgency': 'normal', 'Topic': payload['deliveryId'].replace('-', '')}).status_code


class PushService:
    def __init__(self, *, path, config, now, sender=deliver):
        self.path, self.config, self.now, self.sender = path, config, now, sender
        self.lock = threading.Lock()

    @contextmanager
    def db(self):
        path = self.path()
        if not path: raise ValueError('push_storage_unavailable')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600); os.close(fd); os.chmod(path, 0o600)
        conn = sqlite3.connect(path, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA synchronous=FULL')
            conn.executescript('''CREATE TABLE IF NOT EXISTS subscriptions (
              id TEXT PRIMARY KEY, body TEXT NOT NULL, created REAL NOT NULL,
              enabled INTEGER NOT NULL, sq INTEGER NOT NULL, news INTEGER NOT NULL,
              owner_changes INTEGER NOT NULL DEFAULT 0);
              CREATE TABLE IF NOT EXISTS deliveries (
              id TEXT PRIMARY KEY, subscription_id TEXT NOT NULL, event_key TEXT NOT NULL,
              payload TEXT NOT NULL, due REAL NOT NULL, expires REAL NOT NULL,
              status TEXT NOT NULL, attempted REAL, display_at TEXT, opened_at TEXT,
              UNIQUE(subscription_id,event_key));''')
            columns = {row['name'] for row in conn.execute(
                'PRAGMA table_info(subscriptions)').fetchall()}
            if 'owner_changes' not in columns:
                conn.execute('ALTER TABLE subscriptions ADD COLUMN owner_changes INTEGER NOT NULL DEFAULT 0')
            yield conn
            conn.commit()
        finally: conn.close()

    def handle(self, body):
        allowed = {'action','ownerToken','operation','subscription','subscriptionId','sq','news','ownerChanges','receipts'}
        if set(body) - allowed: raise ValueError('invalid_push_request')
        operation = body.get('operation')
        config = self.config()
        if operation == 'configuration':
            return {'configured': config['configured'], 'publicKey': config.get('publicKey'),
                    'remoteRecoveryVerified': False}
        if operation not in {'subscribe','status','disable','test','receipts'}:
            raise ValueError('invalid_push_operation')
        now = self.now()
        if operation == 'subscribe':
            if not config['configured']: raise ValueError('push_not_configured')
            sub = subscription(body.get('subscription'))
            if (not isinstance(body.get('sq'), bool) or not isinstance(body.get('news'), bool)
                    or ('ownerChanges' in body and not isinstance(body.get('ownerChanges'), bool))):
                raise ValueError('invalid_push_preferences')
            owner_changes = bool(body.get('ownerChanges', False))
            identity = hashlib.sha256(sub['endpoint'].encode()).hexdigest()
            with self.db() as db:
                db.execute('BEGIN IMMEDIATE')
                if not db.execute('SELECT 1 FROM subscriptions WHERE id=?', (identity,)).fetchone() and db.execute(
                    'SELECT count(*) FROM subscriptions WHERE enabled=1').fetchone()[0] >= 10:
                    raise ValueError('push_device_limit')
                db.execute('INSERT INTO subscriptions(id,body,created,enabled,sq,news,owner_changes) VALUES(?,?,?,1,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body, enabled=1,sq=excluded.sq,news=excluded.news,owner_changes=excluded.owner_changes,created=CASE WHEN subscriptions.enabled=0 OR (subscriptions.news=0 AND excluded.news=1) OR (subscriptions.owner_changes=0 AND excluded.owner_changes=1) THEN excluded.created ELSE subscriptions.created END',
                           (identity, json.dumps(sub), now, int(body['sq']), int(body['news']), int(owner_changes)))
                db.execute("UPDATE deliveries SET status='CANCELLED' WHERE subscription_id=? AND status='QUEUED' AND ((?=0 AND event_key LIKE 'news:%') OR (?=0 AND event_key LIKE 'jp-monthly-sq-%') OR (?=0 AND event_key LIKE 'owner-change:%'))",(identity,int(body['news']),int(body['sq']),int(owner_changes)))
            return self.status(identity)
        identity = body.get('subscriptionId')
        if not isinstance(identity, str) or not re.fullmatch('[a-f0-9]{64}', identity):
            raise ValueError('invalid_push_identity')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            found = db.execute('SELECT * FROM subscriptions WHERE id=?', (identity,)).fetchone()
            if not found: raise ValueError('push_subscription_missing')
            if operation == 'disable':
                db.execute('UPDATE subscriptions SET enabled=0 WHERE id=?', (identity,))
                db.execute("UPDATE deliveries SET status='CANCELLED' WHERE subscription_id=? AND status='QUEUED'", (identity,))
            elif operation == 'test':
                if not found['enabled']: raise ValueError('push_subscription_disabled')
                recent = db.execute("SELECT 1 FROM deliveries WHERE subscription_id=? AND event_key LIKE 'test:%' AND due>?", (identity, now-60)).fetchone()
                if recent: raise ValueError('push_test_cooldown')
                self.enqueue(db, identity, {'key':'test:'+str(uuid.uuid4()), 'title':'ARGUSの通知確認',
                    'body':'通知が届いたらタップして、Settingsで受信状況を確認してください。',
                    'hash':'#settings', 'due':now+60, 'expires':now+660}, now)
            elif operation == 'receipts':
                receipts = body.get('receipts')
                if not isinstance(receipts, list) or len(receipts)>50: raise ValueError('invalid_push_receipts')
                for receipt in receipts:
                    if not isinstance(receipt, dict) or set(receipt) != {'deliveryId','displayedAt','openedAt'}:
                        raise ValueError('invalid_push_receipts')
                    times = []
                    for field in ('displayedAt','openedAt'):
                        value = receipt[field]
                        if value is not None:
                            if not isinstance(value,str) or len(value)>40: raise ValueError('invalid_push_receipts')
                            stamp = datetime.fromisoformat(value.replace('Z','+00:00'))
                            if stamp.tzinfo is None or stamp.timestamp()>now+300: raise ValueError('invalid_push_receipts')
                        times.append(value)
                    # Client-reported display/open, never promoted to physical acceptance.
                    db.execute('UPDATE deliveries SET display_at=coalesce(display_at,?),opened_at=coalesce(opened_at,?) WHERE id=? AND subscription_id=? AND attempted IS NOT NULL',
                               (*times, receipt['deliveryId'], identity))
        return self.status(identity)

    def status(self, identity):
        with self.db() as db:
            row = db.execute('SELECT enabled,sq,news,owner_changes FROM subscriptions WHERE id=?', (identity,)).fetchone()
            records = [dict(r) for r in db.execute('SELECT id,event_key,status,attempted,display_at,opened_at FROM deliveries WHERE subscription_id=? ORDER BY due DESC LIMIT 20', (identity,))]
        return {'subscriptionId': identity, 'enabled': bool(row['enabled']), 'sq': bool(row['sq']),
                'news': bool(row['news']), 'ownerChanges': bool(row['owner_changes']),
                'deliveries': records, 'remoteRecoveryVerified': False}

    def enqueue(self, db, identity, event, now):
        if not event['due'] <= event['expires'] or event['expires'] <= now: return
        context = event.get('newsContext')
        prefix = ''
        if context:
            # Keep old claims and ambiguous sends authoritative after upgrades.
            # Only a severity rise or a measured confirmation is a new notice.
            prior = db.execute(
                "SELECT id,event_key,payload,status,attempted FROM deliveries WHERE subscription_id=? "
                "AND event_key LIKE 'news:%' AND due>=? ORDER BY due DESC LIMIT 500",
                (identity, now-86400)).fetchall()
            for row in prior:
                old = json.loads(row['payload']).get('newsContext')
                same_event = (old or {}).get('eventId') == context['eventId']
                legacy = 'news:'+context['eventId']+':'
                if not old and row['event_key'].startswith(legacy):
                    old = {'severity': row['event_key'][len(legacy):].split(':')[0]}
                    same_event = True
                same_content = (context.get('contentId') and old
                                and context['contentId'] == old.get('contentId'))
                if not same_event and not same_content:
                    continue
                ranks = {'HIGH': 1, 'CRITICAL': 2}
                increased = ranks.get(context['severity'], 0) > ranks.get(old.get('severity'), 0)
                confirmed = (context['confirmed'] and old.get('confirmed') is False
                             and context.get('measuredUpdate'))
                if not increased and not confirmed:
                    if (same_event and row['status'] == 'QUEUED' and row['attempted'] is None
                            and not json.loads(row['payload']).get('newsContext')
                            and row['event_key'] == event['key']):
                        # Improve only an unsent old generic notice. Keep its
                        # identity, original due/expiry and claim history.
                        queued = json.loads(row['payload'])
                        queued.update(title=event['title'][:100], body=event['body'][:220],
                                      newsContext=context)
                        db.execute('UPDATE deliveries SET payload=? WHERE id=?',
                                   (json.dumps(queued, ensure_ascii=False), row['id']))
                    return
                prefix = '重要度上昇｜' if increased else '市場反応を確認｜'
        delivery_id = str(uuid.uuid4())
        payload = {'schemaVersion':'argus-web-push-v1','deliveryId':delivery_id,
                   'title':(prefix+event['title'])[:100],'body':event['body'][:220],'hash':event['hash'],
                   'expiresAt':datetime.fromtimestamp(event['expires'],timezone.utc).isoformat()}
        if context:
            payload['newsContext'] = context
        db.execute('INSERT OR IGNORE INTO deliveries(id,subscription_id,event_key,payload,due,expires,status) VALUES(?,?,?,?,?,?,?)',
                   (delivery_id, identity, event['key'], json.dumps(payload,ensure_ascii=False), event['due'], event['expires'], 'QUEUED'))

    def expiry_notice(self, db, expired_id, now):
        """2026-11-18 owner 「やはり作る」: the owner's iPhone registration
        expired on 10/8 and nothing said so for six weeks. Every device still
        enabled is told once, whatever its switches say (like an alert)."""
        local = datetime.fromtimestamp(now, _JST)
        notice = {'key': 'subscription-expired:' + expired_id[:16],
                  'title': 'ARGUS 通知｜端末の通知の登録が切れました',
                  'body': (f'{local.month}/{local.day} {local:%H:%M}(日本時間)に、1台の端末で通知の登録が切れました。'
                           'その端末の ARGUS で Settings の「アプリを閉じたときの通知」から「通知を有効にする」を押すと戻ります。'),
                  'hash': '#settings', 'due': now, 'expires': now + EXPIRY_NOTICE_SECONDS}
        for other in db.execute('SELECT id FROM subscriptions WHERE enabled=1 AND id<>?', (expired_id,)).fetchall():
            self.enqueue(db, other['id'], notice, now)

    def tick(self, events):
        if not self.lock.acquire(blocking=False): return
        try:
            config = self.config()
            if not config['configured'] or not self.path(): return
            now = self.now()
            with self.db() as db:
                for sub in db.execute('SELECT * FROM subscriptions WHERE enabled=1').fetchall():
                    for event in _per_kind(events):
                        column = {'sq':'sq','news':'news','owner_changes':'owner_changes'}.get(event['kind'])
                        # A security alert has no switch: every enabled device receives it.
                        if event['kind'] != 'security' and (not column or not sub[column]): continue
                        if event['kind']=='news' and event['due']<sub['created']: continue
                        self.enqueue(db,sub['id'],event,now)
                db.execute("UPDATE deliveries SET status='EXPIRED' WHERE status='QUEUED' AND expires<=?", (now,))
                # A process interrupted after claiming cannot prove non-delivery.
                db.execute("UPDATE deliveries SET status='DELIVERY_UNKNOWN' WHERE status='SENDING' AND attempted<?", (now-120,))
            for _ in range(4):
                with self.db() as db:
                    db.execute('BEGIN IMMEDIATE')
                    row = db.execute("SELECT d.*,s.body FROM deliveries d JOIN subscriptions s ON s.id=d.subscription_id WHERE s.enabled=1 AND d.status='QUEUED' AND d.due<=? AND d.expires>? ORDER BY d.due LIMIT 1", (now,now)).fetchone()
                    if not row: break
                    db.execute("UPDATE deliveries SET status='SENDING',attempted=? WHERE id=?", (now,row['id']))
                try:
                    code = self.sender(json.loads(row['body']),json.loads(row['payload']),config,max(1,int(row['expires']-self.now())))
                    status = 'SERVICE_ACCEPTED' if 200<=code<300 else 'SUBSCRIPTION_EXPIRED' if code in (404,410) else 'SERVICE_REJECTED'
                except Exception as exc:
                    response = getattr(exc,'response',None)
                    code = getattr(response,'status_code',None)
                    status = 'SUBSCRIPTION_EXPIRED' if code in (404,410) else 'SERVICE_REJECTED' if code else 'DELIVERY_UNKNOWN'
                with self.db() as db:
                    db.execute('UPDATE deliveries SET status=? WHERE id=?',(status,row['id']))
                    if status=='SUBSCRIPTION_EXPIRED':
                        db.execute('UPDATE subscriptions SET enabled=0 WHERE id=?',(row['subscription_id'],))
                        self.expiry_notice(db,row['subscription_id'],now)
        finally: self.lock.release()


# Registered-symbol price moves (2026-10-23 owner decision: moved here from ntfy).
# The hash is the existing asset deep link (#asset/<SYMBOL>); push-worker.js
# accepts exactly the same symbol shape.
ASSET_SYMBOL = re.compile(r'[A-Z0-9]{1,10}(?:[.-][A-Z0-9]{1,5})?')
_MOVE_WORDS = {'PRICE_SPIKE': '急騰', 'PRICE_CRASH': '急落',
               'LIMIT_UP': 'ストップ高', 'LIMIT_DOWN': 'ストップ安',
               'LIMIT_UP_PROXIMITY': 'ストップ高に接近', 'LIMIT_DOWN_PROXIMITY': 'ストップ安に接近'}
_SIGNED_MOVE_TYPES = {'MARKET_MOVER', 'CRYPTO_SHOCK', 'MOMENTUM_ACCELERATION'}
_PERCENT_MOVE_TYPES = {'PRICE_SPIKE', 'PRICE_CRASH', 'MARKET_MOVER', 'CRYPTO_SHOCK'}
_JST = timezone(timedelta(hours=9))


def _move_word(item):
    """急騰/急落 etc. for price-move events; None for volume/flow-only events."""
    kind = item.get('eventType')
    if kind in _MOVE_WORDS:
        return _MOVE_WORDS[kind]
    if kind in _SIGNED_MOVE_TYPES:
        reason = str(item.get('reasonJa') or '')
        if '急騰' in reason or '上昇' in reason:
            return '急騰'
        if '急落' in reason or '下落' in reason:
            return '急落'
    return None


def _move_pct(item):
    incident = item.get('downsideIncident')
    pct = incident.get('changePct') if isinstance(incident, dict) else None
    if isinstance(pct, (int, float)) and not isinstance(pct, bool) and math.isfinite(pct):
        return f'{pct:+.1f}%'
    if item.get('eventType') in _PERCENT_MOVE_TYPES:
        found = re.search(r'([+-]\d{1,4}(?:\.\d+)?)%', str(item.get('reasonJa') or ''))
        if found:
            return f'{float(found.group(1)):+.1f}%'
    return ''


def _subject(item, symbol):
    """JP: code + company name (long names shortened). Others: the symbol."""
    name = str(item.get('nameJa') or '').strip()
    if item.get('market') == 'JP' and name and name.upper() != symbol:
        return f'{symbol} {name if len(name) <= 10 else name[:9] + "…"}'
    return symbol


# 2026-10-25 (owner): a bull and a bear fund on the same index move together
# in opposite directions, so both were notified for one market move. One
# notice per pair, index direction, day and severity; the bull side first.
INVERSE_PAIRS = {
    'NIKKEI_2X': (frozenset({'1570', '1579', '1458'}), frozenset({'1357', '1360', '1459'})),
    'SOX_3X': (frozenset({'SOXL'}), frozenset({'SOXS'})),
    'NASDAQ100_3X': (frozenset({'TQQQ'}), frozenset({'SQQQ'})),
    'SP500_3X': (frozenset({'SPXL', 'UPRO'}), frozenset({'SPXS', 'SPXU'})),
}
_UP_MOVES = frozenset({'急騰', 'ストップ高', 'ストップ高に接近'})


def _inverse_pair(symbol):
    """(pair name, True for the bull side) or (None, None)."""
    for name, (bulls, bears) in INVERSE_PAIRS.items():
        if symbol in bulls:
            return name, True
        if symbol in bears:
            return name, False
    return None, None


def _move_time(item):
    try:
        stamp = datetime.fromisoformat(str(item.get('observedAt')).replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            raise ValueError
    except Exception:
        return '銘柄の画面で値動きを確認してください。'
    return stamp.astimezone(_JST).strftime('%H:%M') + '時点の値動きです。'


def _news_text(value, limit):
    if not isinstance(value, str):
        return ''
    text = unicodedata.normalize('NFKC', value)
    text = re.sub(r'https?://\S+|<[^>]*>', '', text)
    text = ''.join(' ' if unicodedata.category(c) == 'Cc' else c
                   for c in text if unicodedata.category(c) != 'Cf')
    text = re.sub(r'\s+', ' ', text).strip()
    return text if len(text) <= limit else text[:limit-1]+'…'


def _news_notice(item, source_stamp):
    """Short stored product summary only; no raw mail, article or owner data."""
    raw_facts = item.get('facts') if isinstance(item.get('facts'), list) else []
    facts = [_news_text(f, 140) for f in raw_facts[:5]
             if isinstance(f, str)]
    facts = [f for f in facts if f]
    headline = _news_text(item.get('headlineJa'), 140)
    if not headline or headline in ('翻訳処理中', '要約待ち') or not re.search(r'[ぁ-ヿ一-鿿]', headline):
        headline = facts[0] if facts else '重要報道（要約待ち）'
    source = {'NIKKEI':'日経', 'FEDERAL_RESERVE_BOARD':'FRB', 'BANK_OF_JAPAN':'日銀',
              'BLS':'米労働統計局', 'US_TREASURY':'米財務省', 'EIA':'米EIA'}.get(
                  item.get('sourceFamily'), '報道')
    confirmed = item.get('confirmationState') == 'MARKET_CONFIRMED'
    status = '市場反応を確認' if confirmed else '市場反応は未確認'
    detail = _news_text('。'.join(f for f in facts[:2] if f != headline), 140)
    body = ' / '.join(x for x in (detail, status,
        source+' '+source_stamp.astimezone(_JST).strftime('%H:%M')+'受信') if x)
    # Never collapse separate events merely because their headlines look alike.
    # Exact source URL + full short facts + headline identify a repeated report.
    url = item.get('sourceUrl')
    content_id = None
    if facts and isinstance(url, str) and url.startswith('https://') and item.get('sourceFamily'):
        material = [item['sourceFamily'], url, item.get('eventType'),
                    item.get('headlineJa'), item.get('facts'),
                    source_stamp.astimezone(_JST).date().isoformat()]
        content_id = hashlib.sha256(json.dumps(material, ensure_ascii=False,
            sort_keys=True).encode()).hexdigest()
    return headline, body, {'eventId':item['eventId'], 'severity':item['severity'],
        'confirmed':confirmed, 'contentId':content_id, 'measuredUpdate':False}


def proposals(calendar, news, now, owner_events=()):
    result = []
    for p in calendar.get('notificationProposals',[]):
        result.append({'key':p['deduplicationKey'],'kind':'sq','title':p['title'],
            'body':'清算に関係する日程です。SQだけで相場の方向は判断しません。日程と根拠を確認してください。',
            'hash':'#notifications/sq/'+p['eventId'],
            'due':datetime.fromisoformat(p['dueAt']).timestamp(),'expires':datetime.fromisoformat(p['expiresAt']).timestamp()})
    for item in news:
        if item.get('backfill') or item.get('staleness')=='STALE': continue
        if item.get('severity') not in ('HIGH','CRITICAL') or item.get('alertEligible') is not True: continue
        event_id = item.get('eventId'); received = item.get('processedAt') or item.get('sourceReceivedAt')
        if not isinstance(event_id,str) or not re.fullmatch(r'[A-Za-z0-9:_-]{1,150}',event_id): continue
        try:
            stamp = datetime.fromisoformat(received.replace('Z','+00:00'))
            source_stamp = datetime.fromisoformat(str(item.get('sourceReceivedAt')).replace('Z','+00:00'))
            if stamp.tzinfo is None or source_stamp.tzinfo is None: continue
            due = stamp.timestamp()
        except Exception: continue
        # Reanalysis does not turn a days-old intake into a new notification.
        if not 0<=now-source_stamp.timestamp()<=24*3600: continue
        headline, body, context = _news_notice(item, source_stamp)
        reaction = item.get('marketReaction') or {}
        update_at = None
        if context['confirmed'] and reaction.get('confirmed') is True and reaction.get('measuredAfterNews') is True:
            try:
                observed = datetime.fromisoformat(str(reaction.get('at')).replace('Z', '+00:00'))
                if observed.tzinfo and source_stamp.timestamp() <= observed.timestamp() <= now:
                    update_at = observed.timestamp()
            except (ValueError, TypeError):
                pass
        if update_at is not None:
            context['measuredUpdate'] = True
        # The existing one-hour window is retained for genuinely new updates.
        if not 0 <= now-(update_at if update_at is not None else due) <= 3600:
            continue
        key = 'news:'+event_id+':'+item['severity']
        if update_at is not None:
            key += ':market-confirmed'
        # Owner requested the content on the lock screen. Only the already
        # stored Japanese product summary/facts are used, never raw article text.
        result.append({'key':key,'kind':'news',
            'title':headline,'body':body,'newsContext':context,
            'hash':'#notifications/news/'+event_id,'due':update_at or due,
            'expires':(update_at or due)+3600})
    paired_keys = set()
    ordered = sorted(owner_events, key=lambda item: _inverse_pair(str(item.get('symbol') or '').strip().upper())[1] is False)
    for item in ordered:
        event_id = item.get('eventId')
        received = item.get('ingestAt') or item.get('observedAt')
        if (not isinstance(event_id, str) or not re.fullmatch(r'[A-Za-z0-9:_#.-]{1,150}', event_id)
                or item.get('sourceTimeValidated') is not True
                or not isinstance(item.get('severity'), int) or item['severity'] < 4):
            continue
        move = _move_word(item)
        symbol = str(item.get('symbol') or '').strip().upper()
        # Only a price move of a symbol the asset screen can open is sent.
        if move is None or not ASSET_SYMBOL.fullmatch(symbol):
            continue
        try:
            due = datetime.fromisoformat(str(received).replace('Z', '+00:00')).timestamp()
        except Exception:
            continue
        if not 0 <= now-due <= 3600:
            continue
        title = ' '.join(part for part in ('監視銘柄', _subject(item, symbol), move, _move_pct(item)) if part)
        key = 'owner-change:'+event_id+':'+str(item['severity'])
        pair, bull = _inverse_pair(symbol)
        if pair:
            index_up = (move in _UP_MOVES) == bull
            day = datetime.fromtimestamp(due, _JST).strftime('%Y-%m-%d')
            key = f"owner-change:pair:{pair}:{'up' if index_up else 'down'}:{day}:{item['severity']}"
            if key in paired_keys:
                continue
            paired_keys.add(key)
        result.append({'key':key,
            'kind':'owner_changes','title':title,'body':_move_time(item),
            'hash':'#asset/'+symbol,'due':due,'expires':due+3600})
    return result
