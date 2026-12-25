"""Version 1 offline request/result exchange and strict mock consumer."""
from .contracts import digest, keys, label, require

STATES = ('PAUSED','HOLD','OBSERVED_PASS')


def envelope(kind, payload):
    return dict(schema=1,kind=kind,payload=payload,checksum=digest([1,kind,payload]))


def unpack(message, kind):
    keys(message,('schema','kind','payload','checksum'))
    require(type(message['schema']) is int and message['schema']==1 and message['kind']==kind,
            'unsupported message')
    payload = message['payload']
    require(message['checksum']==digest([1,kind,payload]),'corrupt message')
    return payload


def request_message(options):
    return envelope('SOVIA.QA.REQUEST',options)


def options(message):
    payload = unpack(message,'SOVIA.QA.REQUEST')
    keys(payload,('adapter','seed','budget','policy'))
    require(payload['adapter'] in ('local-quota','integer-study','integer-checked',
                                    'timeline-stale','timeline-fixed','rule-pair','review-study',
                                    'review-shift','review-late','review-expired',
                                    'review-return','review-novel','review-after',
                                    'review-local','review-partial','review-delayed',
                                    'review-revision','review-renewed','review-unmarked',
                                    'review-monitor','review-resampled',
                                    'pair-declared','pair-inferred','pair-reuse','pair-except',
                                    'quota-recheck','quota-regression','quota-overlap','quota-stop'),
            'unregistered adapter')
    require(type(payload['seed']) is int and type(payload['budget']) is int,'invalid request')
    from .campaign import POLICIES
    name = payload['adapter']
    minimum = (93 if name.startswith('timeline-') else 100 if name.startswith('quota-')
               else 92 if name.startswith('pair-') else 68 if name.startswith('review-') else
               {'local-quota':49,'rule-pair':20}.get(name,26))
    require(payload['policy'] in POLICIES and minimum<=payload['budget']<=8192,'unsupported settings')
    return {k:v for k,v in payload.items() if k!='adapter'}


def result_message(report):
    costs = report['costs']
    return envelope('SOVIA.QA.RESULT',dict(run_id=report['run_id'],plan_id=report['plan_id'],
                    evidence_id=report['evidence_id'],status=report['status'],calls=costs['calls'],
                    budget=costs['budget'],counts=report.get('counts',{}),
                    release='NOT_AUTHORIZED',independent='NOT_RUN'))


def consume(message, *, plan_id):
    data = unpack(message,'SOVIA.QA.RESULT')
    keys(data,('run_id','plan_id','evidence_id','status','calls','budget','counts',
               'release','independent'))
    label(data['run_id'])
    for k in ('plan_id','evidence_id'):
        require(type(data[k]) is str and len(data[k])==64 and
                all(c in '0123456789abcdef' for c in data[k]),'invalid identity')
    require(data['plan_id']==plan_id and data['status'] in STATES and
            data['release']=='NOT_AUTHORIZED' and data['independent']=='NOT_RUN','invalid result')
    require(type(data['calls']) is int and type(data['budget']) is int and
            0<=data['calls']<=data['budget']<=8192,'invalid cost')
    keys(data['counts'],(),('PASS','FAIL','HOLD','CANDIDATE','REJECTED','UNASSESSED'))
    require(all(type(n) is int and n>0 for n in data['counts'].values()) and
            sum(data['counts'].values())<=data['calls'],'inconsistent counts')
    require(data['status']!='OBSERVED_PASS' or set(data['counts'])=={'PASS'},'inconsistent pass')
    return dict(received=True,run_id=data['run_id'],status=data['status'],may_release=False)
