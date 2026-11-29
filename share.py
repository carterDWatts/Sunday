"""Share-sheet ingestion. A share credential can submit attachments, never read records."""
import hashlib
from attachments import decode,upload
from grocery import require

MESSAGE=''

def receive(store,account,jobs,body):
    raw=decode(body)
    require(body.get('mime') in ('image/jpeg','image/png'),'Share a screenshot or photo')
    # The same image retried from the share sheet is the same submission.
    rid='share:'+hashlib.sha256(raw).hexdigest()
    attachment=upload(store,body)
    result=jobs.enqueue(store,account,{'request_id':rid,'message':MESSAGE,'attachment_ids':[attachment['id']]},allow_queue=True)
    return {**result,'message':'Sent to Sunday. Your assistant will reply in chat.'}
