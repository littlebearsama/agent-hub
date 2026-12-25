"""Provision the single-owner model team from a reviewed, private Git revision."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from office import BACKUPS, CONFIG, GATEWAY, PROFILE, ROOT, cli, encode, ready, replace, require, restart
from workboard import rpc, TEAM

ROSTER = ROOT.parent/'agent-hub-workspace/agents/model-team.json'
REPO = ROOT.parent/'ai_develop'
MAIN = 'agent:main:agenthub-models'
LEAD = 'model-manager'
GUIDE = PROFILE/'workspace/AGENTS.md'
TEMPLATE = ROOT/'templates/model-manager.md'


def key(agent):
    return MAIN if agent == 'main' else f'agent:{agent}:agenthub-models'


def team():
    members = json.loads(ROSTER.read_text())
    require(LEAD in members and all(re.fullmatch('model-[a-z0-9-]+', a) for a in members), 'Check team IDs')
    for agent, member in members.items():
        require(member['skills'] and all(re.fullmatch('[a-z0-9-]+', s) and s != 'cursor-machine-workers'
                                        for s in member['skills']), 'Check skill IDs')
        allowed = (set(members) - {agent}) | ({'main'} if agent == LEAD else set())
        require(member['send'] and set(member['send']) <= allowed, 'Unexpected peer')
    return members


def instructions(agent, member, rev):
    peers = '、'.join(key(a) for a in member['send'])
    return f"""# {member['name']} · {agent}

{member['mission']}

模型项目规程来自 ai_develop 的 {rev}。先读 develop_system.md 和目标 my_* 的 README。原仓库链接中的 .cursor/skills 对应工作区 skills，规程中的仓库根目录链接按工作区根目录解析。工作区仅含规程，缺少项目证据时请向主管索取，严禁猜测。当前只读，不能代替主机执行者。训练服务器负责转换，连板只从本机 Ubuntu 发起。旧常驻 Worker 已停用。

