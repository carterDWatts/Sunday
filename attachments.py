"""Private, bounded raster attachments; never accept paths or remote URLs."""
import base64,hashlib

def decode(value):
 from grocery import require
 require(isinstance(value,dict) and value.get('mime') in ('image/jpeg','image/png','application/pdf'),'Use a JPEG or PNG photo')
 encoded=value.get('data');require(isinstance(encoded,str) and len(encoded)<=(14000000 if value['mime']=='application/pdf' else 2800000),'Photo must be under 2 MB')
 try:raw=base64.b64decode(encoded,validate=True)
 except Exception:raise ValueError('Invalid photo data')
 require(0<len(raw)<=(10000000 if value['mime']=='application/pdf' else 2000000),'Photo must be under 2 MB')
 require(raw.startswith(b'%PDF-') if value['mime']=='application/pdf' else raw.startswith(b'\xff\xd8\xff') if value['mime']=='image/jpeg' else raw.startswith(b'\x89PNG\r\n\x1a\n'),'Invalid attachment format')
 return raw

def upload(store,value):
 raw=decode(value);aid=('pdf-' if value['mime']=='application/pdf' else '')+hashlib.sha256(raw).hexdigest()
 pages=[]
 if value['mime']=='application/pdf':
  import pymupdf
  from grocery import require
  with pymupdf.open(stream=raw,filetype='pdf') as doc:
   require(not doc.needs_pass,'Unlock the PDF before uploading it')
   require(0<len(doc)<=12,'Attach a PDF with 1–12 pages')
   for page in doc:
    require(page.rect.width>0 and page.rect.height>0,'Invalid PDF page')
    scale=min(2,1600/max(page.rect.width,page.rect.height))
    pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
    encoded=base64.b64encode(pix.tobytes('jpeg',jpg_quality=80)).decode()
    require(len(encoded)<=2666664,'PDF page is too detailed; reduce its size')
    pages.append({'mime':'image/jpeg','data':encoded})
 with store.connection() as db:
  store.put(db,'chat_attachment',aid,{'id':aid,'mime':value['mime'],'data':value['data'],'pages':pages});db.commit()
 return {'id':aid}

def get(store,ids):
 from grocery import require
 require(isinstance(ids,list) and len(ids)<=3 and all(isinstance(i,str) for i in ids),'Attach up to three photos')
 with store.connection() as db:rows=[store.get(db,'chat_attachment',i) for i in ids]
 require(all(rows),'Photo unavailable in this account')
 return rows

def model_images(rows):
 from grocery import require
 result=[]
 for row in rows:
  result.extend(row.get('pages',[]) if row['mime']=='application/pdf' else [row])
 require(len(result)<=12,'Attach no more than 12 pages or images in one message')
 return result
