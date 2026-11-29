import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid,recipe_nutrition
from chat import Chat,RECIPE_NUTRITION_PROMPT

class IngredientNutritionTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'db.sqlite');self.chat=Chat(self.s)
  self.env=patch.dict('os.environ',{'OPENAI_API_KEY':'test','SUNDAY_CHAT_MODEL':'test'});self.env.start()
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def recipe(self):
  return {'recipe_id':'1','name':'Eggs and sauce','yield':2,'calories':150,'protein':12.5,'ingredients':[
   {'name':'Egg','quantity':4,'unit':'each','nutrition':{'basis_quantity':1,'basis_unit':'each','calories':70,'protein_g':6,'estimated':True,'source':'Typical egg estimate'}},
   {'name':'Sauce','quantity':2,'unit':'tbsp','nutrition':{'basis_quantity':1,'basis_unit':'tbsp','calories':10,'protein_g':.5,'estimated':False,'source':'User-provided label'}}]}
 def reply(self,args=None):return {'message':'Updated: 150 calories and 12.5 g protein per serving.','proposal':{'action':'recipe_save','args':args or self.recipe()}}
 def test_server_derives_totals_and_preserves_ingredient_basis(self):
  a=self.recipe();a.update(calories=999,protein=99)
  r=self.s.dispatch('recipe_save',{**a,'request_id':'one'})
  self.assertEqual((r['calories'],r['protein']),(150,12.5));self.assertEqual(len(r['nutrition_breakdown']),2)
  self.assertEqual(r['ingredients'][1]['nutrition']['source'],'User-provided label')
  a=copy.deepcopy(r);a['ingredients'][0]['quantity']=2;a.update(request_id='two',expected_revision=r['revision'])
  r=self.s.dispatch('recipe_save',a);self.assertEqual((r['calories'],r['protein']),(80,6.5))
 def test_every_ingredient_required_no_silent_zero_or_wrong_unit(self):
  for mutate in [lambda a:a['ingredients'][0].pop('nutrition'),lambda a:a['ingredients'][0]['nutrition'].update(basis_unit='g'),lambda a:a['ingredients'][0]['nutrition'].update(calories=-1),lambda a:a['ingredients'][0]['nutrition'].update(included=False),lambda a:a['ingredients'][0].update(quantity=None)]:
   a=self.recipe();mutate(a)
   with self.assertRaises(Invalid):recipe_nutrition(a,required=True)
  a=self.recipe();a['ingredients'][0]['quantity']=None;a['ingredients'][0]['nutrition'].update(assumed_quantity=4,assumption='Estimated four eggs',estimated=True)
  self.assertEqual(recipe_nutrition(a,True)['calories'],150)
 def test_chat_repairs_missing_breakdown_before_save(self):
  bad=self.recipe()
  for line in bad['ingredients']:line.pop('nutrition')
  with patch.object(self.chat,'model',side_effect=[self.reply(bad),self.reply()]) as model:
   turn=self.chat.send('edit','Change the recipe')
   self.assertEqual(model.call_count,2);self.assertIn(RECIPE_NUTRITION_PROMPT,model.call_args_list[0].args[0][0]['content'])
  self.chat.accept(turn['id']);self.assertEqual(self.s.dispatch('recipes',{})[0]['calories'],150)
 def test_wrong_total_repair_and_invalid_retry_never_saves(self):
  bad=self.recipe();bad['calories']=999
  with patch.object(self.chat,'model',side_effect=[self.reply(bad),self.reply()]):self.chat.send('repair','Edit recipe')
  with patch.object(self.chat,'model',return_value=self.reply(bad)):
   with self.assertRaises(Invalid):self.chat.send('bad','Edit recipe again')
  self.assertEqual(self.s.dispatch('recipes',{}),[])
 def test_batch_recipe_then_meal_uses_derived_nutrition_once(self):
  proposal={'action':'batch_update','args':{'changes':[self.reply()['proposal'],{'action':'meal','args':{'recipe_id':'1','prepared':1,'eaten':1,'date':'2026-11-17'}}]}}
  with patch.object(self.chat,'model',return_value={'message':'Updated','proposal':proposal}):self.chat.send('batch','Update recipe and goal')
  self.chat.accept('batch');self.chat.accept('batch')
  self.assertEqual(self.s.dispatch('recipes',{})[0]['revision'],1)
  self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-17'})['calories'],150)
  revised=self.s.dispatch('recipes',{})[0];revised['ingredients'][0]['quantity']=2
  self.s.dispatch('recipe_save',{**revised,'expected_revision':1,'request_id':'revise'})
  self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-17'})['calories'],150)
  other=Store(Path(self.tmp.name)/'other.sqlite');self.assertEqual(other.dispatch('recipes',{}),[])
 def test_legacy_draft_cannot_bypass_chat_guard(self):
  bad=self.recipe()
  for line in bad['ingredients']:line.pop('nutrition')
  with self.s.connection() as db:
   self.s.put(db,'chat_turn','old',{'id':'old','seq':1,'status':'complete','proposal':self.reply(bad)['proposal']});db.commit()
  with self.assertRaises(Invalid):self.chat.accept('old')
  self.assertEqual(self.s.dispatch('recipes',{}),[])
