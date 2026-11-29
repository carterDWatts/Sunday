"""Measured health history for chat; blank imported calendar rows are not observations."""
from datetime import date, timedelta
import re

MEASUREMENTS = ('weight_lb', 'calories', 'protein_g', 'sleep_hours', 'energy')


def health_context(store, today, scans, conversation=''):
    current = date.fromisoformat(today)
    cutoff = (current - timedelta(days=34)).isoformat()
    with store.connection() as db:
        rows = [dict(r) for r in db.execute('SELECT * FROM daily_metrics WHERE day<=? ORDER BY day', (today,))]
    recorded = [r for r in rows if any(r.get(k) is not None for k in MEASUREMENTS) or r.get('notes')]
    by_day = {r['day']:r for r in recorded}
    weights = [{'day':r['day'], 'weight_lb':r['weight_lb']} for r in recorded if r['weight_lb'] is not None]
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
    pairs = [{'scan_id':s['id'], 'day':s['day'], 'daily':by_day.get(s['day']),
              'scan_weight_lb':s.get('total_mass_lb')} for s in scans if s['day'] <= today]
    return {
        'recent_daily':[r for r in recorded if r['day'] >= cutoff],
        'weight_history':weights[-730:],
        'scan_daily_pairs':pairs,
        'referenced_daily':[{'day':day,'record':by_day.get(day)} for day in sorted(wanted)[-30:]],
        'health_history_coverage':{'through':today,'recent_from':cutoff,'recorded_days':len(recorded),
            'weight_count':len(weights),'weight_history_truncated':len(weights)>730,
            'latest_weight':weights[-1] if weights else None},
    }


HEALTH_HISTORY_PROMPT = """HEALTH HISTORY: recent_daily contains recorded observations through account today, not future calendar placeholders. weight_history contains actual daily scale readings; scan_daily_pairs explicitly joins each scan to its same-day daily record, including older scans outside recent_daily. referenced_daily supplies dates mentioned in recent conversation. Use these before asking the user to repeat a measurement. Missing and zero are different. A missing same-day weight must not silently become a nearby day's weight. Daily weights and DXA total mass are distinct measurements; honor the user's stated fasted-morning weighing convention without attributing the entire difference to fat or muscle. For a requested hypothetical adjustment, name the measurement and assumption used; never rewrite a scan or daily log to make them agree. DXA non-fat mass includes more than muscle. Dates in old replies are not authoritative when current saved records differ."""
