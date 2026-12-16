from types import SimpleNamespace as NS
import pytest
try:
    from backend.adaptive_review import review_content, selected_model, SECONDARY, REVIEW_MODEL, merge
    from backend.public_corroboration import collect, compare, plan_queries, normalize_web_url, acceptable_url
except ModuleNotFoundError as e:
    if e.name != 'backend': raise
    from adaptive_review import review_content, selected_model, SECONDARY, REVIEW_MODEL, merge
    from public_corroboration import collect, compare, plan_queries, normalize_web_url, acceptable_url

class Report(NS):
    def model_copy(self, *, update): return Report(**(vars(self)|update))

def report(risk='Low observed risk', indicators=None, warnings=None, status='complete'):
    return Report(content_risk=risk, indicators=indicators or [], warnings=warnings or [],
                  analysis_status=status, reasoning='Primary reasoning', model='qwen2.5:3b-instruct',
                  model_attempts=1, model_seconds=2., seconds=3.)

def indicator(category='fee',severity='high',certainty='confirmed_in_text'):
    return NS(category=category,severity=severity,certainty=certainty)

@pytest.mark.parametrize('risk,warning,expected',[('Low observed risk',[],1),('High risk',['Excluded 1 model proposals'],1),('Insufficient information',[],2),('Low observed risk',['Excluded 1 model proposals'],2)])
def test_routing(monkeypatch,risk,warning,expected):
    monkeypatch.setenv('JOBSHIELD_ADAPTIVE_REVIEW','1'); calls=[]
    def assess(text, capture=None):
        calls.append(REVIEW_MODEL.get()); return report(risk,warnings=warning)
    review_content(assess,'test',ready=lambda:True)
    assert len(calls)==expected and calls[0] is None and REVIEW_MODEL.get() is None
    if expected==2: assert calls[1]==SECONDARY

def test_unavailable(monkeypatch):
    monkeypatch.setenv('JOBSHIELD_ADAPTIVE_REVIEW','1')
    result=review_content(lambda *a,**k:report('Insufficient information'),'test',ready=lambda:False)
    assert result.model_attempts==1 and 'unavailable' in result.warnings[-1]

def test_long_document(monkeypatch):
    monkeypatch.setenv('JOBSHIELD_ADAPTIVE_REVIEW','1')
    result=review_content(lambda *a,**k:report('Insufficient information'),'a'*3501,ready=lambda:True)
    assert result.model_attempts==1

def test_merge_preserves_serious_and_partial():
    a=report('High risk',[indicator()],status='partial'); b=report()
    result=merge(a,b)
    assert result.content_risk=='High risk' and result.analysis_status=='partial' and result.model_attempts==2

def test_secondary_adds_grounded_indicator():
    result=merge(report(), report('High risk',[indicator()]))
    assert result.content_risk=='High risk' and len(result.indicators)==1

def test_no_weakening_uncertainty():
    assert merge(report('Insufficient information'),report()).content_risk=='Insufficient information'

def test_scope():
    token=REVIEW_MODEL.set(SECONDARY)
    try:
        assert selected_model('primary',type('ModelAssessment',(),{}))==SECONDARY
        assert selected_model('primary',type('SemanticFields',(),{}))=='primary'
    finally: REVIEW_MODEL.reset(token)

JOB=NS(company_name='orthern Water Supply Company (NWSC)',job_title='Paid Internship Programme',employment_type='Internship')
AD='Northern Water Supply Company (NWSC) Paid Internship Programme. Graduates receive monthly supervised training assignments. Complete the screening assessment before selection. Successful candidates attend a six month structured orientation. Applications close on December twenty fifth.'

def sanitize(v): return v if isinstance(v,str) and '@' not in v and '://' not in v else ''

def test_query(): assert plan_queries(JOB,sanitize)[0]=='NWSC paid internship programme'
def test_private_query(): assert not plan_queries(NS(company_name='private@example.com',job_title='Internship'),sanitize)
def test_typo_match(): assert len(compare(JOB,AD,'Internship',AD))==3
def test_unrelated(): assert compare(JOB,AD,'Internship',AD.replace('Northern Water Supply Company','Southern Transport Service Group')) is None
def test_short(): assert compare(JOB,AD,'Internship','Northern Water Supply Company Internship') is None
@pytest.mark.parametrize('value,expected',[('www.example.org','https://www.example.org'),('https://example.org','https://example.org'),('www.example.org@evil.org','www.example.org@evil.org')])
def test_normalize(value,expected): assert normalize_web_url(value)==expected
@pytest.mark.parametrize('url',['http://example.org','https://a@b.org','https://b.org:123','https://b.org/a b'])
def test_unsafe_url(url): assert not acceptable_url(url)
def test_collect():
    def fetch(url): return url,'2026-12-08',('Internship',None,AD,[])
    result=collect(JOB,AD,sanitize=sanitize,search=lambda q:['https://one.example/a','https://two.example/a','https://one.example/b'],fetch=fetch,registered=lambda h:h)
    assert len(result['sources'])==2 and len(result['queries'])==2

def test_no_snippet_only():
    result=collect(JOB,AD,sanitize=sanitize,search=lambda q:['https://one.example/a'],fetch=lambda url:(url,'stamp',('Internship',None,'short',[])),registered=lambda h:h)
    assert not result['sources']

def test_single_review_budget(monkeypatch):
    monkeypatch.setenv('JOBSHIELD_ADAPTIVE_REVIEW','1')
    import importlib
    module=importlib.import_module(review_content.__module__)
    token=module.REVIEW_BUDGET.set(1)
    try:
        primary=lambda *a,**k:report('Insufficient information')
        assert review_content(primary,'short',ready=lambda:True).model_attempts==2
        assert review_content(primary,'short',ready=lambda:True).model_attempts==1
    finally: module.REVIEW_BUDGET.reset(token)

def test_comparison_escalates_only_unresolved(monkeypatch):
    monkeypatch.setenv('JOBSHIELD_ADAPTIVE_REVIEW','1')
    import importlib
    module=importlib.import_module(review_content.__module__)
    accepted=NS(field='job_title',relation='match'); pending=NS(field='qualifications',relation='different_or_partial')
    calls=[]
    def compare_fields(items,text,capture):
        calls.append((REVIEW_MODEL.get(),items))
        if REVIEW_MODEL.get(): return [NS(field='qualifications',relation='conflict')],'complete',0
        return items,'complete',1
    result,status,rejected,note=module.review_comparisons(compare_fields,[accepted,pending],'short',None,ready=lambda:True)
    assert result[0] is accepted and result[1].relation=='conflict' and calls[1][1]==[pending]
    assert rejected==1 and '1 additional' in note and REVIEW_MODEL.get() is None

def test_disabled(monkeypatch):
    monkeypatch.delenv('JOBSHIELD_ADAPTIVE_REVIEW',raising=False)
    def no_ready(): raise AssertionError('Disabled review must not check Ollama')
    assert review_content(lambda *a,**k:report('Insufficient information'),'short',ready=no_ready).model_attempts==1

def test_scope_restored_on_exception(monkeypatch):
    monkeypatch.setenv('JOBSHIELD_ADAPTIVE_REVIEW','1')
    def assess(*a,**k):
        if REVIEW_MODEL.get(): raise RuntimeError('simulated error')
        return report('Insufficient information')
    with pytest.raises(RuntimeError): review_content(assess,'short',ready=lambda:True)
    assert REVIEW_MODEL.get() is None
