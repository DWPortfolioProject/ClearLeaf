"""Read-only progress observation and local browser controls; never changes extracted facts."""
import json
import math
import statistics
import time
from datetime import datetime, timezone
from .extraction import Ollama, OutputLimitError, baseline
from .source_layout import chunks


def recent_call_times(store, model):
    with store.connect() as db:
        rows=db.execute("SELECT metadata FROM jobs WHERE status='complete' ORDER BY finished DESC LIMIT 30").fetchall()
    seconds=[]
    for row in rows:
        try:data=json.loads(row[0] or '{}')
        except (ValueError,TypeError):continue
        if not isinstance(data,dict) or data.get('model')!=model or data.get('thinking') is True:continue
        calls=data.get('calls',[])
        if not isinstance(calls,list):continue
        for call in calls:
            if not isinstance(call,dict):continue
            try:duration=((call.get('total_duration') or 0)-(call.get('load_duration') or 0))/1e9
            except (TypeError,ValueError):continue
            if call.get('done_reason')=='stop' and math.isfinite(duration) and .05<duration<600:seconds.append(duration)
    return seconds[:30]


def plain_error(error):
    """What went wrong, in words a non-technical person can act on. The original text stays in the job record."""
    text=str(error or '').strip()
    low=text.casefold()
    if any(mark in low for mark in ('validation error','invalid extraction','line reference is outside','evidence quote','evidence span')):
        return 'The AI gave an answer for this document that the app could not use.'
    if 'length limit' in low or 'output limit' in low:
        return 'Part of this document was too long for the AI to read in one go.'
    if 'not installed' in low:
        return 'The AI model is not installed on this computer.'
    if any(mark in low for mark in ('connection','max retries','refused','timed out','timeout','loopback')):
        return 'The AI service is not running or did not answer. Start the app with the launcher and try again.'
    if 'no usable text' in low or 'no readable text' in low:
        return 'No readable text was found in this file. Try a clearer copy.'
    if 'interrupted' in low or 'app stopped' in low:
        return 'The app was closed while this referral was being read.'
    if not text:
        return 'Reading this referral did not finish.'
    # Messages the app wrote itself are already plain; anything long or technical is replaced.
    return text if len(text)<=170 and not any(mark in low for mark in ('traceback','pydantic','exception','errno','http')) else 'Something went wrong while reading this referral.'


