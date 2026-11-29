"""Provision a private retailer browser for one Sunday account; no purchases.
The WebDriver and login desktop bind to server loopback, never Funnel.
"""
import argparse,json,pathlib,re,subprocess,time,urllib.request
IMAGE='selenium/standalone-chromium@sha256:b211549a4c35f11826bc1a7559b9f23ff055198517f8cb7d49ef74df01c5e38d'
def main():
 p=argparse.ArgumentParser();p.add_argument('--account',required=True);p.add_argument('--driver-port',type=int,default=4445);p.add_argument('--desktop-port',type=int,default=7901);a=p.parse_args()
 if not re.fullmatch('[a-zA-Z0-9_-]{1,80}',a.account):raise SystemExit('Invalid account')
 root=pathlib.Path.home()/'sunday-shopping'/a.account;root.mkdir(parents=True,exist_ok=True);root.chmod(0o700)
 name='sunday-shopping-'+a.account
 if subprocess.run(['docker','inspect',name],capture_output=True).returncode!=0:
  subprocess.run(['docker','run','-d','--name',name,'--restart','unless-stopped','--shm-size','1g','--memory','2g','--cpus','2','--security-opt','no-new-privileges',
   '-p',f'127.0.0.1:{a.driver_port}:4444','-p',f'127.0.0.1:{a.desktop_port}:7900',
   '-e','SE_VNC_NO_PASSWORD=true','-e','SE_ENABLE_TRACING=false','-e','SE_NODE_SESSION_TIMEOUT=86400',
   '-e','SE_SCREEN_WIDTH=1280','-e','SE_SCREEN_HEIGHT=900',
   '--mount',f'type=volume,src={name}-profile,dst=/home/seluser/retailer-profile',IMAGE],check=True,capture_output=True)
 subprocess.run(['docker','exec','--user','root',name,'chown','1200:1201','/home/seluser/retailer-profile'],check=True)
 subprocess.run(['docker','exec','--user','root',name,'chmod','700','/home/seluser/retailer-profile'],check=True)
 for _ in range(30):
  try:
   with urllib.request.urlopen(f'http://127.0.0.1:{a.driver_port}/status',timeout=3) as response:
    if json.load(response)['value']['ready']:break
  except Exception:pass
  time.sleep(1)
 else:raise SystemExit('Browser not ready or already has an active session')
 payload={'capabilities':{'alwaysMatch':{'browserName':'chrome','goog:chromeOptions':{'args':['--user-data-dir=/home/seluser/retailer-profile','--window-size=1280,900']}}}}
 request=urllib.request.Request(f'http://127.0.0.1:{a.driver_port}/session',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(request,timeout=60) as response:session=json.load(response)['value']
 config={'account':a.account,'container':name,'driver_port':a.driver_port,'desktop_port':a.desktop_port,'session_id':session['sessionId'],'checkout_enabled':False}
 (root/'browser.json').write_text(json.dumps(config));(root/'browser.json').chmod(0o600)
 print('Private browser ready. Retailer sign-in and shopping integration are not yet verified.')
if __name__=='__main__':main()
