import zipfile,re,html,sys,posixpath,collections
def spine(z):
    opf=[n for n in z.namelist() if n.endswith('.opf')][0]; o=z.read(opf).decode('utf-8','ignore'); base=posixpath.dirname(opf)
    man=dict(re.findall(r'<item[^>]*?id="([^"]+)"[^>]*?href="([^"]+)"',o)); man.update({i:h for h,i in re.findall(r'<item[^>]*?href="([^"]+)"[^>]*?id="([^"]+)"',o)})
    return [posixpath.join(base,man[i]) for i in re.findall(r'<itemref[^>]*idref="([^"]+)"',o) if i in man]
for f in sys.argv[1:]:
    z=zipfile.ZipFile(f); heads=[]; q=0; I=0; words=0
    for n in spine(z):
        if re.search(r'(nav|cover|title|toc|copyright)',n,re.I): continue
        t=z.read(n).decode('utf-8','ignore')
        heads+= [re.sub(r'<[^>]+>','',h).strip() for h in re.findall(r'<h[1-3][^>]*>(.*?)</h[1-3]>',t,re.S)]
        body=html.unescape(re.sub(r'<[^>]+>',' ',t)); q+=len(re.findall(r'[“"]',body)); w=re.findall(r"[A-Za-z’']+",body); words+=len(w); I+=sum(1 for x in w if x=='I')
    c=collections.Counter(heads)
    print(f"\n== {f}: headings={len(heads)} quotes={q} I-per-1k={1000*I/max(words,1):.1f}")
    print('  ', [h[:30] for h in heads[:30]])
    print('   top repeated:', c.most_common(8))
