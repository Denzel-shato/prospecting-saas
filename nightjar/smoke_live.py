from playwright.sync_api import sync_playwright
from pathlib import Path
from base64 import b64encode,b64decode
import json
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=__import__('os').getenv('CHROMIUM'),args=['--no-sandbox','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
 page=browser.new_page()
 page.set_default_timeout(4500)
 page.on("pageerror",lambda e:print(e))
 page.add_init_script("""localStorage.setItem('pr.intro','off');const gum=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=async x=>window.stream=await gum(x);""")
 html=Path('dist/index.html').read_text().replace('<head>','<head><meta name="nightjar-server" content="1">')
 page.route('http://127.0.0.1:8765/',lambda r:r.fulfill(body=html,content_type="text/html"))
 page.route('**/api/workspace',lambda r:r.fulfill(json=dict(activity=[],batches=[],rev=0,edits={})))
 page.route('**/api/spectre/live',lambda r:r.fulfill(json=dict(token="auth_tokens/test",model="gemini-live-1")))
 page.route('**/api/mail',lambda r:r.fulfill(json=dict(conversations=[])))
 frames=[];tools=[];sockets=[]
 def socket(ws):
  sockets.append(ws)
  def receive(data):
   msg=json.loads(data)
   if 'setup' in msg:
    ws.send('{"setupComplete":{}}')
   elif 'realtimeInput' in msg:
    frames.append(b64decode(msg['realtimeInput']['audio']['data']))
    if len(frames)==4:
     ws.send(json.dumps({"toolCall":{"functionCalls":[{"name":"inspect","args":{"query":"open outbox"},"id":"1"}]}}))
   elif 'toolResponse' in msg:
    tools.append(msg)
    ws.send(json.dumps({"serverContent":{"inputTranscription":{"text":"Open outbox"},"outputTranscription":{"text":"Opening Outbox"},"modelTurn":{"parts":[{"inlineData":{"data":b64encode(bytes(96000)).decode()}}]}}}).encode())
  ws.on_message(receive)
 page.route_web_socket('wss://generativelanguage.googleapis.com/**',socket)
 page.goto("http://127.0.0.1:8765/")
 page.locator('.summon').first.click()
 page.get_by_title('Start voice').click()
 page.wait_for_timeout(1200)
 print(page.locator('.spectre').inner_text(),len(frames),tools)
 assert any(any(f) for f in frames) and all(len(f)==2048 for f in frames)
 assert tools and "Opening outbox" in str(tools)
 sockets[0].send('{"serverContent":{"interrupted":true}}')
 page.wait_for_timeout(120)
 assert "Listening" in page.locator('.spectre').inner_text()
 page.get_by_title("Stop Gemini Live").click()
 assert page.evaluate('stream.getTracks()[0].readyState')=='ended'
 page.wait_for_timeout(250);browser.close()
 print("PASS")
