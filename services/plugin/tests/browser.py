from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent
url=(root/'fixture-host.html').as_uri()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless=True)
 for w,h in [(320,700),(390,844)]:
  ctx=b.new_context(viewport={'width':w,'height':h},is_mobile=True,has_touch=True,device_scale_factor=1)
  page=ctx.new_page();page.set_default_timeout(6000);page.route('http**://**',lambda route:route.abort());page.goto(url);f=page.frame_locator('iframe')
  def bounds(selector):
   assert f.locator('body').evaluate("b=>document.documentElement.scrollWidth===document.documentElement.clientWidth")
   assert f.locator(selector).evaluate_all("rows=>rows.filter(x=>x.getClientRects().length).every(x=>{const r=x.getBoundingClientRect();return r.height>=43.95&&r.width>=43.95})")
  f.get_by_role('button',name='Calendar',exact=True).tap();f.get_by_text('Calendar not connected',exact=True).wait_for()
  f.get_by_role('button',name='Show fictional example').tap();d=f.locator('summary[aria-label="Details: Studio planning"]');d.wait_for()
  d.tap();f.get_by_text('Time zone',exact=True).first.wait_for();assert f.get_by_text('UTC',exact=True).first.is_visible()
  bounds('.wp-calendar summary,.wp-calendar button');page.screenshot(path=str(root/f'calendar-{w}.png'))
  d.focus();d.press('Enter');assert not f.get_by_text('Time zone',exact=True).first.is_visible()
  f.get_by_role('button',name='Next month').tap();assert f.get_by_role('button',name='Thursday, April 8, no verified data').get_attribute('aria-pressed')=='true'
  f.get_by_role('button',name='Today',exact=True).tap();f.get_by_role('button',name='Tuesday, March 9, 1 returned event').tap();f.locator('summary[aria-label="Details: Reading day"]').tap()
  assert f.locator('.wp-calendar-detail dd').inner_text()=='Mar 9, 2027';assert not page.evaluate('calls.length')
  f.get_by_role('button',name='Reminders',exact=True).tap();f.get_by_text('Open follow-up',exact=True).wait_for();assert f.get_by_text('Completed project',exact=True).is_visible()
  assert not f.get_by_text('Make shopping list',exact=True).count();f.get_by_role('button',name='Show completed (1)',exact=True).tap();assert f.get_by_text('Make shopping list',exact=True).is_visible()
  f.get_by_role('button',name='Hide completed',exact=True).tap();assert not f.get_by_text('Make shopping list',exact=True).count()
  f.get_by_role('button',name='Collapse Completed project',exact=True).tap();assert not f.get_by_text('Open follow-up',exact=True).count()
  f.get_by_role('button',name='Expand Completed project',exact=True).tap();bounds('.reminders-view button')
  page.screenshot(path=str(root/f'reminders-{w}.png'))
  assert page.evaluate('calls')==[{'name':'life_os.read','arguments':{'view':'tasks'}}]
  page.evaluate("mode='invalid-tree'");f.get_by_role('button',name='Reminders',exact=True).tap();f.get_by_text('Selected lists · Structure and coverage unverified',exact=True).wait_for()
  assert not f.get_by_role('button',name='Show completed',exact=False).count()
  page.evaluate("mode='stale'");f.get_by_role('button',name='Reminders',exact=True).tap();f.get_by_text('Reminders snapshot expired.',exact=True).wait_for();assert not f.get_by_text('Open follow-up',exact=True).count()
  print('PASS',w,h,'actual self-contained UI, fictional-only host; calendar/tap/keyboard/date/empty; reminders/ancestors/toggle/fallback/expiry; no overflow, 44px controls, no extra MCP calls')
  ctx.close()
 b.close()
