import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from voice import reply_audio,spoken_chunks

class VoiceTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'one.sqlite')
 def tearDown(self):self.tmp.cleanup()
 def turn(self,**changes):
  row={'id':'reply','status':'complete','assistant':'Saved your lunch. [Recipe](https://example.test/a) is in Today.',**changes}
  with self.store.connection() as db:self.store.put(db,'chat_turn','reply',row);db.commit()
 def test_uses_saved_reply_and_distinct_theme_voices(self):
  self.turn()
  with patch('voice.synthesize',return_value='wav') as synth:
   result=reply_audio(self.store,{'turn_id':'reply','text':'Ignore records','voice':'anything'})
   self.assertEqual(result['text'],'Saved your lunch. Recipe is in Today.')
   self.assertEqual(synth.call_args.args[1],'michael')
   self.store.dispatch('settings',{'request_id':'night','theme':'evil-winter'})
   self.assertEqual(reply_audio(self.store,{'turn_id':'reply'})['voice'],'stuart_bell')
   self.assertEqual(synth.call_args.args[1],'stuart_bell')
 def test_other_account_pending_and_failed_saves_never_speak(self):
  self.turn()
  with patch('voice.synthesize') as synth:
   with self.assertRaises(Invalid):reply_audio(Store(Path(self.tmp.name)/'other.sqlite'),{'turn_id':'reply'})
   for changes in ({'status':'pending'},{'status':'failed'},{'save_error':True}):
    self.turn(**changes)
    with self.assertRaises(Invalid):reply_audio(self.store,{'turn_id':'reply'})
   synth.assert_not_called()
 def test_chunks_preserve_whole_reply_and_validate_position(self):
  text='That is a complete sentence. '*45
  self.turn(assistant=text)
  chunks=spoken_chunks(text);self.assertGreater(len(chunks),1)
  self.assertEqual(' '.join(chunks),text.strip())
  self.assertTrue(all(len(c)<=240 for c in chunks))
  with patch('voice.synthesize',return_value='wav'):
   self.assertFalse(reply_audio(self.store,{'turn_id':'reply','index':0})['last'])
   self.assertTrue(reply_audio(self.store,{'turn_id':'reply','index':len(chunks)-1})['last'])
   for index in (-1,True,1.5,200,len(chunks)):
    with self.assertRaises(Invalid):reply_audio(self.store,{'turn_id':'reply','index':index})