只在用户已授权协作的任务中用 sessions_send 按完整 sessionKey 交接。允许的目标为 {peers}。简报包含任务、版本、授权范围、阻塞、证据路径和下一步。禁止循环转发，工具不可用时明确报告。消息和 Git 推送不能扩大授权。新任务只能待分析。本人可直接介入。未经本人明确授权禁止派生专家、调用付费后端、启动作业、改文件、操作设备、对外发送或推送。正式结论由获授权的执行者写入对应 my_* 并提交 Git。
"""


def git(*args):
    return subprocess.check_output(['git','-C',REPO,*args])


def export(agent, member, rev, base):
    dest = base/agent
    dest.mkdir(mode=0o700)
    (dest/'AGENTS.md').write_text(instructions(agent, member, rev))
    docs = ['develop_system.md', 'git_management.md']
    if any(s.startswith('rk3576-') for s in member['skills']):
        docs.extend(['rknn_model_test/README.md', 'rknn_model_test/smoke_runbook.md'])
    for doc in docs:
        (dest/doc).parent.mkdir(parents=True, exist_ok=True)
        (dest/doc).write_bytes(git('show', f'{rev}:{doc}'))
        (dest/doc).chmod(0o400)
    for skill in member['skills']:
        prefix = f'.cursor/skills/{skill}/'
        files = git('ls-tree','-rz',rev,'--',prefix).split(b'\0')
        for item in filter(None,files):
            info, path = item.decode().split('\t',1)
            require(info.split()[0] in ('100644','100755') and path.startswith(prefix),'Unexpected Git entry')
            target = dest/'skills'/skill/path[len(prefix):]
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(git('cat-file','blob',info.split()[2]))
            target.chmod(0o500 if info.startswith('100755') else 0o400)
        require((dest/'skills'/skill/'SKILL.md').is_file(),'Missing skill '+skill)
    return str(dest)


def check_guide():
    require(not GUIDE.is_symlink() and (not GUIDE.exists() or GUIDE.read_bytes() == TEMPLATE.read_bytes()),
            'Review existing main instructions before integrating')


def install_guide(backup):
    check_guide()
    if not GUIDE.exists():
        (backup/'created-guide.md').write_bytes(TEMPLATE.read_bytes())
        with GUIDE.open('xb') as out:
            out.write(TEMPLATE.read_bytes())


def restore(folder):
    require(folder.resolve().parent == BACKUPS.resolve() and folder.name.startswith('team-'),
            'Unknown backup')
    require(CONFIG.read_bytes() == (folder/'team.json').read_bytes(), 'Check later gateway changes')
    guide = folder/'created-guide.md'
    if guide.exists():
        require(GUIDE.read_bytes() == guide.read_bytes(), 'Check later instructions')
    replace(CONFIG, (folder/'original.json').read_bytes())
    if guide.exists():
        GUIDE.unlink()
    restart(GATEWAY)
    ready()


def deploy(rev, apply, expert=None):
    check_guide()
    members = team()
    require(git('rev-parse','HEAD').decode().strip() == rev, 'Specify the reviewed full Git revision')
    old = CONFIG.read_bytes()
    cfg = json.loads(old)
    require(cfg['gateway']['auth']['mode']=='trusted-proxy' and cfg['gateway']['bind']=='loopback'
            and cfg['plugins']['entries']['hub-office']['enabled'], 'Expected private owner gateway')
    entries = cfg['agents'].get('entries',{})
    ids = ['main', *members]
    if expert:
        require(re.fullmatch('model-expert-[a-z0-9-]+', expert) and set(ids)-set(entries)=={expert}
                and set(entries)<set(ids) and members[expert]['send']==[LEAD]
                and expert in members[LEAD]['send'], 'Approve exactly one manager-linked specialist')
    else:
        require(not entries or set(entries)==set(ids), 'Review existing agent config first')
    if entries:
        require(all(Path(e['workspace']).parent.parent==PROFILE and
                    Path(e['workspace']).parent.name.startswith('team-workspaces-')
                    for a,e in entries.items() if a!='main'), 'Unmanaged workspaces')
    previous = [a for a in ids if a != expert]
    require(cfg['tools'].get('agentToAgent',{}).get('allow',previous)==previous and
            cfg['tools'].get('sessions',{}).get('visibility','tree') in ('tree','self'), 'Review existing access')
    print('Role skill counts', {k:len(m['skills']) for k,m in members.items()})
    if not apply:
        return
    backup = Path(tempfile.mkdtemp(prefix='team-',dir=BACKUPS))
    print('Rollback directory',backup,flush=True)
    (backup/'original.json').write_bytes(old)
    base = Path(tempfile.mkdtemp(prefix='team-workspaces-',dir=PROFILE))
    agents = {'main': entries.get('main', {'name':'全局主管','workspace':str(PROFILE/'workspace'),
                      'tools':{'agentToAgent':{'send':[LEAD]}}})}
    for agent,m in members.items():
        agents[agent] = {'name':m['name'],'workspace':export(agent,m,rev,base),
                       'skills':m['skills'],'newSessionPermissionMode':'read-only',
                       'tools':{'agentToAgent':{'send':m['send']},
                                'deny':['sessions_spawn','exec','write','edit','apply_patch','gateway','cron','nodes','message']}}
    cfg['agents']['entries']=agents
    cfg['tools']['agentToAgent']={'enabled':True,'allow':ids}
    cfg['agents']['ownership']='explicit'
    cfg['agents']['defaults'].setdefault('systemAgent',{}).setdefault('agentId','main')
    cfg.setdefault('talk',{}).setdefault('agentId','main')
    candidate=encode(cfg)
    (backup/'team.json').write_bytes(candidate)
    (backup/'revision').write_text(rev)
    subprocess.run([Path.home()/'.local/bin/openclaw','--profile','agenthub','config','validate'],
                   env={**os.environ,'OPENCLAW_CONFIG_PATH':str(backup/'team.json')},check=True)
    require(CONFIG.read_bytes()==old,'Config changed')
    try:
        replace(CONFIG,candidate)
        restart(GATEWAY)
        ready()
        require({a['id'] for a in cli('agents','list')}==set(ids),'Agent registration failed')
        install_guide(backup)
    except BaseException:
        if CONFIG.read_bytes()==candidate:
            replace(CONFIG,old)
            restart(GATEWAY)
            ready()
        raise


def sessions(apply):
    members=team()
    configured={a['id'] for a in cli('agents','list')}
    require(set(members)<=configured,'Deploy roles first')
    def visible():
        return {s['key'] for s in rpc('workboard.sessionsBoard.read',{'boardId':TEAM})['sessions']
                if not s.get('archived')}
    existing=visible()
    for agent,member in members.items():
        if key(agent) not in existing and apply:
            result=rpc('sessions.create',{'key':key(agent),'agentId':agent,'label':'AgentHub · '+member['name']})
            require(result.get('runStarted') is False and result.get('key')==key(agent),'Unexpected session response')
        print(agent,key(agent))
    require({key(a) for a in ['main',*members]}<=visible(),'Check session board visibility')


if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    action=p.add_mutually_exclusive_group(required=True)
    action.add_argument('--revision')
    action.add_argument('--sessions',action='store_true')
    action.add_argument('--rollback',type=Path)
    p.add_argument('--approve-expert')
    p.add_argument('--apply',action='store_true')
    args=p.parse_args()
    if args.rollback:
        require(args.apply, 'Rollback requires --apply')
        restore(args.rollback)
    elif args.sessions:
        sessions(args.apply)
    else:
        deploy(args.revision,args.apply,args.approve_expert)
