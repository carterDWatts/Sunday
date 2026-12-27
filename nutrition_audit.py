"""Compare cumulative days with itemized intake without fabricating food for a difference."""
import json
from collections import defaultdict
from domain import cell_value, sheet_date

TOLERANCE = 1e-6


def original_meals(db):
    """The frozen item rows survive later corrections and deletions in Sunday."""
    totals = defaultdict(lambda:[0.,0.])
    sources = db.execute("""SELECT snapshot_json FROM source_tabs WHERE title='Meals' AND
        workbook_id IN (SELECT workbook_id FROM source_tabs WHERE title='Daily')""").fetchall()
    if len(sources)!=1:
        return None
    try:
        blocks=json.loads(sources[0][0])['sheets'][0]['data']
        for block in blocks:
            for i,row in enumerate(block.get('rowData',[]),block.get('startRow',0)+1):
                cells=row.get('values',[])
                if i==1 or not cells or not cell_value(cells[0]):
                    continue
                key=sheet_date(cell_value(cells[0]))
                for index in (4,5):
                    value=cell_value(cells[index]) if index<len(cells) else None
                    totals[key][index-4]+=float(value or 0)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return None
    return totals


def audit(db):
    original=original_meals(db)
    rows=db.execute("""WITH items AS (
        SELECT day,count(*) AS n,sum(calories) AS cal,sum(protein_g) AS protein,
               sum(included_in_imported_daily) AS imported FROM nutrition_entries GROUP BY day
    ), days AS (SELECT day FROM daily_metrics UNION SELECT day FROM items)
    SELECT days.day,d.calories,d.protein_g,d.baseline_calories,d.baseline_protein_g,
           coalesce(n,0),cal,protein,imported
    FROM days LEFT JOIN daily_metrics d USING(day) LEFT JOIN items USING(day)
    WHERE d.calories IS NOT NULL OR d.protein_g IS NOT NULL OR n>0 ORDER BY days.day""")
    for day,cal,protein,base_c,base_p,n,items_c,items_p,imported in rows:
        diffs = [(a or 0)-(b or 0) for a,b in ((cal,items_c),(protein,items_p))]
        offsets = [None,None]
        if original is not None:
            offsets = [base-original[day][i] if base is not None else None
                       for i,base in enumerate((base_c,base_p))]
        missing = (cal is None and items_c is not None) or (protein is None and items_p is not None)
        if missing:
            status='missing_daily'
        elif any(abs(delta-(offset or 0))>TOLERANCE for delta,offset in zip(diffs,offsets)):
            status='unreconciled'
        elif any(abs(delta)>TOLERANCE for delta in diffs):
            status='imported_difference'
        else:
            status='matched'
        yield {'day':day,'daily_calories':cal,'daily_protein_g':protein,'item_count':n,
               'item_calories':items_c,'item_protein_g':items_p,
               'difference_calories':diffs[0],'difference_protein_g':diffs[1],
               'original_difference_calories':offsets[0],'original_difference_protein_g':offsets[1],
               'status':status}


def create_reconciliation(db, *, source=None):
    db.execute("""CREATE TABLE nutrition_reconciliation(day TEXT PRIMARY KEY, daily_calories REAL,
        daily_protein_g REAL, item_count INTEGER, item_calories REAL, item_protein_g REAL,
        difference_calories REAL, difference_protein_g REAL, original_difference_calories REAL,
        original_difference_protein_g REAL, status TEXT)""")
    db.executemany('INSERT INTO nutrition_reconciliation VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                   (tuple(row.values()) for row in audit(source if source is not None else db)))
