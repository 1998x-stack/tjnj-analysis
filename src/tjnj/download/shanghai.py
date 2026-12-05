#!/usr/bin/env python3
"""Archive publicly linked Shanghai Statistical Yearbook resources, by edition."""
from __future__ import annotations
import argparse, csv, hashlib, json, logging, os, re, sqlite3, time
from collections import deque
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qs, unquote, quote
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

BASE = 'https://tjj.sh.gov.cn'
ARCHIVES = {'.zip', '.iso', '.rar', '.7z', '.gz', '.tar'}
ASSETS = ARCHIVES | {'.css','.js','.png','.jpg','.jpeg','.gif','.svg','.bmp','.webp','.ico','.pdf','.xls','.xlsx','.doc','.docx','.csv','.txt','.xml','.json','.woff','.woff2','.ttf','.swf','.mht','.mhtml'}
HTML = {'.htm','.html','.shtml'}
FILE_RE = re.compile(r'''["']([^"'<>\r\n]+?\.(?:html?|shtml|css|js|png|jpe?g|gif|svg|bmp|webp|ico|pdf|xlsx?|docx?|csv|txt|xml|json|zip|iso|rar|7z|woff2?|swf)(?:\?[^"'<>\s]*)?)["']''', re.I)
CSS_RE = re.compile(r'''url\(\s*["']?([^"')\s]+)["']?\s*\)''', re.I)
TABLE_ROOT = re.compile(r'/tjnj/(\d{4})tjnj/(C(\d{2})\d+[A-Za-z]?)\.html?$', re.I)

