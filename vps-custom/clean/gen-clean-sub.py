#!/usr/bin/env python3
import json, os, subprocess, base64, urllib.parse, os, fcntl, collections

def _load_env_file(path='/etc/vpngate-clean/env'):
    try:
        for ln in open(path):
            ln=ln.strip()
            if ln and not ln.startswith('#') and '=' in ln:
                k,v=ln.split('=',1); os.environ.setdefault(k.strip(),v.strip())
    except OSError:
        pass
_load_env_file()

lock=open('/tmp/gen-clean-sub.lock','w')
try:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit(0)
st=json.load(open('/opt/vpngate-clean/slots.json'))
slotmap=json.load(open('/opt/vpngate-clean/slot-map.json'))
def collect(pairs):
 items=[]
 for a,sl in pairs:
     name=a['container']
     idx=0 if name=='vpngate-clean' else int(name.replace('vpngate-clean',''))-1
     def read(f):
         return open(f'/opt/vpngate-host/slots/{idx}/{f}').read().strip()
     try:
         score=read('score.txt'); exit_cc=read('exit_cc.txt').upper()
         # Name by measured egress country, never the bound country:
         # upstream pool churns every few minutes, a hard-coded name
         # would drift from the real exit and flags would jump around.
         cc=exit_cc if len(exit_cc)==2 and exit_cc.isalpha() else a['country']
         if exit_cc != a['country']: score='0'
     except Exception:
         score='0'; cc=a['country']
     try: score=int(float(score))
     except: score=0
     items.append((score,sl,cc,a))
 return items
alloc=[slotmap['main'],slotmap['main_kr']]+slotmap['slots']
items=collect(list(zip(alloc,st['slots'])))
# Persistent order: JP main, KR main, KR multi, other countries;
# stable within each group, numbering is assigned after sorting.
items=[item for _,item in sorted(enumerate(items),key=lambda x:(x[0] if x[0]<2 else 2 if x[1][2]=='KR' else 3,x[0]))]
NAMES={"JP":"日本","KR":"韩国","RU":"俄罗斯","TH":"泰国","VN":"越南","US":"美国","AR":"阿根廷","CA":"加拿大","AU":"澳大利亚","ID":"印度尼西亚","TM":"土库曼斯坦","RO":"罗马尼亚","ES":"西班牙","AT":"奥地利","UA":"乌克兰","CH":"瑞士","HR":"克罗地亚","GB":"英国","DE":"德国","FR":"法国","NL":"荷兰","SG":"新加坡","HK":"香港","TW":"台湾","MY":"马来西亚","PH":"菲律宾","IN":"印度","BR":"巴西","MX":"墨西哥","IT":"意大利","SE":"瑞典","NO":"挪威","FI":"芬兰","DK":"丹麦","PL":"波兰","CZ":"捷克","HU":"匈牙利","GR":"希腊","PT":"葡萄牙","IE":"爱尔兰","NZ":"新西兰","ZA":"南非","TR":"土耳其","AE":"阿联酋","IL":"以色列","EG":"埃及","NG":"尼日利亚","KE":"肯尼亚","CL":"智利","CO":"哥伦比亚","PE":"秘鲁","VE":"委内瑞拉","PK":"巴基斯坦","BD":"孟加拉国","LK":"斯里兰卡","NP":"尼泊尔","KH":"柬埔寨","MM":"缅甸","LA":"老挝","MN":"蒙古","KZ":"哈萨克斯坦","UZ":"乌兹别克斯坦","GE":"格鲁吉亚","AM":"亚美尼亚","AZ":"阿塞拜疆","BY":"白俄罗斯","LT":"立陶宛","LV":"拉脱维亚","EE":"爱沙尼亚","SK":"斯洛伐克","SI":"斯洛文尼亚","BG":"保加利亚","RS":"塞尔维亚","BA":"波黑","ME":"黑山","MK":"北马其顿","AL":"阿尔巴尼亚","IS":"冰岛","LU":"卢森堡","MT":"马耳他","CY":"塞浦路斯"}
def flag_name(cc):
    cc=(cc or '').upper()
    if len(cc)==2 and cc.isalpha():
        flag=''.join(chr(0x1F1E6+ord(ch)-65) for ch in cc)
    else:
        flag='🌏'
    return flag,NAMES.get(cc,cc)
