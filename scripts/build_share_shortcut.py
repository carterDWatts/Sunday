"""Build and Apple-sign the public Shortcut on macOS. No credential is bundled."""
import os,plistlib,subprocess,uuid
from pathlib import Path
root=Path(__file__).resolve().parents[1]
actions=[]
def action(name,**params):
    ident=str(uuid.uuid4()).upper();params['UUID']=ident
    actions.append({'WFWorkflowActionIdentifier':'is.workflow.actions.'+name,'WFWorkflowActionParameters':params})
    return {'Type':'ActionOutput','OutputUUID':ident,'OutputName':name}
def variable(value):return {'WFSerializationType':'WFTextTokenAttachment','Value':value}
def text(*parts):
    string='';attachments={}
    for part in parts:
        if isinstance(part,str):string+=part
        else:attachments['{%d, 1}'%len(string)]=part;string+='\ufffc'
    return {'WFSerializationType':'WFTextTokenString','Value':{'string':string,'attachmentsByRange':attachments}}
def dictionary(values):
    return {'WFSerializationType':'WFDictionaryFieldValue','Value':{'WFDictionaryFieldValueItems':[
        {'WFItemType':0,'WFKey':text(k),'WFValue':text(v) if isinstance(v,str) else v} for k,v in values.items()]}}
key=action('gettext',WFTextActionText='PASTE YOUR SUNDAY SHARING KEY')
group=str(uuid.uuid4()).upper()
action('repeat.each',WFControlFlowMode=0,GroupingIdentifier=group,WFInput=variable({'Type':'ExtensionInput'}))
resized=action('image.resize',WFImage=variable({'Type':'Variable','VariableName':'Repeat Item'}),WFImageResizeKey='Longest Edge',WFImageResizeLength=2000)
jpeg=action('image.convert',WFInput=variable(resized),WFImageFormat='JPEG',WFImageCompressionQuality=.85,WFImagePreserveMetadata=False)
encoded=action('base64encode',WFInput=variable(jpeg),WFEncodeMode='Encode',WFBase64LineBreakMode='None')
response=action('downloadurl',WFURL=os.environ['PUBLIC_ORIGIN'].rstrip('/')+'/api/share/incoming',WFHTTPMethod='POST',WFHTTPBodyType='JSON',WFHTTPHeaders=dictionary({'Authorization':text('Bearer ',key)}),WFJSONValues=dictionary({'mime':'image/jpeg','data':text(encoded)}))
message=action('getvalueforkey',WFInput=variable(response),WFDictionaryKey='message')
action('showresult',Text=text(message))
action('repeat.each',WFControlFlowMode=2,GroupingIdentifier=group)
workflow={'WFWorkflowName':'Share with Sunday','WFWorkflowClientVersion':'3030.0.4','WFWorkflowMinimumClientVersion':900,
 'WFWorkflowTypes':['ActionExtension'],'WFWorkflowInputContentItemClasses':['WFImageContentItem'],
 'WFWorkflowHasShortcutInputVariables':True,'WFWorkflowHasOutputFallback':False,
 'WFWorkflowIcon':{'WFWorkflowIconStartColor':4271458815,'WFWorkflowIconGlyphNumber':61440},
 'WFWorkflowImportQuestions':[{'ActionIndex':0,'Category':'Parameter','ParameterKey':'WFTextActionText','Text':'Paste your sharing key from Sunday → Account → Share with Sunday.','DefaultValue':''}],
 'WFWorkflowActions':actions}
unsigned=Path('/tmp/sunday-share-unsigned.shortcut');unsigned.write_bytes(plistlib.dumps(workflow,fmt=plistlib.FMT_BINARY))
subprocess.run(['shortcuts','sign','--mode','anyone','--input',str(unsigned),'--output',str(root/'web/share-with-sunday.shortcut')],check=True)
