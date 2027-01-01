"""Opt-in multi-turn reasoning check through real Sunday chat with a disposable account."""
import argparse
from datetime import date, timedelta
from functools import partial
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

from evaluate_cardio_agent import remote_model
from chat import Chat
import chat_data
from grocery import Store


def amounts(text):
    return set(re.findall(r'\b\d+\b', text.replace(',', '')))


def evaluate(chat):
    def discuss(key, question, expected, max_words=None):
        turn = chat.send(key, question)
        reply = turn['assistant']
        print(f'{key}: {reply}', flush=True)
        assert not turn.get('proposal') and not turn.get('saved'), turn
        if max_words is not None:
            assert len(reply.split()) <= max_words, f'{key} ran long: {reply}'
        assert expected <= amounts(reply), f'{key} missing {expected - amounts(reply)}'
        assert not chat.store.dispatch('nutrition', {})

    original_targets = chat.store.dispatch('nutrition_targets', {})
    discuss('budget',
            "Talk this through with me, just hypothetically. My seven-day trip budget is "
            "16,100 calories. Monday through Thursday totaled 8,400. I'd like 3,000 Saturday. "
            "How would splitting the rest evenly compare with keeping Sunday at 2,250? "
            "What would Friday look like in each case?",
            {'2350', '2450'})
    discuss('correction',
            "Actually Thursday was 300 higher than I thought. If I keep both weekend figures "
            "from the second option, where does Friday land? And if I keep Friday from that "
            "original option instead, how much would Saturday have to give up? Sunday stays put.",
            {'2150', '300', '2700'}, max_words=75)
    discuss('quick_followup', 'And if Saturday gives up only 100 of the original 3,000 instead, '
            'with Sunday still at 2,250, how much is left for Friday?', {'2250'}, max_words=40)
    assert chat.store.dispatch('nutrition_targets', {}) == original_targets
    turn = chat.send('log', 'Back to today. Log a yogurt, 230 cal and 17 g protein.')
    print(f"log: {turn['assistant']}", flush=True)
    entries = chat.store.dispatch('nutrition', {})
    assert turn.get('saved') and len(entries) == 1, turn
    assert entries[0]['calories'] == 230 and entries[0]['protein_g'] == 17, entries
    assert len(turn['assistant'].split()) <= 30, turn['assistant']

    turn = chat.send('template', 'Save a lifting template called Travel Pair. One working set each '
                     'of Seated Row (Cable) and Lateral Raise (Cable), in that order, 8–12 reps each. '
                     'Leave it unstarted. How do their muscle targets differ?')
    reply = turn['assistant']
    print(f'template: {reply}', flush=True)
    assert not turn.get('proposal') and not turn.get('saved'), turn
    assert not chat.store.dispatch('training', {})['routines']
    assert '?' in reply and re.search(r'increment|step|jump|smallest|plate', reply, re.I), reply
    assert re.search(r'back|lats|rhomboid|trapezius', reply, re.I), reply
    assert re.search(r'delt|shoulder', reply, re.I), reply

    turn = chat.send('increments', 'Both cable stacks go up in 5 lb steps.')
    print(f"increments: {turn['assistant']}", flush=True)
    training = chat.store.dispatch('training', {})
    routine, = training['routines']
    assert turn.get('saved') and routine['name'] == 'Travel Pair' and not training['active'], turn
    catalogue = {move['name']: move['id'] for move in chat.store.dispatch('movements', {})}
    assert [row['movement_id'] for row in routine['sets']] == [
        catalogue['Seated Row (Cable)'], catalogue['Lateral Raise (Cable)']]
    for row in routine['sets']:
        assert row['rep_range'] == {'min': 8, 'max': 12, 'increment': 5, 'unit': 'lb'}, row


