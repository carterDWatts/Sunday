"""Account-scoped speech for completed Sunday replies. No microphone audio is stored."""
import base64
import http.client
import json
import os
import re
import socket
from grocery import require


def spoken_chunks(text):
    text=re.sub(r'```[\s\S]*?```','',text)
    text=re.sub(r'!\[[^\]]*\]\([^)]*\)','',text)
    text=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',text)
    text=re.sub(r'https?://\S+','',text)
    text=re.sub(r'(?m)^\s*[#>*-]+\s*','',text)
    text=text.replace('**','').replace('`','')
    text=re.sub(r'\s+',' ',text).strip()
    chunks=[]
    while text:
        if len(text)<=240: chunks.append(text);break
        breaks=list(re.finditer(r'[.!?;] (?=[A-Z])',text[:240]))
        end=breaks[-1].end() if breaks else text.rfind(' ',0,240)
        if end<1:end=240
        chunks.append(text[:end].strip());text=text[end:].strip()
    return chunks


def synthesize(text,voice):
    conn=http.client.HTTPConnection('localhost',timeout=90)
    sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);sock.settimeout(90)
    try:
        sock.connect(os.getenv('SUNDAY_VOICE_SOCKET','/app/runtime/voice/tts.sock'));conn.sock=sock
        conn.request('POST','/speech',json.dumps({'text':text,'voice':voice}),{'Content-Type':'application/json'})
        response=conn.getresponse();audio=response.read(5_000_001)
        require(response.status==200 and 44<len(audio)<=5_000_000 and audio.startswith(b'RIFF'),'Voice is unavailable. Your reply is still in chat.')
        return base64.b64encode(audio).decode()
    finally:conn.close();sock.close()


def reply_audio(store,body):
    turn_id=body.get('turn_id');index=body.get('index',0)
    require(isinstance(turn_id,str) and 0<len(turn_id)<=100,'Choose a reply')
    require(type(index) is int and 0<=index<200,'Invalid speech segment')
    with store.connection() as db:
        turn=next((row for row in store.all(db,'chat_turn') if row['id']==turn_id),None)
    require(turn and turn.get('status')=='complete' and not turn.get('save_error'),'That reply is not ready to read')
    chunks=spoken_chunks(turn.get('assistant',''))
    require(index<len(chunks),'No speech at this position')
    theme=store.dispatch('status',{})['settings'].get('theme')
    voice='stuart_bell' if theme=='evil-winter' else 'michael'
    return {'audio':synthesize(chunks[index],voice),'text':chunks[index],'index':index,'last':index==len(chunks)-1,'voice':voice}
