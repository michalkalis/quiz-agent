import sys
from playwright.sync_api import sync_playwright
L,ex=sys.argv[1:3]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=ex);g=b.new_page(viewport={'width':1720,'height':914});g.on('pageerror',lambda e:print('ERR',e));g.goto(f'file://{L}/ui3.html')
    for d in sys.argv[4]:
        for k in map(int,sys.argv[3]):
            g.evaluate(f"show('{d}',{k})");g.wait_for_timeout(150);g.screenshot(path=f'{L}/out/u3{d}{k}.jpg',type='jpeg',quality=84)
    if sys.argv[4]=='A':
        g.set_viewport_size({'width':1240,'height':1040})
        for k in map(int,sys.argv[3]):
            g.evaluate(f'sheet({k})');g.wait_for_timeout(100);g.locator('.s').screenshot(path=f'{L}/out/s3_{k}.jpg',type='jpeg',quality=88)
    b.close()
