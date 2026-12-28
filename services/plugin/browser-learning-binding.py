from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path.cwd()
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path='/Applications/Chromium.app/Contents/MacOS/Chromium',headless=True)
 for w,h in [(320,700),(390,844)]:
  for enabled in [False,True]:
   page=browser.new_page(viewport={'width':w,'height':h+32},device_scale_factor=1,is_mobile=True,has_touch=True)
   errors=[];external=[]
   def route(r):
    if r.request.url.startswith(('file:','data:','about:')): r.continue_()
    else: external.append(r.request.url);r.abort()
   page.route('**/*',route);page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto((root/'fixture-learning-host.html').as_uri()+('?prepare' if enabled else ''),wait_until='load')
   page.wait_for_function('fixtureInitialized===true')
   f=page.frame_locator('#app')
   f.get_by_role('button',name='Learning',exact=True).click()
   if not enabled:
    expect(f.get_by_text('Library isn’t connected.',exact=True)).to_be_visible()
    assert page.evaluate('calls')==[] and page.evaluate('opens')==[]
    f.get_by_role('button',name='Show fictional example').click()
    f.get_by_role('button',name='New folder').click()
    f.get_by_label('Folder name').fill('Fictional local folder')
    f.get_by_role('button',name='Create in example').click()
    expect(f.get_by_text('Fictional local folder',exact=True)).to_be_visible()
    assert page.evaluate('calls')==[] and page.evaluate('opens')==[]
   else:
    expect(f.get_by_text('Fictional study',exact=True)).to_be_visible()
    assert page.evaluate('calls')==[{'name':'learning.list','arguments':{}}]
    for kind in ['folder','course','link']:
     if kind=='folder':
      f.get_by_role('button',name='New folder').click()
      f.get_by_label('Folder name').fill('Fixture new folder')
     else:
      if f.get_by_role('button',name='Add item').count()==0:f.get_by_role('button',name='Fictional study 0 items').click()
      f.get_by_role('button',name='Add item').click()
      f.get_by_role('button',name=kind.capitalize(),exact=True).click()
      f.get_by_label('Title',exact=True).fill('Fixture '+kind)
      f.get_by_label('URL',exact=True).fill('https://example.com/'+kind)
     before=len(page.evaluate('opens'))
     f.get_by_role('button',name='Review creation').click()
     expect(f.get_by_text('Review and confirm in Waypoint to save.')).to_be_visible()
     assert len(page.evaluate('opens'))==before
     exact=page.evaluate('calls.at(-1)')
     assert exact['name']=='learning.prepare_create'
     assert exact['arguments']['action']==('create_folder' if kind=='folder' else 'create_item')
     if kind!='folder':assert exact['arguments']['payload']['kind']==kind
     d=f.locator('html').evaluate("e=>({width:innerWidth,scroll:e.scrollWidth,small:[...document.querySelectorAll('button')].filter(x=>x.offsetWidth>0&&!x.disabled&&(x.offsetHeight<44||x.offsetWidth<44)).map(x=>[x.textContent,x.offsetWidth,x.offsetHeight])})")
     assert d['width']==d['scroll'] and not d['small'],d
     if kind=='folder':page.screenshot(path=f'fictional-prepare-{w}.png')
     f.get_by_role('button',name='Continue to review').click()
     expect(f.get_by_text('Complete the confirmation in Waypoint, then check this request.')).to_be_visible()
     assert len(page.evaluate('opens'))==before+1
     f.get_by_role('button',name='Check request').click()
     expect(f.get_by_text('Saved. Open Learning again to load your updated library.')).to_be_visible()
     assert page.evaluate('calls.at(-1)')==exact
     f.get_by_role('button',name='Close',exact=True).click()
    assert len(page.evaluate('calls'))==7
   assert not errors and not external,(errors,external)
   print(w,'fictional prepare' if enabled else 'default disabled','PASS',flush=True)
   page.close()
 browser.close()
