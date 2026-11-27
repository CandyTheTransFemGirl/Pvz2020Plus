from pathlib import Path
import json,re
root=Path('Data/ExtractedWiki')
def load(p):
    return json.loads(p.read_text()) if p.exists() else []
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
def number(s):
    m=re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)(K)?(?:\s*(?:s|seconds?|%))?',s.replace(',',''),re.I)
    if not m:return None
    n=float(m[1])*(1000 if m[2] else 1)
    return int(n) if n.is_integer() else n
files={k:Path(k+'.json') for k in ('plants','zombies','locations')}
db={k:load(p) for k,p in files.items()}
report=[]
aliases={'browncoatzombie':'basiczombie','bucketheadzombie':'buckethead'}
fields={'Health':'hp','Attack Damage':'damage','Attack Speed':'interval','Walking Speed':'speed','Flying Speed':'flyingSpeed','Armor':'armor','Armor Dmg. Ignored':'reduction','Speed Buff':'speedBuff','Sun Cost':'sun','Recharge':'cooldown','Cooldown':'cooldown','Damage Per Second':'dps','Brains Cost':'brains'}
for p in sorted(root.glob('*/page_*.txt')):
    raw=p.read_text()
    name=p.parent.name.replace('_',' ').replace(' Plants vs Zombies 3','').strip()
    key=aliases.get(norm(name),norm(name))
    matches=[(k,x) for k,items in db.items() for x in items if norm(x['name'])==key]
    sections=list(re.finditer(r'^Almanac entry\s*$',raw,re.I|re.M))
    if sections:
        block=raw[sections[-1].end():].split('Effective Plants:')[0]
        block=re.split(r'\n(?:Strategies|Gallery|Trivia)\n',block)[0]
        if 'Level 1' not in block:
            report.append({'source':str(p),'status':'review: no explicit level 1'});continue
        block=re.sub(r'^\s*Level 1\s*\n(?:Level \d+\s*\n)*','',block)
        block=re.split(r'\nLevel (?!1\b)\d+\n',block)[0]
        stats={}
        for label,field in fields.items():
            m=re.search(r'^'+re.escape(label)+r'\s*\n([^\n]+)',block,re.M|re.I)
            if m and (v:=number(m[1].strip())) is not None:
                stats[field]=v
                if field=='hp' and 'K' in m[1].upper():stats['hpApproximate']=True
        if not matches and 'Plants vs. Zombies 3' in raw:
            if re.search(r'\b(?:Walking Speed|Flying Speed)\b',block):kind='zombies'
            elif re.search(r'\b(?:Sun Cost|Recharge)\b',block):kind='plants'
            else:kind=None
            if kind and stats:
                x={'id':re.sub(r'[^a-z0-9]+','_',name.lower()).strip('_'),'name':name}
                db[kind].append(x);matches=[(kind,x)]
        # Repeated stat labels in the Almanac can represent multiple level tabs.
        original=raw[sections[-1].end():]
        original=re.split(r'\n(?:Strategies|Gallery|Trivia)\n',original)[0]
        header=re.match(r'^\s*((?:Level \d+\s*\n)+)',original)
        levels={}
        if header:
            tabs=re.findall(r'Level (\d+)',header[1])
            chunks=original[header.end():].split('Effective Plants:')
            for level,chunk in zip(tabs,chunks):
                values={}
                for label,field in fields.items():
                    m=re.search(r'^'+re.escape(label)+r'\s*\n([^\n]+)',chunk,re.M|re.I)
                    if m and (v:=number(m[1].strip())) is not None:
                        values[field]=v
                        if field=='hp' and 'K' in m[1].upper():values['hpApproximate']=True
                if values:levels[level]=values
        if stats:levels.setdefault('1',stats)
        for kind,x in matches:
            if kind=='locations':continue
            conflicts={k:{'existing':x[k],'source':v} for k,v in stats.items() if k in x and x[k]!=v}
            for k,v in levels.get('1',stats).items():x[k]=v
            for level,values in levels.items():x.setdefault('levelStats',{}).setdefault(level,{}).update(values)
            x['wikiSource']=str(p)
            report.append({'source':str(p),'id':x['id'],'stats':stats,'conflicts':conflicts})
        if matches:continue
    # Classify town blocks by article structure, regardless of upload folder.
    if 'Associated Zombies\n' in raw and 'Special Feature\n' in raw and 'Unlocked after\n' in raw:
        header=raw.split('\nContents\n')[0]
        m=re.search(r'Unlocked after\s*([\s\S]*?)(?:<<|Blocks)',header)
        floor=re.search(r'Devour Tower\s*-?\s*(?:Floor\s*)?(\d+)',m[1]) if m else None
        title=name
        if key=='playershouse':title="Player's House"
        if key=='davesworkshop':title="Dave's Workshop"
        if key=='savingslawnbank':title='Savings & Lawn Bank'
        def section(label):
            parts=raw.split('\nContents\n',1)[-1].split('\n'+label+'\n',1)
            return parts[-1].split('\nSpecial Feature\n')[0].split('\nStrategies\n')[0].split('\nGallery\n')[0].split('\nTrivia\n')[0].split('\nAssociated Zombies\n')[0].split('\nTrick\n')[0].split('\nAudio\n')[0].split('\nSeeds\n')[0].strip()
        def names(label):
            lines=section(label).splitlines()
            idx=next((i for i,l in enumerate(lines) if l.endswith(':')),None)
            return [l for l in lines[idx+1:] if l.strip()] if idx is not None else []
        x=next((x for x in db['locations'] if norm(x['name'])==key),None)
        if x is None:
            x={'id':re.sub(r'[^a-z0-9]+','_',title.lower()).strip('_'),'name':title}
            db['locations'].append(x)
        x.update(wikiSource=str(p),description=section('Description'),associatedZombies=names('Associated Zombies'),seedRewards=names('Seeds'))
        if floor:x['unlockFloor']=int(floor[1])
        trick=re.search(r'\nTrick\n([^\n]+)',header)
        if trick:x['trick']=trick[1]
        report.append({'source':str(p),'status':'location imported'})
    elif p.parent.name.startswith('Category_'):
        report.append({'source':str(p),'status':'category reference; not an individual character'})
    else:report.append({'source':str(p),'status':'review: unclassified or no supported stats'})
for x in db['zombies']+db['plants']:
    x.pop('hpApproximate',None)
    for v in x.get('levelStats',{}).values():v.pop('hpApproximate',None)
db['locations'].sort(key=lambda x:x.get('unlockFloor',999))
for k,p in files.items():p.write_text(json.dumps(db[k],indent=2,ensure_ascii=False)+'\n')
Path('Data/wiki-import-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')

# Only use explicitly named portrait assets, never arbitrary gallery images.
from urllib.parse import unquote,urlparse
portrait_file=Path('portraits.json')
portraits=json.loads(portrait_file.read_text()) if portrait_file.exists() else {}
for kind in ('plants','zombies'):
    for x in db[kind]:
        if not x.get('wikiSource'):continue
        manifest=Path(x['wikiSource']).parent/'assets.json'
        if not manifest.exists():continue
        candidates=set()
        for url,path in json.loads(manifest.read_text()).items():
            filename=unquote(urlparse(url).path).lower()
            if 'portrait' in filename and norm(x['name']) in norm(filename):
                candidates.add(path)
        if len(candidates)==1 and not str(portraits.get(x['id'],'')).startswith('Data/MainGameAssets/'):portraits[x['id']]=next(iter(candidates))
portrait_file.write_text(json.dumps(portraits,indent=2)+'\n')
