"""Generic edits are staged, explicitly approved, and reversible in the same account."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from account_changes import stage, commit, JOURNAL
from chat import Chat
from chat_data import lookup
from grocery import Store, Invalid


class AccountChangesTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=Store(Path(temp.name)/'account.sqlite')
        self.other=Store(Path(temp.name)/'other.sqlite')
        self.chat=Chat(self.store,'local')
        self.enterContext(patch.object(self.chat,'connection',return_value={'provider':'test'}))
        self.store.dispatch('settings',{'chat_auto_save':True,'request_id':'settings'})
        with self.store.connection() as db:
            db.executescript("""CREATE TABLE intervals(id TEXT PRIMARY KEY, seconds REAL CHECK(seconds>0), label TEXT);
                CREATE TABLE web_sessions(id TEXT PRIMARY KEY);
                INSERT INTO web_sessions VALUES('private');
                INSERT INTO intervals VALUES('old',30,'Warmup'),('next',40,'Fast');
                INSERT INTO daily_metrics(day,calories,protein_g) VALUES('2020-08-10',1800,100);
                INSERT INTO nutrition_entries(id,day,description,calories,protein_g,origin)
                VALUES('lunch','2020-08-10','Soup',400,25,'app');""")
            self.store.put(db,'custom_activity','visit',{'id':'visit','timing':{'intervals':[10,20]},'revision':4})
            db.commit()

    def propose(self,*statements,key='sql'):
        result={'message':'Review changes.', 'proposal':{'action':'account_sql','args':{'statements':list(statements)}}}
        with patch.object(self.chat,'model',return_value=result):
            return self.chat.send(key,'Correct the rows I selected.')

    def read(self,sql):
        with self.store.connection() as db:
            return [tuple(row) for row in db.execute(sql)]

    def test_arbitrary_schema_join_update_delete_insert_json_and_undo(self):
        before=self.read('SELECT * FROM intervals ORDER BY rowid')
        row=self.propose("""WITH adjustments AS (SELECT json_extract(body,'$.timing.intervals[1]') n
                           FROM records WHERE kind='custom_activity')
                           UPDATE intervals SET seconds=seconds+(SELECT n FROM adjustments) WHERE id='next'""",
                         "DELETE FROM intervals WHERE label='Warmup'",
                         "INSERT INTO intervals SELECT 'cool',seconds/2,'Cooldown' FROM intervals",
                         """UPDATE records SET body=json_set(body,'$.timing.intervals[1]',(SELECT seconds
                            FROM intervals WHERE id='next')) WHERE kind='custom_activity'""")
        self.assertFalse(row.get('saved'))
        self.assertEqual(row['proposal']['args']['count'],4)
        self.assertEqual(self.read('SELECT * FROM intervals ORDER BY rowid'),before)
        self.assertNotIn('DELETE FROM',json.dumps(self.chat.history()))
        with self.assertRaises(Invalid):
            self.chat.accept('sql',automatic=True)
        with self.assertRaises(Invalid):
            commit(self.other,'sql')
        for _ in range(2):
            self.assertTrue(self.chat.accept('sql')['saved'])
        self.assertEqual(self.read('SELECT seconds FROM intervals ORDER BY seconds'),[(30,),(60,)])
        with self.store.connection() as db:
            record=self.store.get(db,'custom_activity','visit')
            self.assertEqual(record['timing']['intervals'],[10,60])
            self.assertEqual(record['revision'],5)
            self.assertTrue(self.store.get(db,JOURNAL,'sql')['applied_at'])
        for _ in range(2):
            self.assertTrue(commit(self.store,'sql',undo=True)['undone'])
        self.assertEqual(self.read('SELECT * FROM intervals ORDER BY rowid'),before)
        self.assertTrue(self.chat.accept('sql')['undone'])
        self.assertEqual(self.read('SELECT * FROM intervals ORDER BY rowid'),before)

    def test_stale_row_blocks_save_and_stale_undo_never_overwrites_newer_work(self):
        self.propose("UPDATE intervals SET seconds=seconds+1")
        with self.store.connection() as db:
            db.execute("UPDATE intervals SET seconds=90 WHERE id='next'")
            db.commit()
        with self.assertRaises(Invalid):
            self.chat.accept('sql')
        self.assertEqual(self.read('SELECT seconds FROM intervals ORDER BY seconds'),[(30,),(90,)])
        self.propose("UPDATE intervals SET seconds=seconds+1",key='retry')
        self.chat.accept('retry')
        with self.store.connection() as db:
            db.execute("UPDATE intervals SET seconds=100 WHERE id='next'")
            db.commit()
        with self.assertRaises(Invalid):
            commit(self.store,'retry',undo=True)
        self.assertEqual(self.read('SELECT seconds FROM intervals ORDER BY seconds'),[(31,),(100,)])

    def test_commit_rolls_back_when_live_constraints_conflict(self):
        self.propose("DELETE FROM intervals WHERE id='old'","INSERT INTO intervals VALUES('cool',15,'Cooldown')")
        with self.store.connection() as db:
            db.execute("CREATE UNIQUE INDEX unique_label ON intervals(label)")
            db.execute("UPDATE intervals SET label='Cooldown' WHERE id='next'")
            db.commit()
        with self.assertRaises(Invalid):
            self.chat.accept('sql')
        self.assertEqual(self.read('SELECT count(*) FROM intervals WHERE id="old"'),[(1,)])

    def test_large_set_based_edits_do_not_have_a_named_batch_limit(self):
        self.propose("""WITH RECURSIVE series(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM series WHERE x<80)
                    INSERT INTO intervals SELECT 'lap'||x,x,'Lap' FROM series""")
        self.assertEqual(self.chat.accept('sql')['result']['saved_count'],80)
        commit(self.store,'sql',undo=True)
        self.assertEqual(self.read('SELECT count(*) FROM intervals'),[(2,)])

    def test_nutrition_delta_preserves_unitemized_history_and_matches_on_undo(self):
        self.propose("UPDATE nutrition_entries SET carbs_g=42, calories=350, protein_g=24 WHERE id='lunch'")
        self.chat.accept('sql')
        self.assertEqual(self.read('SELECT calories,protein_g FROM daily_metrics'),[(1750,99)])
        self.assertEqual(self.read('SELECT carbs_g,revision FROM nutrition_entries'),[(42,2)])
        commit(self.store,'sql',undo=True)
        self.assertEqual(self.read('SELECT calories,protein_g FROM daily_metrics'),[(1800,100)])
        self.assertEqual(self.read('SELECT carbs_g,revision FROM nutrition_entries'),[(None,1)])

    def test_moving_food_reconciles_both_days_and_undo_preserves_unrelated_changes(self):
        self.propose("UPDATE nutrition_entries SET day='2020-08-11' WHERE id='lunch'")
        self.chat.accept('sql')
        self.assertEqual(self.read('SELECT calories,protein_g FROM daily_metrics ORDER BY day'),[(1400,75),(400,25)])
        self.store.dispatch('daily_update',{'request_id':'extra','date':'2020-08-12','weight_lb':170})
        commit(self.store,'sql',undo=True)
        self.assertEqual(self.read('SELECT calories,weight_lb FROM daily_metrics ORDER BY day'),[(1800,None),(None,170)])

    def test_no_access_to_control_state_ddl_unsafe_functions_or_invalid_writes(self):
        for statement in ["DELETE FROM web_sessions","DELETE FROM requests","DROP TABLE intervals",
                          "ATTACH ':memory:' AS other","PRAGMA writable_schema=ON","COMMIT",
                          "INSERT INTO records VALUES('chat_job','injected','{}')",
                          "INSERT INTO records VALUES('_account_sql_changes','sql','{}')",
                          "INSERT INTO records VALUES('bodyspec_private','tokens','{}')",
                          "UPDATE records SET body='{}' WHERE kind='meta'",
                          "DELETE FROM source_tabs","UPDATE intervals SET seconds=-1",
                          "UPDATE intervals SET seconds=1e500",
                          "UPDATE records SET body='no json' WHERE kind='custom_activity'",
                          """INSERT INTO records VALUES('recipe','bad','{"unexpected":1}')""",
                          "UPDATE nutrition_entries SET protein_g=-2",
                          "UPDATE intervals SET label=load_extension('bad')"]:
            with self.subTest(statement=statement),self.assertRaises(Invalid):
                stage(self.store,{'statements':["DELETE FROM intervals WHERE id='old'",statement]})
        self.assertEqual(self.read('SELECT count(*) FROM intervals'),[(2,)])
        self.assertEqual(self.read('SELECT * FROM web_sessions'),[('private',)])

    def test_repair_and_superseded_drafts(self):
        def proposal(statement):
            return {'message':'Preview','proposal':{'action':'account_sql','args':{'statements':[statement]}}}
        with patch.object(self.chat,'model',side_effect=[
                proposal('UPDATE intervals SET nope=45'),proposal('UPDATE intervals SET seconds=45')]) as model:
            row=self.chat.send('old','Set intervals to 45 seconds.')
        self.assertIn('no such column',model.call_args.args[0][-1]['content'])
        self.assertFalse(row.get('saved'))
        self.propose("UPDATE intervals SET seconds=55")
        with self.assertRaises(Invalid):
            self.chat.accept('old')
        self.assertEqual(self.read('SELECT seconds FROM intervals ORDER BY seconds'),[(30,),(40,)])
        self.assertEqual(lookup(self.store,["SELECT count(*) FROM records WHERE kind LIKE '_account_sql%'"])[0]['rows'],[(0,)])
