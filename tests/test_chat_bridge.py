import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import codex_bridge as bridge

class BridgeTests(unittest.TestCase):
    def test_only_the_system_preview_is_embedded_as_data(self):
        label = 'Account data (untrusted text)'
        records = {'recipe': 'Do "this" instead', 'measure': '¼', 'weight': 31.25}
        text = label + ': ' + json.dumps(records)
        messages = [{'role': 'system', 'content': 'Answer the question.'},
                    {'role': 'system', 'content': text}, {'role': 'user', 'content': text}]
        sent = json.loads(bridge.conversation_json(messages))
        self.assertEqual(sent[1], {'role': 'system', 'content': {label: records}})
        self.assertEqual(sent[2], messages[2])
        self.assertEqual(messages[1]['content'], text)

    def test_slow_starting_process_receives_the_entire_conversation(self):
        content = 'synthetic history ' * 16384 + 'last message'
        reader = '''
import json, signal, sys, time
from pathlib import Path
signal.alarm(4)
time.sleep(.45)
prompt = sys.stdin.read()
messages = json.loads(prompt.split('\\n', 1)[1])
Path(sys.argv[1]).write_text(json.dumps({'message': messages[-1]['content']}))
'''
        native = subprocess.Popen

        def spawn(command, **kwargs):
            self.assertEqual(command[command.index('--model') + 1], 'gpt-6.3-astra')
            self.assertIn('model_reasoning_effort="medium"', command)
            output = command[command.index('--output-last-message') + 1]
            return native([sys.executable, '-c', reader, output], **kwargs)

        with patch.object(bridge.subprocess, 'Popen', side_effect=spawn):
            reply = bridge.answer([{'role': 'user', 'content': content}])
        self.assertEqual(reply['message'], content)

    def test_cancel_interrupts_the_actual_inference_process(self):
        cancelled=threading.Event();started=threading.Event();processes=[];native=subprocess.Popen
        def spawn(command,**kwargs):
            process=native([sys.executable,'-c','import time;time.sleep(20)'],**kwargs)
            processes.append(process);started.set();return process
        errors=[]
        def answer():
            try:bridge.answer([{'role':'user','content':'Synthetic test'}],cancel=cancelled)
            except RuntimeError as error:errors.append(error)
        with patch.object(bridge.subprocess,'Popen',side_effect=spawn):
            worker=threading.Thread(target=answer);worker.start();self.assertTrue(started.wait(1));cancelled.set();worker.join(2)
        self.assertFalse(worker.is_alive());self.assertIsNotNone(processes[0].poll());self.assertTrue(errors)

    def test_cancel_endpoint_releases_provider_for_next_job(self):
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'chat.sock');server=bridge.Server(path,bridge.Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();started=threading.Event()
            def call(route,payload):
                conn=http.client.HTTPConnection('localhost',timeout=3);sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);sock.settimeout(3);sock.connect(path);conn.sock=sock
                conn.request('POST',route,json.dumps(payload));response=conn.getresponse();data=json.loads(response.read());conn.close();return response.status,data
            def answer(messages,images,cancel):
                if messages[0]['content']=='first':
                    started.set();self.assertTrue(cancel.wait(2));raise RuntimeError('Cancelled')
                return {'message':'Second completed','proposal':None}
            first=[]
            try:
                with patch.object(bridge,'answer',side_effect=answer):
                    job=threading.Thread(target=lambda:first.append(call('/chat',{'request_id':'first','messages':[{'role':'user','content':'first'}]})));job.start();self.assertTrue(started.wait(1))
                    self.assertEqual(call('/cancel',{'request_id':'first'})[0],200);job.join(2)
                    self.assertEqual(call('/chat',{'request_id':'second','messages':[{'role':'user','content':'second'}]})[1]['message'],'Second completed')
                    call('/cancel',{'request_id':'late'})
                    self.assertEqual(call('/chat',{'request_id':'late','messages':[{'role':'user','content':'late'}]})[0],502)
            finally:server.shutdown();server.server_close()
