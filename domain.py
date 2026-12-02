"""Independent application schema. Sheet coordinates are provenance, not primary keys."""
import json
from datetime import date, timedelta

SCHEMA = '''
CREATE TABLE IF NOT EXISTS import_runs (
 id TEXT PRIMARY KEY, imported_at TEXT NOT NULL, manifest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_workbooks (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, source_url TEXT NOT NULL,
 captured_at TEXT NOT NULL, metadata_json TEXT NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_tabs (
 id TEXT PRIMARY KEY, workbook_id TEXT NOT NULL REFERENCES source_workbooks(id),
 title TEXT NOT NULL, sheet_id INTEGER NOT NULL, snapshot_json TEXT NOT NULL,
 content_cells INTEGER NOT NULL, formula_cells INTEGER NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recipe_cards (
 id TEXT PRIMARY KEY, card_number INTEGER UNIQUE NOT NULL, title TEXT NOT NULL,
 yield_servings REAL NOT NULL, prep_time TEXT, calories_per_serving REAL,
 protein_per_serving REAL, ingredient_text TEXT, instructions TEXT, provenance TEXT);
CREATE TABLE IF NOT EXISTS ingredient_types (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, state TEXT, base_unit TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recipe_components (
 id TEXT PRIMARY KEY, recipe_id TEXT NOT NULL REFERENCES recipe_cards(id),
 ingredient_id TEXT NOT NULL REFERENCES ingredient_types(id), position INTEGER NOT NULL,
 quantity REAL, unit TEXT, preparation TEXT, optional INTEGER NOT NULL, notes TEXT, provenance TEXT);
CREATE TABLE IF NOT EXISTS recipe_steps (
 id TEXT PRIMARY KEY, recipe_id TEXT NOT NULL REFERENCES recipe_cards(id),
 position INTEGER NOT NULL, title TEXT, instruction TEXT NOT NULL, provenance TEXT);
CREATE TABLE IF NOT EXISTS daily_metrics (
 day TEXT PRIMARY KEY, weight_lb REAL, calories REAL, protein_g REAL,
 sleep_hours REAL, energy INTEGER, workout_code TEXT, notes TEXT,
 baseline_calories REAL, baseline_protein_g REAL, provenance TEXT,
 total_semantics TEXT NOT NULL DEFAULT 'reported cumulative; completeness unknown');
CREATE TABLE IF NOT EXISTS nutrition_entries (
 id TEXT PRIMARY KEY, day TEXT NOT NULL, time_text TEXT, description TEXT NOT NULL,
 quantity_text TEXT, calories REAL, protein_g REAL, carbs_g REAL, fat_g REAL,
 notes TEXT, recipe_id TEXT REFERENCES recipe_cards(id), event_id TEXT UNIQUE,
 origin TEXT NOT NULL, included_in_imported_daily INTEGER NOT NULL DEFAULT 0,
 revision INTEGER NOT NULL DEFAULT 1, provenance TEXT);
CREATE INDEX IF NOT EXISTS nutrition_day ON nutrition_entries(day);
CREATE TABLE IF NOT EXISTS workout_sessions (
 id TEXT PRIMARY KEY, day TEXT NOT NULL, original_id TEXT UNIQUE,
 activity TEXT NOT NULL, duration_minutes REAL, notes TEXT, source TEXT, provenance TEXT);
CREATE TABLE IF NOT EXISTS training_sets (
 id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES workout_sessions(id),
 day TEXT NOT NULL, exercise TEXT NOT NULL, set_number INTEGER, set_type TEXT,
 weight REAL, weight_unit TEXT, reps REAL, duration_seconds REAL,
 distance REAL, distance_unit TEXT, rpe REAL, notes TEXT, provenance TEXT);
CREATE TABLE IF NOT EXISTS body_scans (
 id TEXT PRIMARY KEY, day TEXT NOT NULL, time_text TEXT, location TEXT,
 total_mass_lb REAL, body_fat_fraction REAL, fat_mass_lb REAL, lean_mass_lb REAL,
 bone_mass_lb REAL, visceral_fat_lb REAL, visceral_volume_cm3 REAL, bmd_g_cm2 REAL,
 creatine_g_day REAL, creatine_changes TEXT, food_hydration TEXT, recent_exercise TEXT,
 notes TEXT, report_reference TEXT, provenance TEXT);
CREATE TABLE IF NOT EXISTS prediction_settings (
 id TEXT PRIMARY KEY, value REAL, unit TEXT, provenance TEXT);
CREATE TABLE IF NOT EXISTS prediction_records (
 id TEXT PRIMARY KEY, starting_day TEXT, ending_day TEXT, values_json TEXT NOT NULL,
 formulas_json TEXT NOT NULL, provenance TEXT);
CREATE TABLE IF NOT EXISTS reference_notes (
 id TEXT PRIMARY KEY, category TEXT NOT NULL, title TEXT, body TEXT, provenance TEXT);
CREATE TABLE IF NOT EXISTS historical_grocery_events (
 id TEXT PRIMARY KEY, original_id TEXT UNIQUE NOT NULL, day TEXT, recipe_number TEXT,
 prepared REAL, eaten REAL, calories REAL, protein_g REAL,
 stock_status TEXT, nutrition_status TEXT, snapshot_json TEXT NOT NULL, provenance TEXT);
CREATE TABLE IF NOT EXISTS historical_stock_changes (
 id TEXT PRIMARY KEY, original_id TEXT UNIQUE NOT NULL, original_event_id TEXT,
 original_item_id TEXT, day TEXT, kind TEXT, quantity_before REAL, delta REAL,
 unit TEXT, quantity_after REAL, status TEXT, notes TEXT, snapshot_json TEXT NOT NULL, provenance TEXT);
CREATE TABLE IF NOT EXISTS import_checks (
 name TEXT PRIMARY KEY, expected_json TEXT NOT NULL, actual_json TEXT NOT NULL, passed INTEGER NOT NULL);
'''


