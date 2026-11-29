import unittest
from chat import Chat

class RecipeReceiptTest(unittest.TestCase):
 def row(self):
  return {'saved':True,'response_kind':'confirmation','proposal':{'action':'batch_update','args':{'changes':[{'action':'recipe_save','args':{'recipe_id':'19','name':'Quesadillas'}},{'action':'plan_slot','args':{'date':'2026-11-18','slot':'dinner','recipe_id':'19'}}]}},'result':{'results':[{'action':'recipe_save','result':{}},{'action':'plan_slot','result':{'meals':[{'date':'2026-11-18','slot':'dinner','recipe_id':'19','status':'planned','variation_id':'variation:abc','recipe_override':{'name':'One-tortilla quesadilla','calories':819,'protein':61.7}}]}}]}}
 def test_saved_variant_confirmation_is_one_sentence_without_repeated_details(self):
  receipt=Chat.recipe_confirmation(self.row())
  self.assertEqual(receipt,'Planned [One-tortilla quesadilla](variation:abc) for dinner.')
  self.assertNotIn('819',receipt);self.assertNotIn('protein',receipt)
 def test_explicit_answers_and_unrelated_changes_are_not_hidden(self):
  row=self.row();row['response_kind']='answer';self.assertIsNone(Chat.recipe_confirmation(row))
  row=self.row();row['saved']=False;self.assertIsNone(Chat.recipe_confirmation(row))
  row=self.row();row['proposal']['args']['changes'].append({'action':'nutrition_preferences','args':{'calorie_goal':2000}});self.assertIsNone(Chat.recipe_confirmation(row))
 def test_recipe_only_is_a_tappable_receipt(self):
  self.assertEqual(Chat.recipe_confirmation({'saved':True,'proposal':{'action':'recipe_save','args':{'recipe_id':'19','name':'Quesadilla'}}}),'Saved [Quesadilla](recipe:19).')