class ProcessingProgress:
    def __init__(self, emit, history=(), clock=time.monotonic):
        self.emit=emit;self.clock=clock;self.started=clock();self.history=list(history);self.live=[]
        self.state='running';self.stage='Reading documents';self.detail='Preparing the source files'
        self.fraction=.02;self.expected=0;self.sections=0;self.documents=[];self.index=-1
        self.current=None;self.pending=None;self.done_lines=set();self.call_started=None
        self.remaining=None

    def publish(self):
        times=self.live or self.history
        remaining=self.remaining
        if remaining is None and self.stage in ('Reading source sections','Retrying source section','Splitting a long section') and times:
            units=max(1,self.expected-self.sections)
            typical=statistics.median(times)
            remaining=[max(1,math.ceil(typical*.65*units)),max(2,math.ceil(typical*1.8*units+2))]
        data=dict(state=self.state,stage=self.stage,detail=self.detail,progress=min(.95,self.fraction) if self.state=='running' else self.fraction,
                  elapsed=max(0,self.clock()-self.started),remaining=remaining)
        self.emit(data)
        return data

    def reading(self, filename, index, total):
        self.stage='Reading documents';self.detail=f'Document {index+1} of {total}: {filename}. Scanned pages may take longer.'
        self.fraction=.03+.12*index/max(1,total);self.publish()

    def plan(self, documents, budget):
        self.documents=documents;self.stage='Checking the local model';self.detail='Preparing extraction';self.expected=0
        for doc in documents:
            if doc.status!='complete':continue
            try:
                analysis=baseline(doc)
                covered={(b['page'],n) for b in analysis.document_details.get('blocks',[]) for n in range(b['start'],b['end']+1)}
                for page,rows in chunks(doc,analysis,budget):
                    if analysis.document_type=='other' or analysis.document_details.get('warnings') or any(r['text'].strip() and (page,r['line']) not in covered for r in rows):self.expected+=1
            except ValueError:
                # The real extraction supplies its actionable error; estimation cannot replace it.
                self.expected+=1
        self.fraction=.15;self.publish()

    def service_message(self, message):
        self.index+=1
        self.stage='Reading source sections';self.detail=f'Document {self.index+1} of {len(self.documents)}: '+message.removeprefix('Reading ')
        self.fraction=.15+.7*self.index/max(1,len(self.documents));self.publish()

    def request(self, content):
        payload,end=json.JSONDecoder().raw_decode(content)
        repair='Previous response failed validation' in content[end:]
        if self.pending and not repair:self._commit()
        self.pending=None;self.current={(payload['document_id'],payload['page'],r['line']) for r in payload['source_lines']}
        self.stage='Retrying source section' if repair else 'Reading source sections'
        self.detail=f"Document {self.index+1} of {len(self.documents)} · Page {payload['page']} · Section {self.sections+1} of about {max(self.expected,self.sections+1)}"+(' · Checking a repaired response' if repair else '')
        self.call_started=self.clock();self.publish()

    def _commit(self):
        if self.pending and not self.pending<=self.done_lines:
            self.done_lines.update(self.pending);self.sections+=1
        self.pending=None
        self.fraction=max(self.fraction,.15+.65*self.sections/max(1,self.expected))

    def response(self):
        duration=self.clock()-self.call_started
        if duration>.05:self.live.append(duration)
        self.pending=self.current

    def length_failure(self):
        self.pending=None;self.expected+=1;self.stage='Splitting a long section'
        self.detail='The answer reached its length limit. Reading smaller source sections; the estimate may increase.'
        self.publish()

    def document_done(self):
        self._commit();self.stage='Checking the extracted details';self.detail='Validating evidence, patient identity and office requirements'
        self.publish()

    def finish(self, error=None):
        self.state='error' if error else 'complete';self.stage='Processing stopped' if error else 'Processing finished'
        self.detail=plain_error(error)+' Use "Try again" below.' if error else 'Results are available. Staff review is still required; processing finished does not mean referral ready.'
        if not error:self.fraction=1
        self.remaining=None
        return self.publish()


class ObservedOllama(Ollama):
    def __init__(self, progress, *args, **kwargs):
        super().__init__(*args,**kwargs);self.observer=progress

    def complete(self, system, content, schema):
        self.observer.request(content)
        try:
            result=super().complete(system,content,schema)
        except OutputLimitError:
            self.observer.length_failure();raise
        self.observer.response()
        return result

    def extract(self, doc):
        result=super().extract(doc)
        self.observer.document_done()
        return result


def saved_progress(store, case):
    idle=dict(state='idle',stage='Ready for documents',detail='Progress and a remaining-time estimate appear here during processing.',progress=0,elapsed=0,remaining=None)
    if not case:return idle
    with store.connect() as db:
        job=db.execute('SELECT * FROM jobs WHERE case_id=? ORDER BY started DESC LIMIT 1',(case['id'],)).fetchone()
    if not job or case['status'] in ('new','pending'):return idle
    elapsed=max(0,(datetime.fromisoformat(job['finished'])-datetime.fromisoformat(job['started'])).total_seconds()) if job['finished'] else max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(job['started'])).total_seconds())
    if case['status']=='processing':return dict(idle,state='running',stage='Processing in another window',detail='Keep the processing window open. Reload this view to see its latest result.',elapsed=elapsed,progress=.1)
    if case['status'] in ('processing_failed','interrupted'):
        return dict(idle,state='error',stage='Processing stopped',detail=plain_error(job['error'] or 'interrupted')+' Use "Try again" below.',elapsed=elapsed)
    return dict(idle,state='complete',stage='Last processing finished',detail='Staff review is still required. A finished run does not mean the referral is complete.',progress=1,elapsed=elapsed)


def script_data(value):
    return json.dumps(value,ensure_ascii=True).replace('<',r'\u003c').replace('&',r'\u0026')


