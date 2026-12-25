"""Generate fictional records. Names, prices and facilities MUST NOT be treated as real."""
import sys, json, random
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import CITIES,AMENITIES,NEARBY
r=random.Random(69); data=[]
for ci,(city,meta) in enumerate(CITIES.items()):
    for ai,(area,center) in enumerate(meta['areas'].items()):
        for i in range(3):
            index=ai*3+i+1; room=['single','double','triple'][(i+ai)%3]; base={'single':11000,'double':8500,'triple':6500}[room]
            rent=base+round((r.random()-.35)*7000/500)*500+(1000 if city in ('Bengaluru','Gurugram') else 0)
            amenities={k:r.random()<(.82 if k in ('wifi','food','laundry','housekeeping') else .5) for k in AMENITIES}
            amenities['wifi']=True if i!=2 else None
            if ai==1 and i==2: rent=10500; amenities['wifi']=True
            if index%7==0: amenities['food']=None
            data.append({'id':f'demo-{ci}-{index}','name':f'Demo {area} Stay {i+1}','city':city,'area':area,'coords':[round(center[0]+r.uniform(-.018,.018),6),round(center[1]+r.uniform(-.018,.018),6)],'rent':rent if index%9 else None,'room_type':room,'gender':['unisex','men','women'][(i+ai)%3],'amenities':amenities,'nearby':{k:round(r.uniform(.2,4.2),1) for k in NEARBY},'deposit':rent if index%4 else None,'source':'Synthetic demo','source_url':None,'is_demo':True,'notes':'Fictional sample for prototype testing. No contact, price, availability, amenities or coordinates are verified.'})
root=Path(__file__).resolve().parents[1]; (root/'data/demo.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)); print(f'{len(data)} synthetic listings')
