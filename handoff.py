"""Immutable, account-local shopping briefs for an external ordering assistant."""
from datetime import datetime, timezone
from grocery import require, canonical


def save(store, db, args):
    run = store.get(db, 'run', args.get('run_id'))
    require(run and run.get('meals'), 'Save a meal plan before preparing the shopping message')
    require(run['status'] == 'planning', 'This run has already moved beyond planning')
    require(args.get('expected_revision') == run['revision'], 'Meal plan changed; refresh the shopping message')
    shopping = store.do_shopping(db, {'meals': run['meals']})
    for item in shopping['items']:
        item['state'] = store.get(db, 'inventory', item['item_id']).get('state','')
    settings = store.get(db, 'meta', 'settings', {})
    preferences = {key: settings[key] for key in ('retailer','budget','home_windows','substitution_policy','delivery_notes','dietary_restrictions','timezone') if key in settings}
    recipes = [store.get(db, 'recipe', meal['recipe_id']) for meal in run['meals']]
    snapshot = {'run_id':run['run_id'],'run_revision':run['revision'],'date':run['date'],
                'meals':run['meals'],'schedule':run.get('schedule',[]),'recipes':recipes,
                'ingredients':shopping['items'],'preferences':preferences}
    existing = store.all(db, 'shopping_brief')
    for brief in existing:
        if brief['snapshot'] == snapshot:
            return brief
    identifier = 'GROCERY-%04d' % (len(existing)+1)
    unresolved = [r['name'] for r in shopping['items'] if r['status'] in ('confirm quantity','confirm unmeasured use')]
    brief = {'id':identifier,'created_at':datetime.now(timezone.utc).isoformat(),
             'status':'needs_details' if unresolved or not preferences.get('home_windows') or not preferences.get('budget') else 'ready_to_shop',
             'unresolved_stock':unresolved,'snapshot':snapshot}
    lines = [f'Please help me shop with the Instacart app using Sunday draft {identifier}.',
             f'This is a planning snapshot created {brief["created_at"]}, not an order or permission to pay.',
             'Do not assume access to Sunday from the draft ID; all shopping details are included below.',
             f'Intended shopping date: {run["date"]}. If this is in the past, confirm the new date.', '', 'Meals:']
    by_id = {r['recipe_id']:r for r in recipes}
    for meal in run['meals']:
        lines.append(f'- Recipe {meal["recipe_id"]}: {by_id[meal["recipe_id"]]["name"]}; {meal["servings"]:g} whole-meal servings, including sides.')
    lines += ['', 'Ingredient requirements and stock (do not treat unknown as zero):']
    for row in shopping['items']:
        needed = 'to taste / confirm amount' if row['unmeasured'] else f'{row["required"]:g} {row["unit"]}'
        on_hand = 'unknown' if row['on_hand'] is None else f'{row["on_hand"]:g} {row["unit"]}'
        shortage = 'confirm before adding' if row['shortage'] is None or row['unmeasured'] else f'{row["shortage"]:g} {row["unit"]}'
        lines.append(f'- {row["name"]} ({row["state"] or "state unspecified"}): recipe needs {needed}; on hand {on_hand}; shortage {shortage}; status {row["status"]}.')
    lines += ['', 'Preferences and constraints:', canonical(preferences),
        'Ask about unresolved stock, budget, and when I will be home. Do not invent answers or reuse expired delivery availability.',
        'Use only confirmed shortages. Choose suitable retail packs and report expected leftovers. Preserve unrelated items already in my cart.',
        'Check product labels against the dietary restrictions, including substitutions; flag any label you cannot verify.',
        'Show the exact products, quantities, substitutions, all-in total (including fees, tax, and tip), delivery destination, and a delivery window entirely within my confirmed home availability.',
        'Wait for my approval of that actual cart and delivery window before payment. Planning approval is not purchase approval.',
        'After a successful order, return its retailer confirmation, actual items, total, and delivery window so I can record it in Sunday. Do not mark inventory received until I confirm delivery.']
    brief['message'] = '\n'.join(lines)
    store.put(db, 'shopping_brief', identifier, brief)
    return brief
