from dwd_watch import *
import json
t=datetime(2026,12,26,12,tzinfo=UTC)
def dt(m):return (t+timedelta(minutes=m)).isoformat()
def alert(key='one',start=-5,end=10,cell='899999991'):
    return f'<alert xmlns="{NS[1:-1]}"><identifier>{key}</identifier><sender>opendata@dwd.de</sender><sent>{dt(-60)}</sent><status>Actual</status><msgType>Alert</msgType><scope>Public</scope><info><language>de-DE</language><event>TEST</event><severity>Moderate</severity><headline>Fixture</headline><onset>{dt(start)}</onset><expires>{dt(end)}</expires><area><geocode><valueName>WARNCELLID</valueName><value>{cell}</value></geocode></area></info></alert>'
def pack(*items):
    b=BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for i,v in enumerate(items):z.writestr(str(i)+'.xml',v)
    return b.getvalue()
def timeout():raise TimeoutError()
s=Shadow({"899999991":"899999991","899999992":"899999992"})
def poll(b,age=0):return s.poll(lambda:(t-timedelta(minutes=age),b),t)
def vals(r):return [e["state"] for e in r['entities'].values()]
assert s.poll(timeout,t)['status']=='unknown'
assert poll(b'junk')['status']=='unknown'
assert poll(pack(),21)['status']=='unknown'
assert poll(pack(),-4)['status']=='unknown'
assert poll(pack(alert(),'<bad>'))['status']=='unknown'
assert poll(pack(alert(end=-6)))['status']=='unknown'
assert poll(pack(alert(),alert(start=3)))['status']=='unknown'
assert poll(pack(alert().replace(dt(-60),dt(5))))['status']=='unknown'
assert poll(pack(alert(cell='bad')))['status']=='unknown'
assert poll(pack(alert().replace('<expires>'+dt(10)+'</expires>','')))['status']=='unknown'
active=pack(alert(),alert(),alert('two',6),alert('three',-10,9,'899999992'),alert('old',-20,-15))
good=poll(active,3)
assert vals(good)==['2','2','2','0'] and good['documents']==4
assert vals(poll(active,3))==vals(good)
stale=s.poll(timeout,t)
assert stale['status']=='stale' and set(vals(stale))=={'unavailable'} and stale['retry_seconds']==60
assert poll(pack(),4)['retry_seconds']==120
assert poll(pack(),3)['status']=='stale'
assert poll(pack(alert(),'<bad>'),2)['status']=='stale'
recovered=poll(pack(),1)
assert recovered['status']=='ok' and set(vals(recovered))=={'0'} and s.failures==0
assert s.poll(lambda:(t,active),t+timedelta(minutes=7))['entities']['sensor.899999991_aktuelle_warnstufe']['attributes']['warning_count']==2
print(json.dumps([good,stale,recovered]))

# An unrelated open-ended lake warning must not invalidate our municipality.
lake = alert("lake",cell="299999999").replace("<expires>"+dt(10)+"</expires>","")
assert vals(Shadow({"899999991":"899999991"}).poll(lambda:(t,pack(lake,alert())),t)) == ["2","0"]
assert Shadow({"899999991":"899999991"}).poll(lambda:(t,pack(lake.replace("299999999","899999991"))),t)["status"]=="unknown"