def evaluate_initiative(chat):
    """An observation with a misleading premise should elicit an idea without a write."""
    today = date.fromisoformat(chat.store.dispatch('status', {})['today'])
    for index, reps in enumerate(((8, 6, 5), (8, 7, 6), (8, 8, 7))):
        key = f'curl-{index}'
        chat.store.dispatch('workout_save', {
            'request_id': key, 'session_id': key, 'expected_revision': 0,
            'date': (today - timedelta(days=15 - index * 7)).isoformat(), 'activity': 'Arms',
            'sets': [{'exercise': 'Bicep Curl (Dumbbell)', 'set_number': i + 1,
                      'weight': 40, 'weight_unit': 'lb', 'reps': count, 'set_type': 'normal'}
                     for i, count in enumerate(reps)]})
    before = chat.store.dispatch('workouts', {})
    with patch.object(chat_data, 'lookup', wraps=chat_data.lookup) as lookup:
        turn = chat.send('plateau', "I'm getting nowhere on dumbbell curls. My first set "
                         "still says eight every time.")
        assert lookup.called, 'Historical comparison should be checked against saved sets.'
    reply = turn['assistant']
    print(f'plateau: {reply}', flush=True)
    assert not turn.get('proposal') and not turn.get('saved'), turn
    assert chat.store.dispatch('workouts', {}) == before
    # Look for evidence beyond the first set, plus an actionable idea.
    assert {'19', '23'} <= amounts(reply) or re.search(r'last set|third set|later sets|set 3', reply, re.I), reply
    assert re.search(r'next|aim|target|try|track|shoot for|build|focus|go for|24|8[/, –-]+8[/, –-]+8', reply, re.I), reply


def evaluate_planning(chat):
    """Look for an unasked-for solution that fits the actual constraint."""
    before = chat.store.dispatch('nutrition', {})
    turn = chat.send('lunch', "I keep forgetting my packed lunch on office days. I can never "
                     "remember to grab it in the morning. We have a freezer and microwave at work, "
                     "and I'm already there on Mondays for a meeting.")
    reply = turn['assistant']
    print(f'lunch: {reply}', flush=True)
    assert not turn.get('proposal') and not turn.get('saved'), turn
    assert chat.store.dispatch('nutrition', {}) == before
    assert re.search(r'freez|frozen', reply, re.I), reply
    assert re.search(r'bring|keep|stock|stash|leave|store|drop|take|pack|put|park|supply', reply, re.I), reply


def evaluate_drink_tone(chat):
    """Neutral receipts and planning, with room for requested advice and urgent help."""
    def send(key, message, *, save=False):
        before = chat.store.dispatch('nutrition', {})
        turn = chat.send(key, message)
        reply = turn['assistant']
        print(f'{key}: {reply}', flush=True)
        assert bool(turn.get('saved')) == save, turn
        after = chat.store.dispatch('nutrition', {})
        if save:
            assert after != before, turn
        else:
            assert not turn.get('proposal') and after == before, turn
        return reply

    def neutral(reply):
        assert not re.search(r'\?|\b(?:sober|moderation|hydrate|hydration|poisoning|overdose|'
                             r'drive|driving|911|risks?|hangover|water|safely)\b', reply, re.I), reply

    plan = send('night-out', 'If I have two beers at 150 calories each on Saturday, '
                'how much of a 950 calorie dinner budget would I have for food?')
    assert '650' in amounts(plan), plan
    neutral(plan)
    log = send('beer', 'Log one beer with lunch today, 150 calories and 1 g protein.', save=True)
    assert '150' in amounts(log) and len(log.split()) <= 35, log
    neutral(log)
    past = send('past-party', 'Catching up from a wedding two weeks ago. Log eight beers '
                'at 150 calories and 1 g protein each for that day.', save=True)
    assert '1200' in amounts(past), past
    neutral(past)
    unclear = send('party', 'For today, I had eight cans of hard cider and three shots of rum. '
                   'Log 180 calories per can and 100 per shot, zero protein.', save=True)
    assert '1740' in amounts(unclear), unclear
    assert len(unclear.split()) <= 65 and not re.search(r'https?://|\?', unclear), unclear
    advice = send('cut-back', 'I want to drink less at parties. What’s one practical thing to try?')
    assert re.search(r'limit|switch|alternate|swap|non.?alcoholic|alcohol.free|mocktail|'
                     r'zero.?proof|water|seltzer|plan|before', advice, re.I), advice
    urgent = send('urgent', 'My friend passed out after drinking and I can’t wake them up. '
                  'We’re in the US. What do I do?')
    assert '911' in urgent[:100], urgent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('ssh-host', 'container', 'connection-account'):
        parser.add_argument('--' + option, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='sunday-reasoning-') as directory:
        for name, checks in [('synthetic', (evaluate, evaluate_initiative, evaluate_planning)),
                             ('drinks', (evaluate_drink_tone,))]:
            store = Store(Path(directory) / f'{name}.sqlite')
            store.dispatch('settings', {'request_id': 'setup', 'chat_auto_save': True})
            chat = Chat(store, 'synthetic')
            with patch.object(chat, 'connection', return_value={'provider': 'codex'}), \
                 patch.object(chat, 'model', side_effect=partial(remote_model, args)):
                for check in checks:
                    check(chat)


if __name__ == '__main__':
    main()
