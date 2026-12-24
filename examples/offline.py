"""A trusted local respondent for examples/exchange.json only."""
from pathlib import Path
import argparse
from quality_engine.contracts import read,pretty
from quality_engine.exchange import reply


def respond(job):
    row = job['payload']['request']['input']
    if row['left'] and row['right']:
        return reply(job,dict(status='error'))
    return reply(job,dict(status='ok',value={'any':row['left'] or row['right']}))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('job',type=Path)
    parser.add_argument('answer',type=Path)
    args = parser.parse_args()
    answer = respond(read(args.job))
    with args.answer.open('x',encoding='utf8') as f:
        f.write(pretty(answer))
