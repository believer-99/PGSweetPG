"""Real Chromium UI test, simulated account/data API. SQL tests cover actual RLS."""
from playwright.sync_api import sync_playwright,expect
from browser_smoke import local_server
from datetime import datetime,timezone
import os

def run(url):
    with sync_playwright() as pw:
        binary=os.getenv('PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH')
        browser=pw.chromium.launch(**({'executable_path':binary} if binary else {}))
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.route('https://tile.openstreetmap.org/**',lambda route:route.abort())
        logged=False;admin=False;items=[];published={}
        user={'id':'11111111-1111-4111-8111-111111111111','email':'contributor@example.test'}
        name=''
        def config(route):
            res=route.fetch();route.fulfill(json={**res.json(),'accounts_enabled':True,'contributions_enabled':True})
        page.route('**/api/config',config)
        def results(route):
            res=route.fetch();data=res.json()
            for pg in data['results']:
                for item in published.values():
                    if pg['id']!=item['listing_id']:continue
                    field=item['field_key'];pg[field]=item['value']
                    pg.setdefault('contribution_evidence',{})[field]={'value':item['value'],'observed_on':item['observed_on'],'approved_at':datetime.now(timezone.utc).isoformat(),'evidence_type':item['evidence_type'],'stale':False}
            route.fulfill(json={**data,'contributions_available':True})
        page.route('**/api/search',results)
        def fake(route):
            nonlocal logged,admin
            path=route.request.url.split('/api/account/')[-1];data=route.request.post_data_json or {}
            if path=='session':res={'user':user,'profile':{},'history':[],'saved':[]} if logged else {'user':None}
            elif path=='login':logged=True;res={'ok':True}
            elif path=='contributions/mine':res={'suggestions':items,'moderator':admin}
            elif path=='contributions/submit':
                item={**data,'id':str(len(items)+1),'field_key':data['field'],'listing_name':name,'city':'Hyderabad','current_base':None,'status':'pending'}
                items.append(item);res={'id':item['id'],'status':'pending'}
            elif path=='contributions/queue':
                assert admin
                res={'pending':[i for i in items if i['status']=='pending'],'reviewed':[i for i in items if i['status']!='pending']}
            elif path=='contributions/review':
                assert admin
                item=next(i for i in items if i['id']==data['id'])
                item['review_note']=data['note'];item['status']='approved' if data['decision']=='approve' else 'revoked'
                if item['status']=='approved':published[item['field_key']]=item
                else:published.pop(item['field_key'],None)
                res={'status':item['status']}
            elif path=='contributions/entity-candidates':res={'candidates':[],'reviewed':[]}
            else:route.fulfill(status=400,json={'detail':'Unexpected mock path: '+path});return
            route.fulfill(json=res)
        page.route('**/api/account/**',fake)
        page.goto(url,wait_until='domcontentloaded')
        expect(page.locator('.listing')).to_have_count(15)
        page.locator('#mode').select_option('live')
        expect(page.locator('#dataset-badge')).to_contain_text('Open-data prospects')
        page.locator('.listing').first.click()
        expect(page.locator('#detail')).to_be_visible()
        page.get_by_role('button',name='Suggest an update').click()
        expect(page.locator('#account-dialog')).to_be_visible()
        page.locator('#account-email').fill(user['email']);page.locator('#account-password').fill('test-password');page.locator('#account-signin').click()
        expect(page.locator('#account-member')).to_be_visible()
        expect(page.locator('#moderation-open')).to_be_hidden()
        page.locator('#account-close').click();page.locator('.listing').first.click()
        name=page.locator('#detail h2').inner_text()
        page.get_by_role('button',name='Suggest an update').click()
        expect(page.locator('#contribution-dialog')).to_be_visible()
        page.locator('#contribution-input').fill('8500')
        page.locator('#contribution-note').fill('Manager quoted monthly rent for double sharing.')
        page.locator('#contribution-submit').click()
        expect(page.locator('#contribution-dialog')).to_be_hidden()
        page.locator('#account-open').click()
        expect(page.locator('#account-contributions')).to_contain_text('PENDING')
        expect(page.locator('#account-contributions')).to_contain_text('8,500')
        page.locator('#account-close').click()
        page.locator('.listing').first.click();page.get_by_role('button',name='Suggest an update').click()
        page.locator('#contribution-field').select_option('coords')
        expect(page.locator('#contribution-map')).to_be_visible()
        page.locator('#contribution-map').click(position={'x':150,'y':130})
        assert page.locator('#contribution-lat').input_value()
        page.locator('#contribution-close').click()
        admin=True
        page.locator('#account-open').click();expect(page.locator('#moderation-open')).to_be_visible()
        page.locator('#moderation-open').click();expect(page.locator('#moderation-queue')).to_contain_text('Manager quoted')
        page.get_by_role('textbox',name='Review reason').fill('Checked the quote independently.')
        page.get_by_role('button',name='Approve',exact=True).click()
        expect(page.locator('#moderation-queue')).to_contain_text('Recent reviews')
        expect(page.locator('#moderation-queue')).to_contain_text('approved')
        page.locator('#entity-load').click();expect(page.locator('#entity-candidates')).to_contain_text('Possible duplicates')
        page.locator('#moderation-close').click()
        expect(page.locator('.listing').first).to_contain_text('Admin-reviewed update')
        page.locator('.listing').first.click();expect(page.locator('.contribution-section')).to_contain_text('8,500')
        expect(page.locator('.contribution-section')).to_contain_text('Admin-reviewed report')
        print('PASS: suggestion sign-in, rent submission, pending history, map correction, moderator approval, public evidence and entity-review UI',flush=True)
        browser.close()
if __name__=='__main__':
    with local_server() as url:run(url)
