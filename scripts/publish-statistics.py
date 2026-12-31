#!/usr/bin/env python3
"""Rebuild all CECD website statistics together from a saved V28 workbook.
The original workbook is never modified or copied into the website.
Use --check-published before any commit changing tournament results or statistics.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import sys

GROUPS = {
    'Pro Men': ('MEN MASTERS', 'PRO', 'Men'),
    'Pro Ladies': ('LADIES MASTERS', 'PRO', 'Ladies'),
    'Amateur Men': ('AM MEN MASTERS', 'AM', 'Men'),
    'Amateur Ladies': ('AM LADIES MASTERS', 'AM', 'Ladies'),
}
FALLBACK_IDS={'Pro Men':'test-pro-men','Pro Ladies':'test-pro-ladies','Amateur Men':'test-am-men','Amateur Ladies':'test-am-ladies'}
def fallback_pattern(group):
    return re.compile(r'(id="'+re.escape(FALLBACK_IDS[group])+r'"><div class="tablewrap"><table><thead>[\s\S]*?</thead><tbody>)([\s\S]*?)(</tbody>)')
def fallback_rows(members):
    return ''.join(f'<tr><td>{escape(n)}</td><td>{p:g}</td></tr>' for n,p in members[:25])
def update_fallback(html,masters):
    for group,members in masters.items():
        html,count=fallback_pattern(group).subn(lambda m:m.group(1)+fallback_rows(members)+m.group(3),html,count=1)
        require(count==1,f'Masters fallback table not found: {group}')
    return html
def check_fallback(html,masters):
    for group,members in masters.items():
        match=fallback_pattern(group).search(html)
        require(match is not None and match.group(2)==fallback_rows(members),f'Masters initial-load table not reconciled: {group}')
HOF_RE = re.compile(r'const data=(\[[\s\S]*?\]);(?=let unmatchedMasters)')
MOVE_RE = re.compile(r'(script id="amateur-points-data">\(\(\)=>\{const rows=)(\[[\s\S]*?\]);')
# Known report-name variant explicitly reconciled to the workbook roster.
REPORT_ALIASES = {'dave herrington': 'david herrington'}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def norm(s):
    return ' '.join(str(s).split()).casefold()

def num(v):
    if v is None or v == '':
        return 0
    require(isinstance(v, (int, float)) and not isinstance(v, bool), f'Invalid point value: {v!r}')
    return v

def equal(a, b):
    return abs(a-b) < 0.000001

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')

def digest(value):
    return sha256(canonical(value)).hexdigest()

def js(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')

def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def report_snapshot(results):
    """Photos and captions can change without invalidating statistics."""
    require(isinstance(results, list), 'Invalid tournament results.')
    require(len({str(r[0]) for r in results}) == len(results), 'Duplicate tournament IDs.')
    return [[str(r[0]), [[b[0], b[2]] for b in (r[5] or [])]] for r in results]

def get_arrays(html):
    h = HOF_RE.search(html)
    m = MOVE_RE.search(html)
    require(h is not None and m is not None, 'Expected website statistic sections not found.')
    return json.loads(h.group(1)), json.loads(m.group(2))

def snapshot(root):
    source = json.loads((root/'masters-standings.json').read_text(encoding='utf-8'))
    h, m = get_arrays((root/'index.html').read_text(encoding='utf-8'))
    results = json.loads((root/'tournament-results.json').read_text(encoding='utf-8'))
    return source['divisions'], h, m, results

def stats_summary(masters, hof, move):
    require(set(masters) == set(GROUPS), 'Masters groups changed.')
    persons = {}
    for group, members in masters.items():
        for n, p in members:
            key = norm(n)
            require(key not in persons and num(p) > 0, f'Duplicate or invalid Masters player: {n}')
            persons[key] = p
    by_name = {}
    for r in hof:
        key=norm(r['first']+' '+r['last'])
        require(key not in by_name, f'Duplicate Hall of Fame player: {key}')
        require(equal(num(r['year']),num(r['ytd'])),f'Year/YTD disagreement: {key}')
        require(equal(num(r['ytd']),persons.get(key,0)),f'Masters/HOF disagreement: {key}')
        require(num(r['total'])>=num(r['ytd']),f'Invalid lifetime total: {key}')
        by_name[key]=r
    require(set(persons)<=set(by_name), 'A Masters player is absent from Hall of Fame.')
    move_names=set()
    for r in move:
        key=norm(r['name'])
        require(key not in move_names and r['status'] in ('A','SA') and num(r['points'])>=0, f'Invalid Move-Up record: {key}')
        move_names.add(key)
    return {
        'masters_by_division':{g:sum(p for _,p in members) for g,members in masters.items()},
        'masters_players':len(persons),'masters_ytd':sum(persons.values()),
        'hof_players':len(hof),'hof_ytd':sum(r['ytd'] for r in hof),'hof_lifetime':sum(r['total'] for r in hof),
        'move_up_players':len(move),'move_up_cumulative':sum(r['points'] for r in move),
    }

def check_published(root):
    masters,hof,move,results=snapshot(root)
    receipt=json.loads((root/'statistics-publication.json').read_text(encoding='utf-8'))
    summary=stats_summary(masters,hof,move)
    check_fallback((root/'index.html').read_text(encoding='utf-8'),masters)
    require(summary==receipt['totals'], 'Published totals do not match the reconciled workbook receipt.')
    require(digest([masters,hof,move])==receipt['statistics_digest'], 'Statistical records changed after validation.')
    require(digest(report_snapshot(results))==receipt['results_digest'], 'Tournament placements changed after the last workbook reconciliation. Rebuild statistics from the current authoritative workbook before publishing.')
    print('PASS: all website statistics and tournament placements match the validated publication receipt.')
    print(json.dumps(summary,indent=2))
    return summary

def generate(root, workbook, as_of):
    import openpyxl  # needed only for workbook import, not the published check
    require(workbook.suffix.lower() in ('.xlsx','.xlsm'),'Select a saved Excel workbook.')
    wb=openpyxl.load_workbook(workbook, read_only=True,data_only=True)
    def rows(sheet,start):
        return list(wb[sheet].iter_rows(min_row=start,values_only=True))
    roster={}
    for r in rows('PLAYER ROSTER',5):
        if not r[8]: continue
        require(r[8] not in roster, f'Duplicate district ID: {r[8]}')
        require(r[1] and r[2],f'Missing roster name: {r[8]}')
        roster[r[8]]=r
    require(roster,'Empty player roster.')
    entry_master=defaultdict(float)
    entry_move=defaultdict(float)
    entry_by_event=defaultdict(list)
    seen=set()
    count=0
    for r in rows('ENTRY LOG',5):
        if not any(v not in (None,'') for v in r[:5]): continue
        typ,event,_,place,_,pid,gender,_,_,mp,up,_,group,status=r[:14]
        require(status=='OK',f'Entry needs validation: {event} {pid}')
        require(pid in roster and typ in ('In-District','Out-of-District') and event and re.fullmatch(r'[1-4][MC]',str(place)),f'Invalid entry: {event} {pid}')
        require((group,gender) in [(g[1],g[2]) for g in GROUPS.values()],f'Invalid division: {event} {pid}')
        key=(typ,event,pid,group)
        require(key not in seen,f'Duplicate entry: {key}')
        seen.add(key)
        mp,up=num(mp),num(up)
        require(mp>=0 and up>=0 and (typ!='Out-of-District' or mp==0), f'Invalid entry points: {key}')
        entry_master[(group,gender,pid)]+=mp
        entry_move[pid]+=up
        if typ=='In-District': entry_by_event[str(event)].append((pid,gender,group,place,mp,up))
        count+=1
    require(count>0,'No validated results.')
    def fullname(pid):
        r=roster[pid]
        return f'{str(r[2]).strip()} {str(r[1]).strip()}'
    masters={}
    accounted=set()
    for label,(sheet,group,gender) in GROUPS.items():
        result=[]
        for r in rows(sheet,4):
            pid=r[3]
            if not pid: continue
            key=(group,gender,pid)
            require(pid in roster and key not in accounted,f'Invalid Masters ID: {sheet} {pid}')
            p=num(r[1])
            require(norm(r[2])==norm(fullname(pid)),f'Masters name mismatch: {pid}')
            require(equal(p,entry_master.get(key,0)),f'Masters log/standings mismatch: {sheet} {pid}')
            accounted.add(key)
            if p>0: result.append([fullname(pid),p])
        masters[label]=sorted(result,key=lambda x:(-x[1],norm(x[0])))
    require(all(not p or k in accounted for k,p in entry_master.items()),'A Masters point earner is missing from standings.')
    by_id=defaultdict(float)
    for (_,_,pid),p in entry_master.items():by_id[pid]+=p
    hof=[]
    hof_seen=set()
    for r in rows('HALL OF FAME',5):
        pid=r[6]
        if not pid: continue
        require(pid in roster and pid not in hof_seen,f'Invalid HOF ID: {pid}')
        require(norm(f'{r[2]} {r[1]}')==norm(fullname(pid)),f'Hall of Fame name mismatch: {pid}')
        prior,ytd,life=map(num,r[3:6])
        require(equal(ytd,by_id[pid]) and equal(prior+ytd,life),f'Hall of Fame reconciliation failed: {pid}')
        hof_seen.add(pid)
        hof.append({'first':str(r[2]).strip(),'last':str(r[1]).strip(),'year':ytd,'ytd':ytd,'total':life})
    require(all(not p or pid in hof_seen for pid,p in by_id.items()), 'A Masters point earner is absent from Hall of Fame.')
    move=[]
    move_seen=set()
    for sheet,gender in [('AM LADIES','Ladies'),('AM MEN','Men')]:
        for r in rows(sheet,4):
            pid=r[8]
            if not pid:continue
            require(pid in roster and pid not in move_seen and r[6] in ('A','SA'),f'Invalid Move-Up ID: {pid}')
            require(norm(r[5])==norm(f'{str(roster[pid][1]).strip()}, {str(roster[pid][2]).strip()}'),f'Move-Up name mismatch: {pid}')
            total,p1,p2,current=map(num,r[1:5])
            require(equal(current,entry_move.get(pid,0)) and equal(total,p1+p2+current),f'Move-Up reconciliation failed: {pid}')
            move_seen.add(pid)
            move.append({'name':r[5],'status':r[6],'club':r[7] or '', 'points':total,'division':gender})
    require(all(not p or pid in move_seen for pid,p in entry_move.items()),'A Move-Up point earner is missing from standings.')
    wb.close()
    summary=stats_summary(masters,hof,move)
    require(equal(summary['masters_ytd'],sum(entry_master.values())), 'Total Masters reconciliation failed.')
    require(equal(summary['masters_ytd'],summary['hof_ytd']), 'Masters/HOF totals differ.')
    html=(root/'index.html').read_text(encoding='utf-8')
    old_masters,old_hof,old_move,results=snapshot(root)
    latest=[r for r in results if r[5]]
    require(latest,'No posted tournament report.')
    # Check every posted report has a saved workbook event; numeric website IDs
    # map to the numeric prefix of district workbook codes, such as 11 -> 11TH.
    def event_code(web_id):
        matches=[k for k in entry_by_event if k==web_id or (web_id.isdigit() and re.match(r'^([0-9]+)[A-Z]',k) and re.match(r'^([0-9]+)[A-Z]',k).group(1)==web_id)]
        require(len(matches)==1,f'Posted tournament {web_id} has no unique saved workbook event; reconcile before publishing.')
        return matches[0]
    for r in latest: event_code(str(r[0]))
    last=latest[-1]
    last_code=event_code(str(last[0]))
    # Verify every CECD placement in the newest posted report. Other-district
    # finishers stay in the complete tournament report without CECD points.
    placements=set()
    for label,_,teamlist in last[5]:
        label=norm(label)
        bracket='C' if 'consolation' in label else 'M'
        gender='Ladies' if 'ladies' in label else 'Men' if re.search(r'\bmen\b',label) else None
        group='AM' if 'amateur' in label else 'PRO' if 'pros' in label else None
        for place,team in enumerate(teamlist,1):
            for n in team.split('|',1)[0].split(' / '):
                n=norm(n)
                n=REPORT_ALIASES.get(n,n)
                placements.add((n,f'{place}{bracket}',gender,group))
    for pid,gender,group,place,_,_ in entry_by_event[last_code]:
        n=norm(fullname(pid))
        require(any(n==p[0] and place==p[1] and (not p[2] or p[2]==gender) and (not p[3] or p[3]==group) for p in placements),f'Latest report/workbook mismatch: {last_code} {fullname(pid)} {place}')
    # Also detect a reported CECD roster member missing from the workbook.
    roster_names={norm(fullname(pid)):pid for pid in roster}
    latest_entries=entry_by_event[last_code]
    for n,place,gender,group in placements:
        if n not in roster_names: continue
        pid=roster_names[n]
        require(any(pid==p[0] and place==p[3] and (not gender or gender==p[1]) and (not group or group==p[2]) for p in latest_entries),f'Reported CECD placement missing from workbook: {last_code} {fullname(pid)} {place}')
    # Protect against an input that drops existing players/lifetime records.
    require(set(norm(r['first']+' '+r['last']) for r in old_hof)<=set(norm(r['first']+' '+r['last']) for r in hof),'Workbook is missing previously published Hall of Fame players.')
    parsed_date=date.fromisoformat(as_of)
    display_date=parsed_date.strftime('%B')+' '+str(parsed_date.day)+', '+str(parsed_date.year)
    new_source={'source':f'{workbook.name} (verified {display_date})','season':'2026–2027','divisions':masters}
    new_html,n=HOF_RE.subn(lambda m:'const data='+js(hof)+';',html,count=1)
    require(n==1,'Unable to update Hall of Fame data.')
    new_html,n=MOVE_RE.subn(lambda m:m.group(1)+js(move)+';',new_html,count=1)
    require(n==1,'Unable to update Move-Up data.')
    new_html=re.sub(r'Source: CECD Record Keeper V28 \(verified [^)]+\)',f'Source: CECD Record Keeper V28 (verified {display_date})',new_html,count=1)
    new_html=re.sub(r'masters-standings\.json\?rev=[0-9]+', 'masters-standings.json?rev='+as_of.replace('-',''),new_html)
    new_html=update_fallback(new_html,masters)
    check_fallback(new_html,masters)
    require(get_arrays(new_html)==(hof,move),'Generated statistics do not parse.')
    receipt={
        'publication_date':as_of, 'season':'2026–2027','workbook':workbook.name,
        'workbook_sha256':sha256(workbook.read_bytes()).hexdigest(),
        'validated_entries':count, 'current_season_move_up':sum(entry_move.values()),
        'latest_posted_event':last_code,'latest_event_cecd_placements':len(entry_by_event[last_code]),
        'latest_event_masters_points':sum(r[4] for r in entry_by_event[last_code]),
        'statistics_digest':digest([masters,hof,move]),'results_digest':digest(report_snapshot(results)),
        'totals':summary,
    }
    # All validation occurs before writing any website files. Commit these
    # three files together, never separately.
    (root/'index.html').write_text(new_html,encoding='utf-8')
    write_json(root/'masters-standings.json',new_source)
    write_json(root/'statistics-publication.json',receipt)
    check_published(root)
    print(f'Latest posted event {last_code}: {len(entry_by_event[last_code])} CECD placements; {receipt["latest_event_masters_points"]:g} Masters points.')
    print(f'Validated {count} workbook entries; workbook unchanged.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('workbook',nargs='?',type=Path)
    p.add_argument('--as-of',default=date.today().isoformat())
    p.add_argument('--check-published',action='store_true')
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent)
    a=p.parse_args()
    try:
        if a.check_published:
            check_published(a.root)
        else:
            require(a.workbook is not None,'Supply the authoritative workbook, or use --check-published.')
            generate(a.root,a.workbook,a.as_of)
    except (ValueError,KeyError,OSError,TypeError) as e:
        print(f'CECD publication stopped: {e}',file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':sys.exit(main())
