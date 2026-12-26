"""Browser interactions with simulated accounts/owner/learning APIs, not production writes."""
import os
from playwright.sync_api import sync_playwright,expect
from browser_smoke import local_server

def run(url):
    with sync_playwright() as pw:
        binary=os.getenv('PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH')
        browser=pw.chromium.launch(**({'executable_path':binary} if binary else {}))
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.route('https://tile.openstreetmap.org/**',lambda r:r.abort())
        logged=False;owner=None;admin=False;items=[];enabled=False;models=[]
        user={'id':'11111111-1111-4111-8111-111111111111','email':'test@example.test'}
        def cfg(r):
            base=r.fetch()
            r.fulfill(json={**base.json(),'accounts_enabled':True,'owners_enabled':True,'learning_enabled':True})
        page.route('**/api/config',cfg)
        def fake(r):
            nonlocal logged,owner,admin,enabled,models
            path=r.request.url.split('/api/account/')[-1];data=r.request.post_data_json or {}
            if path=='session':res={'user':user,'profile':{},'history':[],'saved':[]} if logged else {'user':None}
            elif path=='login':logged=True;res={'ok':True}
            elif path=='owners/mine':res={'owner':owner,'submissions':items,'moderator':admin}
            elif path=='owners/register':owner={'business_name':data['business_name']};res={'registered':True}
            elif path=='owners/submit':
                items.append({'id':'test','data':data['offer'],'observed_on':data['observed_on'],'evidence_note':data['evidence_note'],'status':'pending'});res={'id':'test','status':'pending'}
            elif path=='owners/queue':res={'pending':[i for i in items if i['status']=='pending'],'reviewed':[i for i in items if i['status']!='pending']}
            elif path=='owners/review':items[0]['status']='approved';items[0]['review_note']=data['note'];res={'status':'approved'}
            elif path=='learning/state':res={'enabled':enabled,'models':models}
            elif path=='learning/consent':enabled=data['enabled'];models=[] if not enabled else models;res={'enabled':enabled}
            elif path=='learning/feedback':
                assert enabled;weights={'rent':50,'distance':25,'amenities':10,'lifestyle':10,'confidence':5}
                models=[{'city':data['preferences']['city'],'mode':data['mode'],'weights':weights,'metrics':{'comparisons':1,'static_accuracy':0,'personalized_accuracy':0}}];res={'weights':weights,'updated':True,'stored':True,'message':'Saved'}
            elif path=='learning/reset':models=[];res={'reset':True}
            else:r.fulfill(status=400,json={'detail':'Unexpected mocked route'});return
            r.fulfill(json=res)
        page.route('**/api/account/**',fake)
        page.goto(url,wait_until='domcontentloaded')
        expect(page.locator('.listing')).to_have_count(15)
        page.locator('#owner-open').click()
        expect(page.locator('#account-dialog')).to_be_visible()
        page.locator('#account-email').fill(user['email']);page.locator('#account-password').fill('fake-test-password');page.locator('#account-signin').click()
        expect(page.locator('#account-member')).to_be_visible()
        expect(page.locator('#learning-panel')).to_be_visible()
        page.locator('#learning-consent').check();expect(page.locator('#learning-status')).to_contain_text('Learning enabled')
        page.locator('#account-close').click();page.locator('#shortlist').click();expect(page.locator('#compare')).to_be_visible()
        page.get_by_role('button',name='Prefer this',exact=True).first.click();expect(page.locator('#compare')).to_be_hidden()
        page.locator('#account-open').click();expect(page.locator('#learning-models')).to_contain_text('rent 50%');expect(page.locator('#learning-models')).to_contain_text('1 informative comparisons')
        page.locator('#owner-account-open').click();expect(page.locator('#owner-register')).to_be_visible()
        page.locator('#owner-business').fill('Synthetic Test Business');page.locator('#owner-attest').check();page.locator('#owner-register button').click()
        expect(page.locator('#owner-member')).to_be_visible()
        page.locator('#owner-name').fill('Synthetic Test PG');page.locator('#owner-area').fill('Test Area');page.locator('#owner-city').select_option('Hyderabad')
        page.locator('#owner-lat').fill('17.447');page.locator('#owner-lon').fill('78.376');page.locator('#owner-rent').fill('8500')
        page.locator('#owner-room').select_option('double');page.locator('#owner-gender').select_option('unisex');page.locator('#owner-amenities select[data-amenity="wifi"]').select_option('true')
        page.locator('#owner-evidence').fill('Synthetic evidence for test only');page.locator('#owner-consent').check();page.locator('#owner-submit-button').click()
        expect(page.locator('#owner-history')).to_contain_text('PENDING');expect(page.locator('#owner-mod')).to_be_hidden()
        page.locator('#owner-close').click();admin=True;page.locator('#owner-open').click();expect(page.locator('#owner-mod')).to_be_visible()
        page.locator('#owner-review-load').click();expect(page.locator('#owner-review-queue')).to_contain_text('Synthetic evidence')
        page.get_by_role('textbox',name='Owner review reason').fill('Synthetic review verified');page.get_by_role('button',name='Approve',exact=True).click()
        expect(page.locator('#owner-review-queue')).to_contain_text('APPROVED')
        print('PASS: owner registration, offer consent, private pending submission, moderator review; learning opt-in, comparison and private model display',flush=True)
        browser.close()
if __name__=='__main__':
    with local_server() as url:run(url)
