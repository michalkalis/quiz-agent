import json,sys
c=''
for q in json.load(open(sys.argv[1])):
    k=q['tags'][2].rsplit('-',1); o=q['possible_answers']
    if k[0]!=c: c=k[0]; print('##',c)
    print(k[1],q['question'],('['+'/'.join(o.values())+']') if o else '','=>',o[q['correct_answer']] if o else q['correct_answer'])
