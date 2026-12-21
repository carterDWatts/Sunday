"""Measured health history for chat; blank imported calendar rows are not observations."""
from datetime import date, timedelta
import re
from nutrition_audit import audit

MEASUREMENTS = ('weight_lb', 'calories', 'protein_g', 'sleep_hours', 'energy')


def health_context(store, today, conversation=''):
    current = date.fromisoformat(today)
    cutoff = (current - timedelta(days=34)).isoformat()
    with store.connection() as db:
        db.execute('BEGIN')
        rows = [dict(r) for r in db.execute('SELECT * FROM daily_metrics WHERE day<=? ORDER BY day', (today,))]
        differences = [r for r in audit(db) if r['day'] <= today and r['status']!='matched']
    recorded = [r for r in rows if any(r.get(k) is not None for k in MEASUREMENTS) or r.get('notes')]
    by_day = {r['day']:r for r in recorded}
    weights = [{'day':r['day'], 'weight_lb':r['weight_lb']} for r in recorded if r['weight_lb'] is not None]
    coverage = {}
    for field in MEASUREMENTS:
        days = [r['day'] for r in recorded if r[field] is not None]
        if days:
            coverage[field] = {'first':days[0], 'last':days[-1], 'count':len(days)}
    wanted = set(re.findall(r'\b\d{4}-\d{2}-\d{2}\b', conversation))
    # Dates can be referenced conversationally without repeating the year.
    months = {name:i for i,name in enumerate(('january','february','march','april','may','june','july','august','september','october','november','december'), 1)}
    for month, day, year in re.findall(r'\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(20\d{2}))?\b', conversation):
        match = next((number for name,number in months.items() if name.startswith(month.lower())), None)
        if not match: continue
        try:
            target = date(int(year) if year else current.year, match, int(day))
            if not year and target > current: target = target.replace(year=target.year-1)
            wanted.add(target.isoformat())
        except ValueError: pass
    return {
        'recent_daily':[r for r in recorded if r['day'] >= cutoff],
        'intake_differences':{'count':len(differences),'latest':differences[-12:]},
        'weight_history':weights[-730:],
        'referenced_daily':[{'day':day,'record':by_day.get(day)} for day in sorted(wanted)[-30:]],
        'health_history_coverage':{'through':today,'recent_from':cutoff,'recorded_days':len(recorded),
            'all_time_by_field':coverage,
            'weight_count':len(weights),'weight_history_truncated':len(weights)>730,
            'latest_weight':weights[-1] if weights else None},
    }


HEALTH_HISTORY_PROMPT = """HEALTH HISTORY: recent_daily contains recorded observations through account today, not future calendar placeholders. weight_history contains actual dated daily scale readings. referenced_daily supplies existing records for dates mentioned in recent conversation. Use these before asking the user to repeat a measurement. Missing and zero are different. A missing record must not silently become a nearby day's record. These are separate source records, not joined, adjusted or inferred measurements. Dates and values in old replies are not authoritative when current saved records differ."""