def suffix(url): return PurePosixPath(urlsplit(url).path).suffix.lower()
def now(): return datetime.now(timezone.utc).isoformat()
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()
def write_csv(path, fields, rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(fields); w.writerows(rows)

class Crawler:
    def __init__(self, year, output, args, base=BASE):
        self.year=year; self.base=base.rstrip('/'); self.host=urlsplit(base).netloc
        self.root=Path(output)/str(year); self.root.mkdir(parents=True,exist_ok=True)
        self.entry=self.base+f'/tjnj/tjnj{year}.htm'; self.prefix=f'/tjnj/{year}tjnj/'
        self.args=args; self.session=requests.Session(); self.session.headers.update({'User-Agent':'Shanghai-Yearbook-Research-Archive/1.0','Accept-Encoding':'identity'})
        self.db=sqlite3.connect(self.root/'state.sqlite3')
        self.db.execute('''CREATE TABLE IF NOT EXISTS files(url TEXT PRIMARY KEY, path TEXT, status TEXT, bytes INTEGER, sha256 TEXT, content_type TEXT, final_url TEXT, error TEXT, updated_at TEXT)'''); self.db.commit()
        self.queue=deque(); self.archive_queue=deque(); self.seen=set(); self.edges={}; self.tables={}; self.catalog=[]; self.excluded=set(); self.optional=set(); self.last_request=0
    def normalize(self, raw, parent):
        raw=raw.strip().replace('\\','/')
        if not raw or raw.startswith(('#','javascript:','data:','mailto:','tel:')): return None
        try:
            u=urlsplit(urljoin(parent,raw)); p=unquote(u.path)
            if u.scheme not in ('http','https') or u.netloc.lower()!=self.host.lower(): return None
            if any(x in ('.','..') for x in p.split('/')) or '\x00' in p: return None
            return urlunsplit((urlsplit(self.base).scheme,self.host,quote(p,safe='/%:@!$&()*+,;=-._~'),u.query,''))
        except ValueError: return None
    def allowed(self,url,resource=False):
        p=urlsplit(url).path; ext=suffix(url)
        if ext in ARCHIVES and self.args.no_archive: return False
        if p.startswith(self.prefix) or p in (f'/tjnj/tjnj{self.year}.htm',f'/tjnj/nj{self.year%100:02d}.htm'): return True
        # Shared resources and official archive files only, not unrelated navigation.
        if ext in ARCHIVES and p.startswith(('/tjnj/','/cmsres/','/image/')): return True
        if ext in ASSETS and p.startswith('/tjnj/') and not re.match(r'/tjnj/\d{4}tjnj/',p): return True
        return resource and ext in ASSETS and p.startswith(('/image/','/images/','/css/','/js/','/cmsres/','/static/'))
    def add(self,raw,parent,resource=False,optional=False):
        u=self.normalize(raw,parent)
        if not u or not self.allowed(u,resource):
            if raw and not raw.startswith(('#','javascript:','data:','mailto:','tel:')): self.excluded.add((parent,raw))
            return None
        q=parse_qs(urlsplit(u).query); target=None
        # The viewer's d1 value is a relative URL, not a file name to guess.
        if 'd1' in q:
            for val in q['d1']:
                target=self.add(val,u,resource=True) or target
            sp=urlsplit(u); u=urlunsplit((sp.scheme,sp.netloc,sp.path,'',''))
        if parent!=u: self.edges.setdefault(parent,set()).add(u)
        if target: self.edges.setdefault(parent,set()).add(target)
        if optional and u not in self.seen: self.optional.add(u)
        elif not optional: self.optional.discard(u)
        if u not in self.seen:
            self.seen.add(u); (self.archive_queue if suffix(u) in ARCHIVES else self.queue).append(u)
        return target or u
    def local_path(self,url):
        u=urlsplit(url); parts=PurePosixPath(unquote(u.path)).parts[1:]
        if any(x in ('..','.') or '\\' in x for x in parts): raise ValueError('unsafe path')
        p=self.root/'raw'/Path(*parts)
        if u.path.endswith('/') or not parts: p=p/'index.html'
        if u.query: p=p.with_name(p.stem+'__q_'+hashlib.sha256(u.query.encode()).hexdigest()[:12]+p.suffix)
        if not p.resolve().is_relative_to(self.root.resolve()): raise ValueError('unsafe path')
        return p
    def record(self,url,path,status,n=0,digest='',ctype='',final='',error=''):
        self.db.execute('INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?,?)',(url,str(path.relative_to(self.root)),status,n,digest,ctype,final,error,now())); self.db.commit()
    def request(self,url):
        current=url
        for _ in range(6):
            wait=self.args.delay-(time.monotonic()-self.last_request)
            if wait>0: time.sleep(wait)
            self.last_request=time.monotonic()
            r=self.session.get(current,stream=True,timeout=(self.args.timeout,self.args.timeout),allow_redirects=False)
            if r.is_redirect:
                loc=r.headers.get('Location',''); r.close(); dest=self.normalize(loc,current)
                if not dest or not self.allowed(dest,True): raise RuntimeError(f'redirect outside scope: {loc}')
                current=dest; continue
            return r,current
        raise RuntimeError('too many redirects')
    def fetch(self,url):
        path=self.local_path(url); path.parent.mkdir(parents=True,exist_ok=True)
        old=self.db.execute('SELECT status,bytes,sha256,content_type,final_url FROM files WHERE url=?',(url,)).fetchone()
        if not self.args.refresh and old and old[0]=='ok' and path.is_file() and path.stat().st_size==old[1] and sha(path)==old[2]:
            return path,old[3],old[4],True
        tmp=path.with_name(path.name+'.part'); error=''; status='failed'
        for attempt in range(self.args.retries+1):
            try:
                logging.info("%s GET attempt %d/%d %s",self.year,attempt+1,self.args.retries+1,url)
                r,final=self.request(url)
                with r:
                    if r.status_code in (404,410): status='not_found'; raise FileNotFoundError(f'HTTP {r.status_code}')
                    r.raise_for_status(); ct=r.headers.get('Content-Type','').lower(); h=hashlib.sha256(); n=0
                    size=r.headers.get('Content-Length')
                    started=last_progress=time.monotonic()
                    logging.info('%s HTTP %s size=%s %s',self.year,r.status_code,size or 'unknown',url)
                    with tmp.open('wb') as f:
                        for chunk in r.iter_content(128*1024):
                            if chunk:
                                f.write(chunk); h.update(chunk); n+=len(chunk)
                                tick=time.monotonic()
                                if tick-last_progress>=5:
                                    logging.info('%s downloading %.2f MiB / %s at %.2f MiB/s %s',self.year,n/1048576,('%0.2f MiB'%(int(size)/1048576)) if size and size.isdigit() else 'unknown',n/1048576/max(tick-started,0.001),url)
                                    last_progress=tick
                    if n==0: raise ValueError('empty response')
                    size=r.headers.get('Content-Length')
                    if size and not r.headers.get('Content-Encoding') and n!=int(size): raise ValueError('incomplete response')
                    with tmp.open('rb') as f: head=f.read(4096)
                    ext=suffix(url)
                    if ext in ARCHIVES|{'.pdf','.xls','.xlsx'} and ('text/html' in ct or re.search(rb'<(?:!doctype\s+html|html)\b',head,re.I)):
                        # Some legacy .xls are real HTML tables; retain only these.
                        if ext!='.xls' or b'<table' not in head.lower(): raise ValueError('HTML returned instead of requested file')
                    if ext=='.zip' and not head.startswith((b'PK\x03\x04',b'PK\x05\x06',b'PK\x07\x08')): raise ValueError('invalid ZIP signature')
                    if ext=='.pdf' and b'%PDF-' not in head[:1024]: raise ValueError('invalid PDF signature')
                    if ext=='.xlsx' and not head.startswith(b'PK'): raise ValueError('invalid XLSX signature')
                    os.replace(tmp,path); self.record(url,path,'ok',n,h.hexdigest(),ct,final); return path,ct,final,False
            except (requests.RequestException,OSError,ValueError,RuntimeError) as e:
                error=str(e); tmp.unlink(missing_ok=True)
                logging.warning('%s attempt %d/%d failed: %s — %s',self.year,attempt+1,self.args.retries+1,url,error)
                if isinstance(e,FileNotFoundError): break
                if isinstance(e,requests.HTTPError) and e.response is not None and e.response.status_code in (401,403): break
                if attempt<self.args.retries:
                    retry_after=0
                    if isinstance(e,requests.HTTPError) and e.response is not None:
                        try: retry_after=float(e.response.headers.get('Retry-After',0))
                        except ValueError: pass
                    pause=max(retry_after,min(30,2**attempt))
                    logging.info('%s retry in %.1fs: %s',self.year,pause,url)
                    time.sleep(pause)
        self.record(url,path,status,error=error); return None,'',url,False
    def parse(self,url,path,ctype,final):
        ext=suffix(url)
        if ext not in HTML|{'.css','.js'} and 'text/html' not in ctype: return
        if ext in {'.css','.js'}:
            raw=path.read_bytes().decode('utf-8',errors='replace'); soup=None
        else:
            soup=BeautifulSoup(path.read_bytes(),'html.parser'); raw=str(soup)
            self.tables[url]=any(len(t.find_all('tr'))>=2 and len(t.find_all('td'))>=2 for t in soup.find_all('table'))
            base_tag=soup.find('base',href=True)
            if base_tag: final=urljoin(final,base_tag['href'])
            for tag in soup.find_all(True):
                for attr in ('href','src','background','data','poster','action'):
                    value=tag.get(attr)
                    if not isinstance(value,str) or value.startswith('javascript:'): continue
                    label=' '.join(tag.stripped_strings)
                    target=self.add(value,final,resource=tag.name not in ('a','area','form'))
                    if target: self.edges.setdefault(url,set()).add(target)
                    if url==self.entry and tag.name=='a' and label and (re.match(r'^表\s*\d',label) or re.match(r'^\d+\.\d+',label)):
                        self.catalog.append((label,target or '',value))
                for attr in ('onclick','onload','onmouseover','href'):
                    active_attr=str(tag.get(attr,''))
                    if attr=='href' and not active_attr.startswith('javascript:'): continue
                    for value in FILE_RE.findall(active_attr):
                        target=self.add(value,final,True)
                        if target:
                            self.edges.setdefault(url,set()).add(target)
                            label=' '.join(tag.stripped_strings)
                            if url==self.entry and tag.name=='a' and (re.match(r'^表\s*\d',label) or re.match(r'^\d+\.\d+',label)):
                                self.catalog.append((label,target,active_attr))
                if tag.get('srcset'):
                    for item in tag['srcset'].split(','):
                        if item.strip(): self.add(item.strip().split()[0],final,True)
            for tag in soup.find_all('meta',attrs={'http-equiv':re.compile('refresh',re.I)}):
                m=re.search(r'url\s*=\s*(.+)',tag.get('content',''),re.I)
                if m: self.add(m.group(1).strip(' \"\''),final,True)
        # Handles literal file names in inline JavaScript, frames, and CSS.
        # Do not scan table text for pseudo-links; scan only active markup.
        active=raw if soup is None else '\n'.join(t.get_text() for t in soup.find_all(['script','style']))+'\n'+'\n'.join(str(t.get('style',''))+' '+str(t.get('href','')) for t in soup.find_all(True))
        for value in FILE_RE.findall(active)+CSS_RE.findall(active):
            target=self.add(value,final,True)
            if target: self.edges.setdefault(url,set()).add(target)
        # Verified 2025 example: C0105.htm -> C01/C0105B.htm. Only probe the
        # conventional B page for root-level table shells without a real table.
        m=TABLE_ROOT.fullmatch(urlsplit(url).path)
        if m and not self.tables.get(url): self.probe_table(url)
    def probe_table(self,url):
        m=TABLE_ROOT.fullmatch(urlsplit(url).path)
        if m:
            stem=m.group(2); sub=f'C{m.group(3)}'
            for tail in ('B','A'):
                self.add(f'{self.prefix}{sub}/{stem}{tail}.htm',url,True,optional=True)
    def coverage(self,target):
        pending=[target]; seen=set()
        while pending:
            u=pending.pop()
            if u in seen or not u: continue
            seen.add(u)
            if u!=self.entry and not re.fullmatch(r'/tjnj/nj\d+\.htm',urlsplit(u).path) and self.tables.get(u): return 'html_table_found',u
            if suffix(u) in {'.xls','.xlsx','.pdf','.csv'} and self.db.execute("SELECT 1 FROM files WHERE url=? AND status='ok'",(u,)).fetchone(): return 'data_file_found',u
            # Do not follow shared navigation back to the index/viewer.
            if u==self.entry or re.fullmatch(r'/tjnj/nj\d+\.htm',urlsplit(u).path): continue
            pending.extend(v for v in self.edges.get(u,()) if urlsplit(v).path.startswith(self.prefix))
        return 'unresolved',''
    def run(self):
        self.add(self.entry,self.entry); count=0; cached=0; ok=0; failed=[]
        while self.queue or self.archive_queue:
            if self.args.limit and count>=self.args.limit: break
            u=(self.queue if self.queue else self.archive_queue).popleft(); count+=1
            logging.info('%s [%d done, %d web, %d archives pending] %s',self.year,count-1,len(self.queue),len(self.archive_queue),u)
            path,ctype,final,hit=self.fetch(u)
            if path:
                ok+=1; cached+=hit; self.parse(u,path,ctype,final)
            else:
                failed.append(u)
                self.probe_table(u)
            logging.info('%s: %s processed, %s OK (%s cached), %s web + %s archives queued; %s',self.year,count,ok,cached,len(self.queue),len(self.archive_queue),'CACHED' if hit else 'OK' if path else 'FAILED')
        cols=['url','path','status','bytes','sha256','content_type','final_url','error','updated_at']
        rows=self.db.execute('SELECT '+','.join(cols)+' FROM files ORDER BY url').fetchall(); write_csv(self.root/'manifest.csv',cols,rows)
        write_csv(self.root/'failures.csv',cols,[r for r in rows if r[2]!='ok' and r[0] in self.seen and r[0] not in self.optional])
        write_csv(self.root/'excluded_links.csv',['parent_url','raw_reference'],sorted(self.excluded))
        catalog=[(title,target,raw,*self.coverage(target)) for title,target,raw in dict.fromkeys(self.catalog)]
        write_csv(self.root/'catalog.csv',['title','target_url','original_href','coverage','data_url'],catalog)
        unresolved=sum(r[3]=='unresolved' for r in catalog); required_failed=[u for u in failed if u not in self.optional]
        entry_ok=self.entry not in failed and count>0
        status='ENTRY_UNAVAILABLE' if not entry_ok else 'PARTIAL' if required_failed or unresolved or self.queue or self.archive_queue or not catalog else 'LINKED_CRAWL_OK'
        summary=dict(year=self.year,status=status,processed=count,successful=ok,cached=cached,failed=len(required_failed),optional_probe_failures=len(failed)-len(required_failed),catalog_tables=len(catalog),unresolved_tables=unresolved,pending=len(self.queue)+len(self.archive_queue),pending_archives=len(self.archive_queue),checked_at=now(),scope='reachable linked resources; coverage is heuristic, not a server inventory')
        (self.root/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); self.db.close(); self.session.close(); return summary

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--years',nargs='+',type=int,default=list(range(2026,2020,-1))); p.add_argument('--output',type=Path,default=Path('shanghai_yearbooks')); p.add_argument('--delay',type=float,default=.5,help='minimum seconds between requests'); p.add_argument('--timeout',type=float,default=45); p.add_argument('--retries',type=int,default=3); p.add_argument('--refresh',action='store_true',help='re-fetch cached files'); p.add_argument('--no-archive',action='store_true',help='skip large disc archives'); p.add_argument('--limit',type=int,default=0,help='maximum resources per edition; 0=unlimited (smoke testing)'); args=p.parse_args()
    if any(y<1900 or y>2100 for y in args.years) or args.delay<0 or args.timeout<=0 or args.retries<0 or args.limit<0: p.error('invalid arguments')
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s'); summaries=[]
    for year in dict.fromkeys(args.years):
        s=Crawler(year,args.output,args).run(); summaries.append(s); print(json.dumps(s,ensure_ascii=False))
    args.output.mkdir(parents=True,exist_ok=True); (args.output/'summary.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if all(s['status']=='LINKED_CRAWL_OK' for s in summaries) else 2
if __name__=='__main__': raise SystemExit(main())
