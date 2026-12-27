from test_watch import alert,pack,t,Shadow,timeout,dt,timedelta
s=Shadow({"899999991":"899999991","899999992":"899999992"})
def poll(data):return s.poll(lambda:(t,pack(data)),t)
geo='<area><areaDesc>polygonal event area</areaDesc><polygon>50,10 51,10 51,11 50,10</polygon></area>'
doc=alert().replace('</info>',geo+'</info>')
assert poll(doc)['status']=='ok'
bad=doc.replace('51,11','190,12')
assert poll(bad)['status']=='stale'
assert poll(doc.replace('WARNCELLID','other'))['status']=='stale'
for _ in range(10):lost=s.poll(timeout,t)
assert lost['retry_seconds']==1800
assert poll(doc)['retry_seconds']==300
assert s.poll(lambda:(t,pack(doc)),t+timedelta(minutes=21))['status']=='stale'
print('geometry, bounded retries, recovery, stale OK')
