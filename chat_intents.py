"""Context from Sunday's own chat entry points, separate from the user's words."""
import re
from grocery import checked_date, require

FOOD_PREFIX = 'Log this food: '
DIRECTIONS = {
    'food_log': 'The user submitted a food entry from Log food on their Watch. Treat their words as the food they want to log. Follow the normal nutrition, clarification and save rules.',
    'nutrition_targets': 'The user opened chat from Weekly targets. The selected week begins on week_start. Use it to interpret relative days when relevant.',
    'running_program': 'The user opened chat from Cardio. Use the selected program and focus, if supplied, to interpret their message when relevant.',
}


def checked_context(value):
    if value is None:
        return None
    require(isinstance(value, dict), 'Invalid chat context')
    kind = value.get('kind')
    require(isinstance(kind, str) and kind in DIRECTIONS, 'Unknown chat context')
    result = {'kind': kind}
    if kind == 'nutrition_targets':
        result['week_start'] = checked_date(value.get('week_start'))
    if kind == 'running_program':
        if 'focus' in value:
            require(value['focus'] in ('days', 'baseline', 'next'), 'Invalid running focus')
            result['focus'] = value['focus']
        if 'plan_id' in value:
            ident = value['plan_id']
            require(isinstance(ident, str) and 0 < len(ident) <= 150, 'Invalid running program ID')
            result['plan_id'] = ident
    require(result.keys() == value.keys(), 'Invalid chat context fields')
    return result


def is_old_watch_send(body):
    # The released phone bridge sent exactly these three fields. Regular chat
    # includes attachment_ids and can legitimately start with the same words.
    return (body.keys() == {'account_id', 'request_id', 'message'}
            and re.fullmatch(r'[0-9A-F]{8}-[0-9A-F]{4}-4[0-9A-F]{3}-[89AB][0-9A-F]{3}-[0-9A-F]{12}', body['request_id'])
            and body['message'].startswith(FOOD_PREFIX))
