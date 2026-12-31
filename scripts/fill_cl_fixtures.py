#!/usr/bin/env python3
"""Fill the scores the Champions League fixture file was missing and settle the round labels,
reading only the dates the file already carries. data/cl_fixtures.json was built from the
source's date feed but kept the stage and the teams only, so a finished round rendered with no
score; this reads each of those dates once and puts the source's own score on the row."""
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_cl_fixtures as bcf  # noqa: E402

ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
DATE_API = bcf.DATE_API
CL_SID = bcf.CL_SID


def main():
    path = os.path.join(DATA, 'cl_fixtures.json')
    doc = json.load(open(path, encoding='utf-8'))
    rows = doc.get('matches') or []
    if not rows:
        print('no rows to fill; leaving the file alone')
        return 1
    want = {str(m.get('id')): m for m in rows}
    dates = sorted({str(m.get('date')) for m in rows})
    got = 0
    for d in dates:
        try:
            feed = bcf.get(DATE_API % d.replace('-', ''))
        except Exception as e:
            print('date', d, 'failed', e)
            continue
        for st in feed.get('Stages') or []:
            if 'أبطال أوروبا' not in str(st.get('Snm') or '') and 'Champions League' not in str(st.get('Snm') or ''):
                continue
            for e in st.get('Events') or []:
                m = want.get(str(e.get('Eid')))
                if not m:
                    continue
                tr1, tr2 = str(e.get('Tr1') or ''), str(e.get('Tr2') or '')
                eps = str(e.get('Eps') or '')
                if tr1.isdigit() and tr2.isdigit() and eps in ('FT', 'AET', 'AP'):
                    m['score'] = tr1 + ' - ' + tr2
                    m['eps'] = eps
                    got += 1
    fixed = bcf.fix_rounds(rows)
    rows.sort(key=lambda m: (m.get('date') or '', m.get('time') or ''))
    doc['matches'] = rows
    doc['updated'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    json.dump(doc, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    with_score = sum(1 for m in rows if m.get('score'))
    print('rows', len(rows), '| scores written', got, '| rows with a score', with_score, '| rounds relabelled', fixed)
    return 0


if __name__ == '__main__':
    sys.exit(main())
