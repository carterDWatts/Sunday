import json
from datetime import date
import tempfile
import unittest
from pathlib import Path

from account_workspace import schema_summary
from chat_data import lookup
from grocery import Store, Invalid
from nutrition_audit import audit


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=Store(Path(temp.name)/'synthetic.sqlite')

    def test_new_columns_tables_and_document_kinds_are_immediately_queryable(self):
        with self.store.connection() as db:
            db.executescript("""CREATE TABLE race_splits(id TEXT PRIMARY KEY,seconds REAL);
                INSERT INTO race_splits VALUES('first',51);
                ALTER TABLE daily_metrics ADD COLUMN readiness INTEGER;
                INSERT INTO daily_metrics(day,readiness) VALUES('2022-02-22',88);
                CREATE TABLE web_sessions(secret TEXT);
                INSERT INTO web_sessions VALUES('not-for-chat');""")
            self.store.put(db,'training_block','a',{'race':'first'})
            self.store.put(db,'future_private','token',{'race':'not-for-chat'})
            self.store.put(db,'_account_sql_changes','a',{'data':'not-for-chat'})
            db.commit()
            schema=schema_summary(db)
        self.assertIn('race_splits',schema['tables'])
        self.assertIn('readiness',schema['tables']['daily_metrics'])
        self.assertIn('training_block',schema['record_kinds'])
        self.assertNotIn('future_private',schema['record_kinds'])
        rows,ddl,records=lookup(self.store,[
            """SELECT seconds, readiness FROM race_splits r JOIN records d
               ON json_extract(d.body,'$.race')=r.id CROSS JOIN daily_metrics""",
            "SELECT name FROM account_schema WHERE name IN ('race_splits','web_sessions')",
            "SELECT * FROM records"])
        self.assertEqual(rows['rows'],[(51,88)])
        self.assertEqual(ddl['rows'],[('race_splits',)])
        self.assertNotIn('not-for-chat',str(records))

    def test_frozen_source_difference_vs_drift_and_a_later_correction(self):
        day='2021-01-01'
        def num(n):
            return {'effectiveValue':{'numberValue':n}}
        sheet={'sheets':[{'data':[{'startRow':1,'rowData':[{'values':[
            num((date.fromisoformat(day)-date(1899,12,30)).days),{},{},{},num(600),num(38)]}]}]}]}
        with self.store.connection() as db:
            db.execute("INSERT INTO source_workbooks VALUES('w','Test','local','now','{}','file')")
            for name,number in [('Daily',1),('Meals',2)]:
                db.execute("INSERT INTO source_tabs VALUES(?,'w',?,?,?,1,0,'digest')",
                           (name,name,number,json.dumps(sheet)))
            db.execute("""INSERT INTO daily_metrics(day,calories,protein_g,baseline_calories,baseline_protein_g)
                          VALUES(?,1800,100,1800,100)""",(day,))
            db.execute("""INSERT INTO nutrition_entries(id,day,description,calories,protein_g,origin,included_in_imported_daily)
                          VALUES('first',?,'Lunch',600,38,'import',1)""",(day,))
            db.commit()
            entry=dict(db.execute('SELECT * FROM nutrition_entries').fetchone())
        self.store.dispatch('nutrition_edit',{'request_id':'correct','id':'first','expected_entry':entry,'calories':650})
        with self.store.connection() as db:
            item,=audit(db)
            self.assertEqual((item['status'],item['daily_calories'],item['difference_calories'],
                              item['difference_protein_g']),('imported_difference',1850,1200,62))
            db.execute('UPDATE daily_metrics SET calories=1750')
            db.commit()
        result,=lookup(self.store,['SELECT status,difference_calories,original_difference_calories FROM nutrition_reconciliation'])
        self.assertEqual(result['rows'],[('unreconciled',1100,1200)])

    def test_blank_days_zeros_missing_daily_and_unexplained_differences(self):
        with self.store.connection() as db:
            db.executescript("""INSERT INTO daily_metrics(day,calories) VALUES
                           ('2020-01-01',NULL),('2020-01-02',0),('2020-01-03',15);
                INSERT INTO nutrition_entries(id,day,description,calories,origin)
                   VALUES('x','2020-01-04','test',20,'app');""")
            self.assertEqual([r['status'] for r in audit(db)],['matched','unreconciled','missing_daily'])