def generate(items,subfile,mark_fallback=False,main_names=False):
    nodes=[]; seen=collections.Counter(); totals=collections.Counter(cc for _,_,cc,_ in items)
    for i,(score,sl,cc,a) in enumerate(items):
        flag,zh=flag_name(cc)
        seen[cc]+=1
        if main_names and i<2:
            suffix=""  # main slots carry no number
        elif main_names and cc=='KR':
            suffix=str(seen[cc]-1)  # KR multi numbered after KR main
        else:
            suffix=str(seen[cc]) if totals[cc]>1 else ""
        name=a.get("name_override") or f"{flag}{zh}家宽{suffix}"
        if mark_fallback: name+=f"·{score}"
        nodes.append({"name":name,"uuid":sl["uuid"],"path":sl["path"],"server":sl.get("server", os.environ.get("SUB_SERVER", "argo.example.com"))})
    def write(path,content):
        try:
            if open(path).read()==content: return False
        except OSError:
            pass
        tmp=path+".tmp"
        with open(tmp,"w") as f: f.write(content)
        os.chmod(tmp,0o644); os.replace(tmp,path); return True
    base='/www/wwwroot/vpngate-sub/'+subfile.rsplit('.',1)[0]
    sub=["proxies:"]
    for n in nodes:
        sub+=[f'  - name: "{n["name"]}"',"    type: vless",f'    server: {n["server"]}',"    port: 443",
          f'    uuid: {n["uuid"]}',"    network: ws","    tls: true","    udp: true",
          f'    servername: {n["server"]}',"    client-fingerprint: chrome","    ws-opts:",
          f'      path: "{n["path"]}"',"      headers:",f'        Host: {n["server"]}']
    changed=[]
    if write(base+'.yaml','\n'.join(sub)+'\n'): changed.append('yaml')
    lines=[]
    for n in nodes:
        q=urllib.parse.urlencode({"encryption":"none","security":"tls","sni":n["server"],"fp":"chrome","type":"ws","host":n["server"],"path":n["path"]})
        lines.append(f'vless://{n["uuid"]}@{n["server"]}:443?{q}#{urllib.parse.quote(n["name"])}')
    if write(base+'.txt',base64.b64encode('\n'.join(lines).encode()).decode()+'\n'): changed.append('txt')
    outbounds=[{"type":"selector","tag":"节点选择","outbounds":[n["name"] for n in nodes],"default":nodes[0]["name"]}]
    for n in nodes:
        outbounds.append({"type":"vless","tag":n["name"],"server":n["server"],"server_port":443,"uuid":n["uuid"],
          "tls":{"enabled":True,"server_name":n["server"],"utls":{"enabled":True,"fingerprint":"chrome"}},
          "transport":{"type":"ws","path":n["path"],"headers":{"Host":n["server"]}}})
    outbounds.append({"type":"direct","tag":"direct"})
    cfg={"log":{"level":"info"},
     "dns":{"servers":[{"tag":"dns-remote","address":"tls://8.8.8.8","detour":"节点选择"},{"tag":"dns-direct","address":"223.5.5.5","detour":"direct"}],"final":"dns-remote"},
     "inbounds":[{"type":"tun","tag":"tun-in","address":["172.19.0.1/30"],"auto_route":True,"strict_route":True},
                 {"type":"mixed","tag":"mixed-in","listen":"127.0.0.1","listen_port":7890}],
     "outbounds":outbounds,"route":{"final":"节点选择","auto_detect_interface":True}}
    if write(base+'.json',json.dumps(cfg,ensure_ascii=False,indent=2)+'\n'): changed.append('json')
    return {"nodes":[{"name":n["name"],"cc":cc,"score":score} for n,(score,_,cc,_) in zip(nodes,items)],"changed":changed}

result={'self':generate(items,st['subfile'],main_names=True)}
bemby_alloc=slotmap.get('bemby_slots') or []
if bemby_alloc and st.get('bemby_slots') and st.get('bemby_subfile'):
    pairs=list(zip([slotmap['main_kr']]+slotmap['slots'],st['slots'][1:]))+list(zip(bemby_alloc,st['bemby_slots']))
    pairs=[(a,sl) for a,sl in pairs if not (a.get('source')=='vpnbook' and os.path.exists(f"/opt/vpngate-host/slots/{a['slot']}/disabled"))]
    bitems=collect(pairs)
    bitems=[item for _,item in sorted(enumerate(bitems),key=lambda x:(0 if x[1][2]=='KR' else 1,x[0]))]
    result['bemby']=generate(bitems,st['bemby_subfile'],mark_fallback=True)
print(json.dumps(result,ensure_ascii=False))
