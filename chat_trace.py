"""Account-local diagnostics for chat jobs. The CLI opens the chosen store read-only."""
import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
import sqlite3
import time
import traceback

from grocery import ACTIONS, Invalid


class ModelFailure(Exception):
    def __init__(self, code):
        self.code = code if code in ('model_timeout', 'model_response_invalid', 'model_unavailable') else 'model_unavailable'
        super().__init__(self.code)


def error_code(error):
    if isinstance(error, ModelFailure):
        return error.code
    if isinstance(error, TimeoutError):
        return 'timeout'
    if isinstance(error, (ConnectionError, OSError)):
        return 'connection_or_io'
    if isinstance(error, KeyError):
        return 'missing_field'
    if isinstance(error, Invalid):
        message = str(error)
        for prefix, code in (('Unsupported', 'unsupported_action'), ('Unknown item', 'unknown_inventory_item'),
                             ('Unknown prepared batch', 'unknown_batch'), ('Insufficient stock', 'insufficient_stock'),
                             ('Pantry changed', 'stale_inventory'), ('Incompatible units', 'incompatible_units'),
                             ('Give the remaining servings', 'missing_servings'), ('Count the stock', 'unknown_quantity'),
                             ('Reply instruction needs', 'instruction_evidence'), ('request_id already', 'request_conflict')):
            if message.startswith(prefix):
                return code
        return 'validation_failed'
    return 'unexpected_error'


def failure_message(error, stage):
    code = error_code(error)
    if stage == 'model':
        if code in ('timeout', 'model_timeout'):
            return 'Sunday timed out before it could answer. You can retry this message.'
        if code == 'model_response_invalid':
            return 'Sunday returned an unreadable reply. You can retry this message.'
        return 'Sunday couldn’t get a reply from the model. You can retry this message.'
    if code == 'stale_inventory':
        return 'That food’s stock changed before the update could save. Retry to use its current amount.'
    if code in ('unknown_inventory_item', 'unknown_batch'):
        return 'Sunday couldn’t match that food to your inventory. Edit the message with the food or batch name.'
    if code in ('insufficient_stock', 'incompatible_units', 'missing_servings', 'unknown_quantity'):
        return 'Sunday couldn’t apply that quantity to the food on hand. Check the amount and unit.'
    if stage == 'validation':
        if code == 'unsupported_action':
            return 'Sunday couldn’t perform that operation. No change was saved.'
        return 'Sunday couldn’t validate the requested update. No change was saved. You can edit or retry your message.'
    if stage == 'save':
        return 'Sunday couldn’t confirm the save. Retry to check the update.'
    return 'Sunday couldn’t finish this reply. Your message is available to edit or retry.'


def milliseconds():
    return int(time.time() * 1000)


class ChatAttempt:
    def __init__(self, store, job):
        self.store = store
        self.key = f"{job['id']}:{job['attempt_count']}"
        self.reference = hashlib.sha256(job['id'].encode()).hexdigest()[:16]
        self.record = {'reference': self.reference, 'revision': os.environ.get('SUNDAY_SOURCE_REVISION'),
                       'turn_id': job['id'], 'attempt': job['attempt_count'], 'seq': job['seq'],
                       'queued_at': job.get('queued_at', job['started_at']), 'status': 'running', 'events': []}

    def mark(self, stage, *, action=None, operations=None, error=None, db=None):
        event = {'stage': stage, 'at': milliseconds()}
        if action is not None:
            event['action'] = action if isinstance(action, str) and action in ACTIONS | {'account_sql','account_update'} else 'unsupported'
        if isinstance(operations, list):
            event['operations'] = [op if isinstance(op, str) and op in ACTIONS else 'unsupported' for op in operations[:30]]
        if error is not None:
            event['reason'] = error_code(error)
            if getattr(error, 'grouped_action', None) in ACTIONS:
                event.update(operation=error.grouped_action, position=error.grouped_position)
            frames = traceback.extract_tb(error.__traceback__)
            site = next((f for f in reversed(frames) if f.name != 'require'), None)
            if site:
                event['check'] = f'{Path(site.filename).name}:{site.lineno} {site.name}'
        self.record['events'].append(event)
        if db is not None:
            self.store.put(db, 'chat_attempt', self.key, self.record)
        else:
            with self.store.connection() as conn:
                self.store.put(conn, 'chat_attempt', self.key, self.record)
                conn.commit()

    def finish(self, db, status, error=None):
        events = self.record['events']
        last = events[-1]
        stage = 'validation' if last['stage'] == 'rejected' else last['stage']
        self.record['status'] = status
        self.mark(status, db=db, error=error)
        if status == 'failed':
            details = {'reference': self.reference, 'attempt': self.record['attempt'], 'stage': stage,
                       'reason': error_code(error)}
            log = {**details, 'revision': self.record['revision'], 'duration_ms': events[-1]['at'] - events[0]['at']}
            for key in ('action', 'operations', 'operation', 'position', 'check'):
                source = next((event for event in reversed(events) if key in event), {})
                if key in source:
                    log[key] = source[key]
            logging.getLogger(__name__).warning('chat_attempt_failed %s', json.dumps(log))
            return details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--turn')
    selection.add_argument('--recent-failures', action='store_true')
    selection.add_argument('--summary', action='store_true', help='Outcomes and most frequent failure reasons over the past 24 hours')
    args = parser.parse_args()
    with sqlite3.connect(args.database.resolve().as_uri() + '?mode=ro', uri=True) as db:
        if args.summary:
            since = milliseconds() - 24 * 3600 * 1000
            rows = db.execute("""SELECT json_extract(body,'$.status'),
                json_extract(body,'$.events[#-1].reason'), count(*)
                FROM documents WHERE kind='chat_attempt' AND json_extract(body,'$.events[0].at') >= ?
                GROUP BY 1,2 ORDER BY 3 DESC""", (since,))
            print(json.dumps([{'status': status, 'reason': reason, 'attempts': count} for status, reason, count in rows], indent=2))
            return
        if args.turn:
            rows = db.execute("""SELECT body FROM documents WHERE kind='chat_attempt'
                AND (json_extract(body,'$.turn_id')=? OR json_extract(body,'$.reference')=?) ORDER BY json_extract(body,'$.attempt')""", (args.turn, args.turn))
        else:
            rows = db.execute("""SELECT body FROM documents WHERE kind='chat_attempt'
                AND json_extract(body,'$.status') IN ('failed','interrupted')
                ORDER BY json_extract(body,'$.events[#-1].at') DESC LIMIT 20""")
        attempts = [json.loads(r[0]) for r in rows]
        if args.turn and not attempts:
            old = db.execute("""SELECT json_extract(body,'$.status'),json_extract(body,'$.error_type')
                FROM documents WHERE kind='chat_turn' AND id=?""", (args.turn,)).fetchone()
            print(json.dumps({'turn_id': args.turn, 'status': old[0] if old else 'untraced',
                              'legacy_error_type': old[1] if old else None, 'attempts': []}))
        else:
            print(json.dumps(attempts, indent=2))


if __name__ == '__main__':
    main()
