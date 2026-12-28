"""Compact list of the approved files for reading by the driver. Usage: dumpread.py <lang>"""
import json,glob,sys
for f in sorted(glob.glob(f'approved-fun8-{sys.argv[1]}_*.json')):
    print('##',f.split('_')[1][:-5])
    for q in json.load(open(f)):
        o=q.get('possible_answers'); o=list(o.values()) if isinstance(o,dict) else o
        print(q['id'][:8],q['difficulty'][0],q['question'],'=>',q['correct_answer'],('['+' / '.join(o)+']') if o else '')
