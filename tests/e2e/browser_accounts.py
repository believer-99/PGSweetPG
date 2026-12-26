"""Browser account workflow with a fake account API (no provider credentials/cost)."""
from datetime import datetime, timezone
import os
from playwright.sync_api import sync_playwright, expect
from browser_smoke import local_server

def run(url):
    with sync_playwright() as pw:
        binary=os.getenv('PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH')
        browser=pw.chromium.launch(**({'executable_path':binary} if binary else {}))
        page=browser.new_page(viewport={'width':1440,'height':1000})
        logged=False;profile={'display_name':'','preferences':{},'mode':'demo','remember_history':False};saved=[];history=[]
        user={'id':'11111111-1111-4111-8111-111111111111','email':'test@example.test'}
        def config(route):
            response=route.fetch()
            route.fulfill(json={**response.json(),'accounts_enabled':True})
        page.route('**/api/config',config)
        page.route('https://tile.openstreetmap.org/**',lambda route:route.abort())
        def fake(route):
            nonlocal logged,profile,saved,history
            path=route.request.url.split('/api/account/')[-1];data=route.request.post_data_json or {}
            if path=='session':
                route.fulfill(json={'user':user,'profile':profile,'history':history,'saved':saved} if logged else {'user':None});return
            if path=='login':
                logged=True;route.fulfill(json={'ok':True});return
            if path=='profile':
                profile.update(display_name=data['display_name'],remember_history=data['remember_history'])
                if data.get('preferences'):profile.update(preferences=data['preferences'],mode=data['mode'])
                route.fulfill(json={'profile':profile});return
            if path=='shortlist':
                if data['saved']:
                    results=page.request.post(url+'/api/search',data={'mode':data['mode'],'preferences':{'city':'Hyderabad'}}).json()['results']
                    row=next(x for x in results if x['id']==data['listing_id'])
                    saved.append({'listing_id':row['id'],'name':row['name'],'city':row['city'],'mode':data['mode'],'listing':row})
                else:saved=[x for x in saved if x['listing_id']!=data['listing_id']]
                route.fulfill(json={'ok':True});return
            if path=='history':
                history.insert(0,{**data,'id':'a','created_at':datetime.now(timezone.utc).isoformat(),'result_ids':[],'result_count':1})
                route.fulfill(json={'saved':True});return
            if path=='history/delete':
                history=[] if not data.get('id') else [x for x in history if x['id']!=data['id']]
                route.fulfill(json={'ok':True});return
            if path=='logout':
                logged=False;route.fulfill(json={'ok':True,'revoked':True});return
            route.fulfill(status=400,json={'detail':'Unknown mock operation'})
        page.route('**/api/account/**',fake)
        page.goto(url,wait_until='domcontentloaded')
        expect(page.locator('.listing')).to_have_count(15)
        page.locator('#account-open').click()
        expect(page.locator('#account-guest')).to_be_visible()
        page.locator('#account-email').fill(user['email']);page.locator('#account-password').fill('test-password')
        page.locator('#account-signin').click()
        expect(page.locator('#account-member')).to_be_visible()
        expect(page.locator('#account-remember')).not_to_be_checked()
        page.locator('#account-name').fill('Test Intern');page.locator('#account-remember').check()
        page.locator('#account-save-preferences').click()
        expect(page.locator('#account-status')).to_contain_text('Current preferences saved')
        page.locator('#account-close').click()
        page.locator('.listing .heart').first.click()
        expect(page.locator('#short-count')).to_have_text('1')
        with page.expect_response(lambda res:'/api/account/history' in res.url and res.ok):
            page.locator('[data-query]').first.click()
        page.locator('#account-open').click()
        expect(page.locator('#account-history')).to_contain_text('HITEC City')
        expect(page.locator('#account-saved-count')).to_have_text('(1)')
        page.locator('#account-history button').first.click()
        expect(page.locator('#budget')).to_have_value('12000')
        page.locator('#account-open').click()
        expect(page.locator('#account-history')).to_contain_text('HITEC City')
        page.locator('#account-history button').last.click()
        expect(page.locator('#account-history')).to_contain_text('No saved queries')
        page.locator('#account-logout').click()
        expect(page.locator('#account-guest')).to_be_visible()
        expect(page.locator('#short-count')).to_have_text('0')
        print('PASS: mocked account sign-in, consent, saved preferences, persisted shortlist/history, restore/delete and sign-out',flush=True)
        browser.close()
if __name__=='__main__':
    with local_server() as base:run(base)