def ensure_schema(db):
    db.executescript(SCHEMA)


def cell_value(cell):
    value = cell.get('effectiveValue')
    if value is None:
        value = cell.get('userEnteredValue', {})
    for field in ('numberValue', 'stringValue', 'boolValue'):
        if field in value:
            return value[field]
    return None


def sheet_date(value):
    if value is None or value == '':
        return None
    if isinstance(value, (float, int)):
        return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
    return date.fromisoformat(str(value)[:10]).isoformat()


def apply_meal(db, event, previous=None):
    """New meal and Daily totals update with stock in the caller's transaction."""
    eid, day = event['event_id'], event['date']
    delta_kcal = event['calories'] - (previous['calories'] if previous else 0)
    delta_protein = event['protein'] - (previous['protein'] if previous else 0)
    if not event['eaten'] and not (previous or {}).get('eaten'):
        db.execute('DELETE FROM nutrition_entries WHERE id=?', ('meal:'+eid,))
        row = db.execute('SELECT calories,protein_g FROM daily_metrics WHERE day=?', (day,)).fetchone()
        return {'calories':row[0] if row else None,'protein_g':row[1] if row else None,'semantics':'no intake logged'}
    db.execute('INSERT OR IGNORE INTO daily_metrics(day) VALUES(?)', (day,))
    row = db.execute('SELECT calories,protein_g FROM daily_metrics WHERE day=?', (day,)).fetchone()
    kcal, protein = (row[0] or 0) + delta_kcal, (row[1] or 0) + delta_protein
    if min(kcal, protein) < -1e-8:
        raise ValueError('Correction would make the independent daily total negative')
    # A blank day becomes the sum of reported intake, never a claim the day is complete.
    db.execute('UPDATE daily_metrics SET calories=?,protein_g=? WHERE day=?', (kcal, protein, day))
    totals = {'calories':kcal,'protein_g':protein,'semantics':'reported cumulative; completeness unknown'}
    if not event['eaten']:
        db.execute('DELETE FROM nutrition_entries WHERE id=?', ('meal:'+eid,))
        return totals
    recipe_row = db.execute('SELECT id FROM recipe_cards WHERE card_number=?', (int(event['recipe_id']),)).fetchone()
    recipe_id = recipe_row[0] if recipe_row else None
    db.execute('''INSERT INTO nutrition_entries
        (id,day,description,quantity_text,calories,protein_g,notes,recipe_id,event_id,origin,revision)
        VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
        quantity_text=excluded.quantity_text, calories=excluded.calories,
        protein_g=excluded.protein_g, revision=excluded.revision''',
        ('meal:'+eid, day, event['recipe_snapshot']['name'], f"{event['eaten']:g} serving" + ("" if event["eaten"] == 1 else "s"),
         event['calories'],event['protein'],'Recipe estimate; recorded in independent database',
         recipe_id,eid,'app',event['revision']))
    return totals
