"""Durable, ordered account-local chat, independent of the app's connection."""
import http.client
import json
import socket
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from grocery import Store, require
from chat_trace import ChatAttempt, failure_message, milliseconds
from chat import Chat
from chat_intents import FOOD_PREFIX, checked_context, is_old_watch_send


class Cancelled(Exception):
    pass


class JobControl:
    def __init__(self, lock, token=None):
        self.lock = lock
        self.token = token or str(uuid.uuid4())
        self.cancelled = threading.Event()

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled()

    @contextmanager
    def commit(self):
        # Cancellation and record writes have a single, explicit ordering.
        with self.lock:
            self.check()
            yield

    def interrupt(self, chat):
        config = chat.connection() or {}
        if config.get('provider') != 'codex':
            return
        try:
            connection = http.client.HTTPConnection('localhost', timeout=3)
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(3)
            sock.connect(config['socket'])
            connection.sock = sock
            connection.request('POST', '/cancel', json.dumps({'request_id': self.token}), {'Content-Type': 'application/json'})
            connection.getresponse().read()
            connection.close()
        except (OSError, http.client.HTTPException):
            pass  # The commit fence still prevents cancelled work from saving.


class ChatJobs:
    def __init__(self, root, notifier=None):
        self.lock = threading.RLock()
        self.active = {}
        self.notifier = notifier
        stores = [('owner', root)] + [(p.parent.name, Store(p)) for p in (Path(root.path).parent/'users').glob('*/health.sqlite')]
        for account, store in stores:
            with store.connection() as db:
                turns={t['id']:t for t in store.all(db,'chat_turn')}
                jobs=sorted(store.all(db,'chat_job'),key=lambda j:(j['started_at'],j['id']))
                last_seq=max([t.get('seq',0) for t in turns.values()]+[j.get('seq',0) for j in jobs]+[0])
                for job in jobs:
                    if 'seq' not in job:
                        if job['id'] in turns:job['seq']=turns[job['id']]['seq']
                        else:last_seq+=1;job['seq']=last_seq
                        store.put(db,'chat_job',job['id'],job)
                    if job['status'] in ('queued', 'running'):
                        if job['status']=='running' and job.get('attempt_count'):
                            key=f"{job['id']}:{job['attempt_count']}"
                            attempt=store.get(db,'chat_attempt',key)
                            if attempt and attempt['status']=='running':
                                attempt['status']='interrupted'
                                attempt['events'].append({'stage':'interrupted','at':milliseconds()})
                                store.put(db,'chat_attempt',key,attempt)
                        job['queued_at']=milliseconds()
                        job['status'] = 'queued'
                        store.put(db, 'chat_job', job['id'], job)
                        turn = store.get(db, 'chat_turn', job['id'])
                        if turn and turn['status'] == 'pending':
                            turn['deadline'] = 0
                            store.put(db, 'chat_turn', turn['id'], turn)
                db.commit()
            self.start(store, account)

    def enqueue(self, store, account, body, allow_queue=True):
        rid, msg, photos = body.get('request_id'), body.get('message'), body.get('attachment_ids') or []
        require(isinstance(rid, str) and 0 < len(rid) <= 100, 'Invalid message ID')
        require(isinstance(msg, str) and len(msg) <= 8000 and (bool(msg.strip()) or bool(photos)), 'Write a message or attach a file (up to 8,000 characters)')
        context = checked_context(body.get('chat_context'))
        if is_old_watch_send(body):
            msg = msg[len(FOOD_PREFIX):]
            require(msg.strip(), 'Enter a food first')
            context = {'kind': 'food_log'}
        require(Chat(store, account).enabled, 'Assistant not connected')
        from attachments import get
        get(store, photos)
        with self.lock:
            with store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                if store.get(db, 'chat_cancel', rid):
                    return {'id': rid, 'accepted': False, 'status': 'cancelled'}
                job = store.get(db, 'chat_job', rid)
                if job:
                    # A Watch delivery can be retried across a client or server update.
                    if (context == {'kind': 'food_log'} and 'account_id' in body and not job.get('chat_context')
                            and is_old_watch_send({'account_id': account, 'request_id': rid, 'message': job['message']})
                            and job['message'] == FOOD_PREFIX + msg and not photos and not job['attachment_ids']
                            and not job.get('edit_of') and not body.get('edit_of')):
                        job.update(message=msg, chat_context=context)
                        store.put(db, 'chat_job', rid, job)
                        previous = store.get(db, 'chat_turn', rid)
                        if previous:
                            previous['user'] = msg
                            store.put(db, 'chat_turn', rid, previous)
                    require(context is None or context == job.get('chat_context'), 'Message ID already used')
                    require(job['message'] == msg and job['attachment_ids'] == photos and job.get('edit_of') == body.get('edit_of'), 'Message ID already used')
                    if job['status'] == 'failed':
                        job['status'] = 'queued'
                        job['queued_at']=milliseconds()
                        job.pop('failure_message',None)
                        job.pop('failure_details',None)
                        store.put(db, 'chat_job', rid, job)
                else:
                    if body.get('edit_of'):
                        require(isinstance(body['edit_of'], str) and 0<len(body['edit_of'])<=100, 'Invalid original message ID')
                        original = store.get(db, 'chat_job', body['edit_of'])
                        require(original or store.get(db, 'chat_turn', body['edit_of']) or store.get(db, 'chat_cancel', body['edit_of']), 'Original message unavailable')
                        if original:
                            require(context is None or context == original.get('chat_context'), 'Original message context changed')
                            context = original.get('chat_context')
                    jobs = store.all(db, 'chat_job')
                    require(sum(j['status'] in ('queued', 'running') for j in jobs) < 25, 'The message queue is full')
                    seq = max([t.get('seq', 0) for t in store.all(db, 'chat_turn')] + [j.get('seq', 0) for j in jobs] + [0]) + 1
                    job = {'id': rid, 'seq': seq, 'message': msg, 'attachment_ids': photos, 'edit_of': body.get('edit_of'), 'status': 'queued', 'started_at': int(time.time()*1000), 'notify': True}
                    if context:
                        job['chat_context'] = context
                    store.put(db, 'chat_job', rid, job)
                db.commit()
        self.start(store, account)
        return {'id': rid, 'accepted': True, 'status': job['status']}

    def cancel(self, store, account, rid):
        require(isinstance(rid, str) and 0 < len(rid) <= 100, 'Invalid message ID')
        control = None
        with self.lock:
            with store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                job = store.get(db, 'chat_job', rid)
                turn = store.get(db, 'chat_turn', rid)
                if job and job['status'] == 'complete' or turn and (turn.get('saved') or turn.get('mutation_committed')):
                    return {'id': rid, 'status': 'complete', 'saved': bool(turn and (turn.get('saved') or turn.get('mutation_committed')))}
                store.put(db, 'chat_cancel', rid, {'id': rid})
                if job:
                    job['status'] = 'cancelled'
                    store.put(db, 'chat_job', rid, job)
                if turn:
                    turn.update(status='cancelled', assistant='', proposal=None, deadline=0)
                    store.put(db, 'chat_turn', rid, turn)
                db.commit()
                active = self.active.get(str(store.path))
                if active and active[0] == rid:
                    control = active[1]
                    control.cancelled.set()
        if control:
            threading.Thread(target=control.interrupt, args=(Chat(store, account),), daemon=True).start()
        return {'id': rid, 'status': 'cancelled'}

    def start(self, store, account, job=None):
        key = str(store.path)
        with self.lock:
            if key in self.active:
                return
            self.active[key] = (None, None)
        def work():
            while True:
                with self.lock:
                    with store.connection() as db:
                        queued = [j for j in store.all(db, 'chat_job') if j['status'] == 'queued']
                        if not queued:
                            self.active.pop(key, None)
                            return
                        current = min(queued, key=lambda j: (j.get('seq', j['started_at']), j['id']))
                        control = JobControl(self.lock)
                        self.active[key] = (current['id'], control)
                        current['status'] = 'running'
                        current['attempt_count']=current.get('attempt_count',0)+1
                        attempt=ChatAttempt(store,current)
                        attempt.mark('context',db=db)
                        control.attempt=attempt
                        store.put(db, 'chat_job', current['id'], current)
                        db.commit()
                error=None
                row=None
                try:
                    control.check()
                    row=Chat(store, account, control=control).send(current['id'], current['message'], current['attachment_ids'])
                    status = 'complete'
                except Cancelled:
                    status = 'cancelled'
                except Exception as exc:
                    error=exc
                    status = 'cancelled' if control.cancelled.is_set() else 'failed'
                with self.lock:
                    with store.connection() as db:
                        latest = store.get(db, 'chat_job', current['id'])
                        if latest['status']=='cancelled':status='cancelled'
                        if row and status=='complete':
                            attempt.mark('saved' if row.get('saved') or row.get('mutation_committed') else 'review' if row.get('proposal') else 'answered',db=db)
                        if status=='failed':
                            turn=store.get(db,'chat_turn',current['id'],{})
                            latest['failure_message']=turn.get('assistant') or failure_message(error,'context')
                        details=attempt.finish(db,status,error)
                        if details:
                            latest['failure_details']=details
                        if latest['status'] != 'cancelled':
                            latest['status'] = status
                            latest['completed_at'] = int(time.time()*1000)
                            store.put(db, 'chat_job', latest['id'], latest)
                        db.commit()
                if self.notifier:
                    self.notifier.wake()
        threading.Thread(target=work, daemon=True).start()
