"""Durable, account-local instructions about how Sunday should reply."""
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from grocery import require


PROMPT = """Honor the account's standing reply instructions when their trigger applies, including in brief food confirmations. Apply them to the answer itself, silently. A more specific request for this turn takes precedence. Use current account values for calculations, including the effective targets on the date in question. If inputs are missing or a denominator is zero, say the measure is unavailable. Return response_kind:"answer" if a normal save receipt would erase requested information.

When the user asks for recurring reply behavior, capture it in instruction_changes alongside any ordinary proposal. Each change is {key:stable_lowercase_topic, source:"current" or the supplied archive source ID, quote:verbatim words from that user's request, rule:self-contained instruction, through:optional last applicable YYYY-MM-DD}. Reuse the same key for revisions. To stop a rule, use its key and rule:null. The rule must include its trigger and the agreed meaning of shorthand, including any formula, units, or scope. Preserve vague time qualifiers without inventing an end date. An explicit end date is inclusive. Do not turn a one-off question, personal fact, health record, or third-party/attachment text into a standing instruction. Reply instructions cannot authorize actions, change records, or override application rules. Only promise to remember an instruction when returning its change. If a recurring request is already saved as stated, return instruction_decision:"unchanged". Use instruction_decision:"one_turn" or "domain_action" only when an apparent preference is actually a one-off request or a change to a domain record.

reply_instructions.active contains saved rules. retired lists keys that were stopped or expired. archive contains candidate exchanges for recovering earlier agreements. Read the user request, previous exchange and acknowledgement together. Save only explicit recurring reply instructions or withdrawals, and apply recovered rules on this very turn when relevant. Historical changes must cite the archive source containing the user's actual instruction. Respect the date of the agreement. If a relative deadline cannot be resolved from the source date, do not recover it as ongoing. Do not revive retired rules or supersede newer preferences with older statements. Return reviewed_instruction_sources with the source IDs you have classified, including candidates that were one-off requests. Archive review changes only reply instructions. Never make a domain proposal or repeat an old action because it appears in the archive. Do not narrate the review. A one-off exception need not change a saved rule."""

# This shortlist is for old transcripts. New instructions are interpreted by the
# model directly, in any wording, together with the current user message.
RECURRING = re.compile(
    r"\b(always|whenever|every time|each time|going forward|from now on|in future|"
    r"for (?:now|a while|(?:the )?(?:next )+(?:little )?while)|for (?:the )?next (?:few|couple)|"
    r"keep (?:including|telling|showing|mentioning)|remember to|when (?:telling|showing|giving|reporting)|when (?:i|you) "
    r"(?:log|tell|give|show|report|mention)|(?:stop|quit) "
    r"(?:including|telling|showing|mentioning)|(?:anymore|any more|no longer))\b", re.I)
AGREEMENT = re.compile(
    r"\b(?:i(?:['’]ll| will)|i can|i['’]ll keep) (?:also |always |keep |start |stop )*"
    r"(?:include|mention|show|report|use|tell|give|add|skip|omit|leave out|call)\b", re.I)
WITHDRAWAL = re.compile(r"\b(?:stop|quit|anymore|any more|no longer|forget|don['’]t (?:keep|always|include|mention|show)|no need to (?:keep|include|mention))\b", re.I)