def progress_html(data):
    payload=script_data(data)
    return '''<!doctype html><html><head><style>
body{margin:0;font:14px/1.5 "Segoe UI",Arial,sans-serif;color:#22352e;background:#f6f8f6}section{padding:10px 0;border-bottom:1px solid #dce3dd}.row{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}strong{font-weight:650}.time,#detail{font-size:12px;color:#596b62}progress{display:block;width:100%;height:7px;accent-color:#245b45;margin:8px 0 5px}progress::-webkit-progress-bar{background:#dce3dd;border-radius:4px}progress::-webkit-progress-value{background:#245b45;border-radius:4px}#detail{overflow-wrap:anywhere}.error strong{color:#923c32}@media(prefers-reduced-motion:reduce){*{animation:none!important}}
</style></head><body><section id="panel" aria-label="Processing status"><div class="row"><strong id="stage" role="status"></strong><span class="time"><span id="elapsed"></span><span id="eta"></span></span></div><progress id="bar" max="100" aria-label="Processing progress"></progress><div id="detail"></div></section><script>
const data='''+payload+''';const mounted=Date.now();
document.getElementById('stage').textContent=data.stage;document.getElementById('detail').textContent=data.detail;
document.getElementById('panel').className=data.state;document.getElementById('bar').value=Math.round(data.progress*100);
function duration(n){n=Math.max(0,Math.round(n));return n<60?n+'s':Math.floor(n/60)+'m '+String(n%60).padStart(2,'0')+'s';}
function tick(){const age=data.state==='running'?(Date.now()-mounted)/1000:0;document.getElementById('elapsed').textContent=data.state==='idle'?'':('Elapsed '+duration(data.elapsed+age));let eta='';if(data.state==='running'){if(data.remaining){const lo=Math.max(1,Math.ceil(data.remaining[0]-age)),hi=Math.ceil(data.remaining[1]-age);eta=hi>0?' · About '+duration(lo)+'–'+duration(Math.max(lo,hi))+' remaining':' · Taking longer than estimated; still processing';}else{eta=' · Estimating remaining time…';}}document.getElementById('eta').textContent=eta;}tick();if(data.state==='running')setInterval(tick,1000);
</script></body></html>'''


def copy_button_html(text, disabled=False, label=None, done=None, aria=None):
    """Copy button; label/done/aria override the referral-details wording for other copy targets."""
    page=_copy_button_template(text, disabled)
    if label is None and done is None and aria is None:
        return page
    from html import escape
    head,script=page.split('<script>',1)
    if aria: head=head.replace('aria-label="Copy all populated referral details"','aria-label="'+escape(aria)+'"')
    if label:
        head=head.replace('<span id="label">Copy referral details</span>','<span id="label">'+escape(label)+'</span>')
        script=script.replace("copied?'Copied':'Copy referral details';","copied?'Copied':"+script_data(label)+";")
    if done: script=script.replace("copied?'All populated saved details copied.':","copied?"+script_data(done)+":")
    return head+'<script>'+script


def _copy_button_template(text, disabled=False):
    if disabled:text=''
    return '''<!doctype html><html><head><style>
body{margin:0;font:13px/1.4 "Segoe UI",Arial,sans-serif;color:#22352e;background:transparent}button{font:inherit;color:#245b45;background:#fff;border:1px solid #dce3dd;border-radius:7px;min-height:40px;width:100%;padding:8px 10px;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:7px}button:hover{background:#e7f0e8}button:focus-visible{outline:3px solid #226bc2;outline-offset:-3px}button:disabled{cursor:default;color:#596b62;background:#edf2ed}#status{font-size:12px;margin-top:3px;color:#596b62}textarea{width:95%;height:100px}
</style></head><body><button id="copy"'''+(' disabled' if disabled else '')+''' aria-label="Copy all populated referral details"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><rect x="5" y="5" width="9" height="9" rx="1"/><path d="M10 2H3a1 1 0 0 0-1 1v7"/></svg><span id="label">Copy referral details</span></button><div id="status" role="status" aria-live="polite"></div><script>
const text='''+script_data(text)+''';const button=document.getElementById('copy');
button.addEventListener('click',async()=>{let copied=false;try{if(navigator.clipboard){await navigator.clipboard.writeText(text);copied=true;}}catch(e){}
if(!copied){const field=document.createElement('textarea');field.value=text;field.setAttribute('aria-label','Referral details to copy');document.body.appendChild(field);field.focus();field.select();try{copied=document.execCommand('copy');}catch(e){}if(copied)field.remove();}
document.getElementById('label').textContent=copied?'Copied':'Copy referral details';document.getElementById('status').textContent=copied?'All populated saved details copied.':'Copy was blocked. Select the text and press Ctrl+C.';
});</script></body></html>'''
