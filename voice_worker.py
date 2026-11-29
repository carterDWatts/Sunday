"""Private Pocket TTS worker. Shares no account database with the model process."""
import http.server
import io
import json
import os
from pathlib import Path
import socketserver
import threading
import wave

LOCK=threading.Lock()
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        try:
            self.connection.settimeout(90)
            size=int(self.headers.get('Content-Length','0'))
            if self.path!='/speech' or not 0<size<4000:raise ValueError()
            body=json.loads(self.rfile.read(size));text=body.get('text');voice=body.get('voice')
            if not isinstance(text,str) or not 0<len(text)<=240 or voice not in self.server.voices:raise ValueError()
            if not LOCK.acquire(timeout=2):self.send_error(503);return
            try:
                audio=self.server.model.generate_audio(self.server.voices[voice],text,copy_state=True)
                pcm=(audio.detach().cpu().numpy().reshape(-1).clip(-1,1)*32767).astype('<i2').tobytes()
                output=io.BytesIO()
                with wave.open(output,'wb') as wav:
                    wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(self.server.model.sample_rate);wav.writeframes(pcm)
                result=output.getvalue()
            finally:LOCK.release()
            self.send_response(200);self.send_header('Content-Type','audio/wav');self.send_header('Content-Length',str(len(result)));self.end_headers();self.wfile.write(result)
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception:self.send_error(502,'Speech unavailable')

class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):daemon_threads=True

if __name__=='__main__':
    import torch
    from pocket_tts import TTSModel
    torch.set_num_threads(2)
    model=TTSModel.load_model(language='english_2026-04',temp=.3)
    voices={name:model.get_state_for_audio_prompt(name) for name in ('michael','stuart_bell')}
    model.generate_audio(voices['michael'],'Ready.',copy_state=True)
    path=Path(os.environ['SUNDAY_VOICE_SOCKET']);path.parent.mkdir(parents=True,exist_ok=True);path.unlink(missing_ok=True)
    with Server(str(path),Handler) as server:
        os.chmod(path,0o600);server.model=model;server.voices=voices
        print('Sunday speech ready',flush=True);server.serve_forever()