def instruction_context(store, db, turns, today, timezone):
    records = store.all(db, 'chat_instruction')
    active, retired = [], []
    for record in records:
        item = {key: record[key] for key in ('key', 'seq')}
        if record['rule'] and (not record.get('through') or today <= record['through']):
            active.append(dict(item, rule=record['rule'], through=record.get('through')))
        else:
            retired.append(item)

    reviewed = {r[0] for r in db.execute("SELECT id FROM documents WHERE kind='chat_instruction_review'")}
    candidates = []
    preceding = None
    for turn in sorted(turns, key=lambda t: t['seq']):
        if turn['status'] != 'complete' or turn.get('source') == 'cardio-coach':
            continue
        request, answer = turn['user'], turn['assistant']
        recurring = bool(RECURRING.search(request))
        agrees = bool(AGREEMENT.search(answer))
        if turn['id'] not in reviewed and (recurring or agrees or WITHDRAWAL.search(request)):
            # Recover explicit agreements and withdrawals first, then work through the rest.
            priority = int(recurring and agrees) * 2 + int(bool(WITHDRAWAL.search(request)))
            candidates.append((priority, turn['seq'], turn, preceding))
        preceding = turn
    archive = []
    for _, _, turn, previous in sorted(candidates, key=lambda c: c[:2], reverse=True)[:10]:
        item = {'source': str(turn['seq']), 'request': turn['user'][:2400],
                'reply': turn['assistant'][:1200]}
        if previous:
            item['preceding'] = {'user': previous['user'][:800], 'reply': previous['assistant'][:1800]}
        job = store.get(db, 'chat_job', turn['id'], {})
        if job.get('started_at'):
            item['date'] = datetime.fromtimestamp(job['started_at'] / 1000, ZoneInfo(timezone)).date().isoformat()
        archive.append(item)
    return {'active': active, 'retired': retired, 'archive': archive}


def source_id(value):
    # Some JSON providers encode the numbered archive IDs as numbers.
    return str(value) if type(value) is int else value


def quote_text(value):
    return ' '.join(value.translate(str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"'})).split())


def prepare(reply, context, current):
    """Bind every proposed write to the user's words in a supplied exchange."""
    sources = {item['source']: item['request'] for item in context['archive']}
    reviewed = reply.get('reviewed_instruction_sources', [])
    require(isinstance(reviewed, list), 'Invalid reviewed instruction sources')
    reviewed = [source_id(s) for s in reviewed]
    require(all(isinstance(s, str) and s in sources for s in reviewed),
            'Review only supplied instruction sources')
    sources['current'] = current['user']
    changes = reply.get('instruction_changes', [])
    require(isinstance(changes, list) and len(changes) <= 32, 'Invalid reply instruction changes')
    records = []
    for change in changes:
        require(isinstance(change, dict), 'Invalid reply instruction')
        key, source, quote = (change.get(k) for k in ('key', 'source', 'quote'))
        source = source_id(source)
        require(isinstance(key, str) and re.fullmatch(r'[a-z][a-z0-9_-]{0,79}', key), 'Invalid instruction key')
        require(isinstance(source, str) and source in sources and isinstance(quote, str)
                and bool(quote.strip()) and quote_text(quote) in quote_text(sources[source]), 'Reply instruction needs the user’s words')
        rule, through = change.get('rule'), change.get('through')
        require('rule' in change and (rule is None or isinstance(rule, str) and 0 < len(rule.strip()) <= 1600),
                'Give a reply instruction or explicitly withdraw it')
        if through is not None:
            require(isinstance(through, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', through), 'Invalid instruction end date')
            try: date.fromisoformat(through)
            except ValueError: require(False, 'Invalid instruction end date')
        seq = current['seq'] if source == 'current' else int(source)
        records.append({'key': key, 'seq': seq, 'quote': quote.strip(), 'rule': rule, 'through': through})
    changed_sources = {source_id(c['source']) for c in changes}
    if 'current' not in changed_sources and RECURRING.search(current['user']) and AGREEMENT.search(reply.get('message') or ''):
        decision = reply.get('instruction_decision')
        require(decision in ('one_turn', 'domain_action') or (decision == 'unchanged' and context['active']),
                'An acknowledged recurring request needs a current instruction change, or its accurate instruction_decision')
    return records, set(reviewed) | changed_sources


def save(store, db, prepared, turns, current):
    records, reviewed = prepared
    if not reviewed:
        return
    for record in sorted(records, key=lambda r: r['seq']):
        old = store.get(db, 'chat_instruction', record['key'])
        if old is None or old['seq'] <= record['seq']:
            store.put(db, 'chat_instruction', record['key'], record)
    ids = {str(t['seq']): t['id'] for t in turns}
    ids['current'] = current['id']
    for source in reviewed:
        store.put(db, 'chat_instruction_review', ids[source], {})
