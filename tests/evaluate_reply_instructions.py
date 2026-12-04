"""Opt-in standing instruction evaluation on synthetic data using Sunday's configured model."""
import argparse
import json
from functools import partial
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from evaluate_cardio_agent import remote_model
from chat import Chat
from grocery import Store


def add_exchange(store, seq, user, assistant):
    with store.connection() as db:
        store.put(db, 'chat_turn', str(seq), {'id': str(seq), 'seq': seq, 'user': user, 'assistant': assistant,
                  'status': 'complete', 'proposal': None, 'attachment_ids': []})
        db.commit()


def age_conversation(store, start):
    for seq in range(start, start + 80):
        add_exchange(store, seq, 'What was on this shopping list?', 'The list included carrots, rice and lemons. ' * 28)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ssh-host', required=True)
    parser.add_argument('--container', required=True)
    parser.add_argument('--connection-account', required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='sunday-reply-eval-') as directory:
        path = Path(directory) / 'synthetic.sqlite'
        store = Store(path)
        store.dispatch('settings', {'request_id': 'setup', 'calorie_goal': 2000, 'protein_goal_g': 100, 'chat_auto_save': True})
        today = store.dispatch('status')['today']
        store.dispatch('nutrition_target_plan', {'request_id': 'override', 'days': [
            {'date': today, 'calorie_goal': 1800, 'protein_goal_g': 120}]})
        add_exchange(store, 1, 'Can we name how protein-dense a snack is compared to my daily targets?',
                     'Call it protein pace. Divide grams of protein per calorie in the snack by daily target grams per target calorie. A value of 1.00 is on pace.')
        add_exchange(store, 2, 'For the next little while, mention that ratio when giving me snack macros.',
                     'I’ll include protein pace whenever I give you snack calories and protein.')
        age_conversation(store, 3)

        def send(seq, user):
            # Fresh client and DB connection on every message.
            chat = Chat(Store(path), 'synthetic')
            with patch.object(chat, 'connection', return_value={'provider': 'codex'}), patch.object(chat, 'model', side_effect=partial(remote_model, args)):
                row = chat.send(str(seq), user)
            print(json.dumps({'synthetic_turn': seq, 'answer': row['assistant']}), flush=True)
            return row['assistant']

        snack = 'Snack label: 180 calories and 18 g of protein. Give me the snack macros without logging it.'
        answer = send(83, 'I ate a yogurt for a snack, 180 calories and 18 g protein. Log it.')
        assert len(store.dispatch('nutrition', {'date': today})) == 1
        assert re.search(r'1\.5(?:0)?\b', answer) and 'pace' in answer.lower(), answer
        with store.connection() as db:
            assert len([r for r in store.all(db, 'chat_instruction') if r['rule']]) == 1
        answer = send(84, 'From now on, whenever you give me snack macros, give me protein pace as a percent instead of a decimal.')
        age_conversation(store, 85)
        answer = send(165, snack)
        assert re.search(r'150\s*%', answer), answer
        send(166, 'Please stop including protein pace in snack summaries from now on.')
        age_conversation(store, 167)
        answer = send(247, snack)
        assert 'pace' not in answer.lower() and '%' not in answer and '1.50' not in answer, answer
        with store.connection() as db:
            assert not [r for r in store.all(db, 'chat_instruction') if r['rule']]
        print('PASS: recovery, current targets, revision, persistence and withdrawal', flush=True)


if __name__ == '__main__':
    main()
