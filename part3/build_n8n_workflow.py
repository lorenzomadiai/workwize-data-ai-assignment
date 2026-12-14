"""Build an importable n8n workflow. No credentials or network calls are used here."""
from pathlib import Path
import json
import hashlib
import uuid

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / 'part3'
OUT = BASE / 'workflow'


def main():
    taxonomy = json.loads((BASE/'review/taxonomy_draft.json').read_text(encoding='utf-8'))
    sample = json.loads((BASE/'review/calibration_sample.json').read_text(encoding='utf-8'))
    csv_text = (ROOT/'tickets.csv').read_text(encoding='utf-8-sig')
    sha = hashlib.sha256((ROOT/'tickets.csv').read_bytes()).hexdigest()
    def js(name): return (OUT/name).read_text(encoding='utf-8')
    def inject(name, bindings):
        return '\n'.join('const '+key+' = '+json.dumps(value,ensure_ascii=False)+';' for key,value in bindings.items())+'\n'+js(name)
    def node(name,type_,version,position,parameters,**extra):
        return dict(id=str(uuid.uuid5(uuid.NAMESPACE_URL,'workwize/'+name)),name=name,type=type_,typeVersion=version,position=position,parameters=parameters,**extra)
    code=lambda name,pos,source:node(name,'n8n-nodes-base.code',2,pos,{'mode':'runOnceForAllItems','jsCode':source})
    nodes=[
        node('Start manually','n8n-nodes-base.manualTrigger',1,[0,200],{}),
        code('Run settings',[220,200],js('run_settings.js')),
        code('Read tickets.csv',[440,200],inject('parse_csv.js',{'csvText':csv_text})),
        code('Prepare requests',[660,200],inject('prepare_requests.js',{'taxonomy':taxonomy,'calibrationIds':[r['ticket_id'] for r in sample]})),
        node('Classify with GPT-4o','n8n-nodes-base.httpRequest',4.2,[900,200],{
            'method':'POST','url':'https://api.openai.com/v1/chat/completions',
            'authentication':'predefinedCredentialType','nodeCredentialType':'openAiApi',
            'sendBody':True,'specifyBody':'json','jsonBody':'={{ $json.request_body }}',
            'options':{'batching':{'batch':{'batchSize':4,'batchInterval':1000}},
                       'response':{'response':{'responseFormat':'json'}},'timeout':90000}},
            retryOnFail=True,maxTries=2,waitBetweenTries=3000),
        code('Validate results',[1140,200],inject('validate_results.js',{'taxonomy':taxonomy})),
        code('Export files',[1380,200],js('export_files.js'))
    ]
    note_text = json.loads((OUT/'concise_notes.json').read_text(encoding='utf-8'))
    notes=[
        ('Setup',[0,-230],440,310,note_text['Setup']),
        ('Data and units',[460,-250],430,330,note_text['Data and units']),
        ('Classification design',[910,-280],510,360,note_text['Classification design']),
        ('Preprocessing',[450,420],480,280,note_text['Preprocessing']),
        ('Execution and evaluation',[980,420],560,340,note_text['Execution and evaluation'])
    ]
    for name,pos,width,height,content in notes:
        nodes.append(node(name,'n8n-nodes-base.stickyNote',1,pos,{'content':content,'width':width,'height':height}))
    flow_names=[n['name'] for n in nodes[:7]]
    connections={a:{'main':[[{'node':b,'type':'main','index':0}]]} for a,b in zip(flow_names,flow_names[1:])}
    workflow={'name':'Workwize - Ticket classification with GPT-4o','nodes':nodes,'connections':connections,
              'active':False,'settings':{'executionOrder':'v1'},'pinData':{},'tags':[]}
    output=OUT/'workwize_ticket_classification.json'
    output.write_text(json.dumps(workflow,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Created '+str(output))
    print('Status: prepared for import; n8n execution and OpenAI credential are still required.')


if __name__=='__main__':main()
