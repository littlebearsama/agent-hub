const views={office2d:'2D 办公室',tasks:'任务看板',sessions:'协作会话',models:'模型开发'};
const statuses={backlog:'待分析',todo:'待处理',ready:'待处理',in_progress:'执行中',running:'执行中',
  review:'待审核',done:'已完成',blocked:'已阻塞',cancelled:'已取消',idle:'空闲',active:'活跃'};
function element(tag,css,text){
  const node=document.createElement(tag);
  if(css) node.className=css;
  if(text!=null) node.textContent=text;
  return node;
}
function button(text,onClick){
  const node=element('button','',text);
  node.type='button';
  node.onclick=onClick;
  return node;
}
function mount(container,{host,signal}){
  let data,view,timer,busy=false,dirty=false,epoch=0,disposed=false;
  let connected=host.connection.connected, lastSync;
  const root=element('section','hub-office');
  const header=element('header');
  const title=element('div');
  title.append(element('small','','AGENTHUB  /  工作台'),element('h1','','项目办公室'));
  const reload=button('刷新',refresh);
  header.append(title,reload);
  const tabs=element('nav');
  const notice=element('output');
  notice.setAttribute('aria-live','polite');
  const main=element('div','ho-body');
  const chat=element('a','','打开主会话 ↗');
  chat.href=host.basePath+'/chat/main';
  const native=element('a','','原生任务看板 ↗');
  native.href=host.basePath+'/workboard/agenthub-tasks';
  const footer=element('footer');
  footer.append(notice,native,chat);
  root.append(header,tabs,main,footer);
  container.replaceChildren(root);

  async function openSession(row,task){
    const start=epoch;
    try{
      const params=task?{ref:row.ref,taskId:task.id}:{ref:row.ref};
      const target=await host.request('hub-office.resolve',params);
      if(disposed || start!==epoch || !data?.sessions.some(s=>s.ref===row.ref)) return;
      if(task && !data.tasks.some(t=>t.id===task.id && t.sessionRef===row.ref)) return;
      host.sessions.open(target);
    }catch{
      notice.textContent='会话已变更或不可访问，请刷新后重试';
    }
  }
  function session(row,desk){
    const block=element('article',desk?'ho-desk':'ho-item');
    if(desk){
      const image=element('img');
      image.alt='办公室工位';
      image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(scene);
      image.onerror=()=>{image.remove();notice.textContent='工位图未加载，仍可进入会话'};
      block.append(image);
    }
    const info=element('div','ho-info');
    const who=element('div');
    who.append(element('small','',row.agent+'  ·  '+(statuses[row.run]||row.run||'状态未知')),
      element('strong','',row.label));
    info.append(who,button('进入会话',()=>openSession(row)));
    block.append(info);
    if(row.backend && !desk){
      const choices=element('div','ho-worker');
      choices.append(element('small','','任务 Worker'));
      for(const [id,label] of [['codex','Codex · 本机'],['cursor','Cursor · 训练服务器']]){
        const pick=button(label,async ()=>{
          const start=epoch;
          for(const b of choices.querySelectorAll('button')) b.disabled=true;
          try{
            const result=await host.request('hub-office.worker',{ref:row.ref,backend:id});
            if(disposed || start!==epoch) return;
            const current=data?.sessions.find(s=>s.ref===row.ref);
            if(current) current.backend=result.backend;
            notice.textContent='已保存 Worker 选择，尚未执行任务';
          }catch{
            notice.textContent='未能保存，请核对管理员权限并刷新';
          }finally{if(!disposed && start===epoch) draw()}
        });
        pick.setAttribute('aria-pressed',String(id===row.backend));
        pick.disabled=!row.canSelect || row.backend===id;
        choices.append(pick);
      }
      block.append(choices);
    }
    for(const task of data.tasks.filter(t=>t.sessionRef===row.ref)){
      block.append(element('div','ho-related',(statuses[task.status]||task.status)+' · '+task.title));
    }
    return block;
  }
  function taskCard(t){
    const card=element('article','ho-item ho-task');
    card.append(element('small','',statuses[t.status]||t.status),element('strong','',t.title));
    const row=data.sessions.find(s=>s.ref===t.sessionRef);
    if(!row){
      card.append(element('small','ho-empty','暂无可打开的会话'));
      return card;
    }
    const detail=element('div','ho-info');
    detail.append(element('span','',row.agent+' · '+row.label),button('进入任务会话',()=>openSession(row,t)));
    card.append(detail);
    return card;
  }
  function modelView(){
    const report=data.models;
    const {projects,runs,samples,flagged}=report;
    const section=element('section','ho-models');
    const fmt=n=>(n*100).toFixed(3)+'%';
    const number=n=>n.toLocaleString('zh-CN');
    const time=new Date(report.collectedAt).toLocaleString('zh-CN',{hour12:false});
    section.append(element('small','','服务器只读快照 · '+time+' · 刷新仅重读已采集的数据'));
    const metrics=element('div','ho-metrics');
    const scores=[['raw','原始 AbsRel'],['rmse','原始 RMSE'],['affine','仿射对齐 AbsRel']];
    for(const [field,label] of scores){
      const best=runs.reduce((a,b)=>a[field]<=b[field]?a:b);
      const box=element('div');
      box.append(element('small','',label+' 最低'),element('strong','',field==='rmse'?best.rmse.toFixed(3)+' m':fmt(best[field])),
        element('span','','Run '+best.run));
      metrics.append(box);
    }
    const intro=element('div','ho-info');
    const overview=element('button','',projects.length+' 个工程 · 查看目录 ↓');
    overview.onclick=()=>directory.scrollIntoView({block:'start'});
    intro.append(element('strong','',runs.length+' 组测试 · '+number(samples)+' 张图像'),overview);
    section.append(intro,taskCard(data.tasks.find(t=>t.id===report.taskId)));
    section.append(element('h2','','ZipDepth · Rolling T2 测试'),metrics);
    section.append(element('p','',number(samples)+' 张 · 512 × 288 · 真值深度 ≤ 3 m · 按图平均 · 误差越低越好。仿射对齐结果只用于比较形状。'));
    const wrap=element('div','ho-scroll'), table=element('table');
    const head=table.createTHead().insertRow();
    for(const label of ['Run','最佳步数','原始 AbsRel','RMSE (m)','未标记 '+number(samples-flagged),'严重标记 '+number(flagged),'仿射 AbsRel']){
      const th=element('th','',label);
      th.scope='col';
      head.append(th);
    }
    const body=table.createTBody();
    for(const row of [...runs].sort((a,b)=>a.raw-b.raw)){
      const tr=body.insertRow();
      for(const key of ['run','step','raw','rmse','normal','severe','affine']){
        const td=tr.insertCell();
        td.textContent=key==='run'?row.run:key==='step'?number(row.step):key==='rmse'?row.rmse.toFixed(3):fmt(row[key]);
        if(key!=='run' && key!=='step' && runs.every(r=>r[key]>=row[key])) td.className='ho-best';
      }
    }
    wrap.tabIndex=0;
    wrap.append(table);
    section.append(wrap,element('small','','按原始 AbsRel 排序。两列质量分组均为原始 AbsRel，绿色标出各列最低值。'));
    const groups={mono_depth:'单目深度与深度补全',object_pose_estimation:'物体位姿',stereo:'双目视觉',slam_net:'SLAM 与匹配',detection:'目标检测'};
    const labels=['','立题','分析','数据','训练','导出','转换','板测','感知工程'];
    const directory=element('h2','','模型工程 · '+projects.length);
    section.append(directory,element('p','','按 my_* 工作目录统计。阶段标签表示已有对应目录，完成情况需查验报告。'));
    for(const group of new Set(projects.map(p=>p.group))){
      const rows=projects.filter(p=>p.group===group);
      const block=element('details');
      block.append(element('summary','',(groups[group]||group)+' · '+rows.length));
      for(const item of rows){
        const line=element('div','ho-info');
        line.append(element('span','',item.model),element('small','',item.stages.map(n=>labels[n]||'S'+n).join(' · ')||'未标注阶段'));
        block.append(line);
      }
      section.append(block);
    }
    return section;
  }
  function tasks(){
    const list=element('section','ho-list');
    list.append(element('h2','','任务  ·  '+data.tasks.length));
    if(view==='tasks'){
      const columns=element('div','ho-columns');
      const groups=new Map();
      for(const t of data.tasks){
        if(!groups.has(t.status)) groups.set(t.status,[]);
        groups.get(t.status).push(t);
      }
      for(const [key,items] of groups){
        const column=element('div','ho-column');
        column.append(element('small','',(statuses[key]||key)+' · '+items.length));
        for(const t of items) column.append(taskCard(t));
        columns.append(column);
      }
      list.append(columns);
    }else for(const t of data.tasks) list.append(taskCard(t));
    if(!data.tasks.length) list.append(element('p','','暂无任务'));
    return list;
  }
  function draw(){
    main.replaceChildren();
    tabs.replaceChildren();
    if(!data) return;
    for(const [id,label] of Object.entries(views)){
      if(id==='models' && !data.models) continue;
      const tab=button(label,()=>select(id));
      tab.setAttribute('aria-pressed',String(view===id));
      tabs.append(tab);
    }
    main.dataset.view=view;
    if(view==='models'){ main.append(modelView()); return }
    if(view==='sessions' && data.sessions.some(s=>s.backend)){
      main.append(element('p','ho-explain','团队会话使用 Codex。管理员可选择各角色的任务 Worker。选择后须在主机确认才会运行，Cursor 用量单独计算。'));
    }
    if(view!=='tasks'){
      const list=element('section','ho-list');
      list.append(element('h2','','会话  ·  '+data.sessions.length));
      for(const row of data.sessions) list.append(session(row,view==='office2d'));
      if(!data.sessions.length) list.append(element('p','','当前项目暂无可见会话'));
      main.append(list);
    }
    if(view!=='sessions') main.append(tasks());
  }
  let pending=Promise.resolve();
  function select(id){
    if(!data || view===id) return;
    view=id;
    draw();
    root.scrollTop=0;
    if(!host.connection.canWrite && !host.connection.canAdmin){
      notice.textContent='只读身份，仅本次切换';
      return;
    }
    notice.textContent='正在保存首页…';
    const start=epoch;
    pending=pending.then(async()=>{
      if(disposed || start!==epoch || view!==id) return;
      let message='已保存为首页';
      try{await host.request('hub-office.remember',{view:id})}
      catch{message='首页未保存，请稍后重新切换'}
      if(!disposed && start===epoch && view===id) notice.textContent=message;
    });
  }
  function reset(message){
    epoch++;
    data=view=undefined;
    draw();
    notice.textContent=lastSync ? message+' · 上次同步 '+lastSync : message;
  }
  async function refresh(){
    if(disposed) return;
    if(!connected) return reset('网关离线，等待重连');
    if(busy){dirty=true;return}
    busy=reload.disabled=true;
    const start=epoch;
    if(!data) notice.textContent='正在读取项目…';
    try{
      const result=await host.request('hub-office.snapshot',{});
      if(disposed || start!==epoch) return;
      if(result.version!==1) throw Error();
      if(!data) notice.textContent='已同步 · 只读展示';
      lastSync=new Date().toLocaleTimeString();
      if(view==='models' && data?.models && result.models){
        if(result.models.collectedAt===data.models.collectedAt &&
            JSON.stringify(data.tasks)===JSON.stringify(result.tasks) &&
            JSON.stringify(data.sessions)===JSON.stringify(result.sessions)){
          notice.textContent='已检查 · 暂无新快照';
          return;
        }
      }
      data=result;
      view??=Object.hasOwn(views,data.view)?data.view:'office2d';
      if(view==='models' && !data.models){
        view='office2d';
        notice.textContent='模型快照或会话不可用，已返回办公室';
      }
      draw();
    }catch{
      if(!disposed && start===epoch) reset('无法读取项目，请检查连接和权限后刷新');
    }finally{
      busy=reload.disabled=false;
      if(dirty && !disposed){dirty=false;schedule()}
    }
  }
  function schedule(){
    if(!timer && !disposed) timer=setTimeout(()=>{timer=undefined;refresh()},300);
  }
  const offEvent=host.onEvent('plugin.workboard.changed',schedule);
  const offConnection=host.subscribe(()=>{
    if(connected===host.connection.connected) return;
    connected=host.connection.connected;
    reset(connected?'正在重新连接…':'网关离线，等待重连');
    if(connected) schedule();
  });
  function dispose(){
    if(disposed) return;
    disposed=true;
    clearTimeout(timer);
    offEvent(); offConnection();
    root.remove();
  }
  signal.addEventListener('abort',dispose,{once:true});
  refresh();
  return {dispose};
}
export default {
  id:'hub-office',
  activate(host){
    host.ui.registerNavigation({id:'office',label:'AgentHub',page:{id:'office'},icon:'home',defaultVisible:true});
    host.ui.registerPage({id:'office',label:'AgentHub',mount});
  }
};
// Generated by scripts/office-art.sh from OpenClaw Office. See LICENSE-office.
const scene="<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 360 192\"><rect x=\"0\" width=\"360\" height=\"42\" fill=\"#f4e9d1\"></rect><g transform=\"translate(32,5)\"><rect width=\"79\" height=\"31\" fill=\"#9fd5e5\" stroke=\"#be8959\" stroke-width=\"3\"></rect><path d=\"M1 26L22 12L42 24L56 18L78 22V30H1Z\" fill=\"#72b49e\"></path><path d=\"M39 0V30 M-4 32H83\" stroke=\"#be8959\" stroke-width=\"3\"></path></g><g transform=\"translate(251,5)\"><rect width=\"79\" height=\"31\" fill=\"#9fd5e5\" stroke=\"#be8959\" stroke-width=\"3\"></rect><path d=\"M1 26L22 12L42 24L56 18L78 22V30H1Z\" fill=\"#72b49e\"></path><path d=\"M39 0V30 M-4 32H83\" stroke=\"#be8959\" stroke-width=\"3\"></path></g><path d=\"M0 43H360\" stroke=\"#b17f55\" stroke-width=\"5\"></path><rect x=\"105\" y=\"76\" width=\"150\" height=\"108\" rx=\"13\" fill=\"#7bb4ad\"></rect><rect x=\"110\" y=\"81\" width=\"140\" height=\"98\" rx=\"10\" fill=\"none\" stroke=\"#cae7d5\" stroke-width=\"2\"></rect><g transform=\"translate(23, 60)\"><ellipse cx=\"0\" cy=\"21\" rx=\"11\" ry=\"3\" fill=\"rgba(0,0,0,0.12)\"></ellipse><path d=\"M -8 6 L -10 18 Q -10 22 -6 22 L 6 22 Q 10 22 10 18 L 8 6 Z\" fill=\"#c0714c\" stroke=\"#9a5638\" stroke-width=\"0.8\"></path><rect x=\"-9.5\" y=\"4\" width=\"19\" height=\"4\" rx=\"2\" fill=\"#d28157\"></rect><ellipse cx=\"0\" cy=\"-3\" rx=\"11\" ry=\"10\" fill=\"#4ade80\"></ellipse><ellipse cx=\"-6\" cy=\"-9\" rx=\"7\" ry=\"6\" fill=\"#22c55e\"></ellipse><ellipse cx=\"6\" cy=\"-7\" rx=\"6.5\" ry=\"5.5\" fill=\"#16a34a\"></ellipse><ellipse cx=\"1\" cy=\"-12\" rx=\"4.5\" ry=\"4\" fill=\"#86efac\" opacity=\"0.9\"></ellipse></g><g transform=\"translate(338, 61)\"><ellipse cx=\"0\" cy=\"21\" rx=\"11\" ry=\"3\" fill=\"rgba(0,0,0,0.12)\"></ellipse><path d=\"M -8 6 L -10 18 Q -10 22 -6 22 L 6 22 Q 10 22 10 18 L 8 6 Z\" fill=\"#c0714c\" stroke=\"#9a5638\" stroke-width=\"0.8\"></path><rect x=\"-9.5\" y=\"4\" width=\"19\" height=\"4\" rx=\"2\" fill=\"#d28157\"></rect><ellipse cx=\"0\" cy=\"-3\" rx=\"11\" ry=\"10\" fill=\"#4ade80\"></ellipse><ellipse cx=\"-6\" cy=\"-9\" rx=\"7\" ry=\"6\" fill=\"#22c55e\"></ellipse><ellipse cx=\"6\" cy=\"-7\" rx=\"6.5\" ry=\"5.5\" fill=\"#16a34a\"></ellipse><ellipse cx=\"1\" cy=\"-12\" rx=\"4.5\" ry=\"4\" fill=\"#86efac\" opacity=\"0.9\"></ellipse></g><g transform=\"translate(50 135) rotate(-90)\"><g transform=\"translate(0, 0) rotate(0)\"><rect x=\"-55\" y=\"-22\" width=\"110\" height=\"44\" rx=\"12\" fill=\"#c05743\"></rect><rect x=\"-49\" y=\"-15\" width=\"47\" height=\"32\" rx=\"7\" fill=\"#e2725b\"></rect><rect x=\"2\" y=\"-15\" width=\"47\" height=\"32\" rx=\"7\" fill=\"#e2725b\"></rect><rect x=\"-49\" y=\"-15\" width=\"47\" height=\"10\" rx=\"5\" fill=\"#ea8a76\" opacity=\"0.55\"></rect><rect x=\"2\" y=\"-15\" width=\"47\" height=\"10\" rx=\"5\" fill=\"#ea8a76\" opacity=\"0.55\"></rect><rect x=\"-40\" y=\"-9\" width=\"16\" height=\"16\" rx=\"5\" fill=\"#f4b09e\" transform=\"rotate(-10 -32 -1)\"></rect><rect x=\"24\" y=\"-9\" width=\"16\" height=\"16\" rx=\"5\" fill=\"#f4b09e\" transform=\"rotate(10 32 -1)\"></rect><rect x=\"-53\" y=\"-26\" width=\"106\" height=\"9\" rx=\"4.5\" fill=\"#c05743\"></rect></g></g><g transform=\"translate(310 135) rotate(90)\"><g transform=\"translate(0, 0) rotate(0)\"><rect x=\"-55\" y=\"-22\" width=\"110\" height=\"44\" rx=\"12\" fill=\"#c05743\"></rect><rect x=\"-49\" y=\"-15\" width=\"47\" height=\"32\" rx=\"7\" fill=\"#e2725b\"></rect><rect x=\"2\" y=\"-15\" width=\"47\" height=\"32\" rx=\"7\" fill=\"#e2725b\"></rect><rect x=\"-49\" y=\"-15\" width=\"47\" height=\"10\" rx=\"5\" fill=\"#ea8a76\" opacity=\"0.55\"></rect><rect x=\"2\" y=\"-15\" width=\"47\" height=\"10\" rx=\"5\" fill=\"#ea8a76\" opacity=\"0.55\"></rect><rect x=\"-40\" y=\"-9\" width=\"16\" height=\"16\" rx=\"5\" fill=\"#f4b09e\" transform=\"rotate(-10 -32 -1)\"></rect><rect x=\"24\" y=\"-9\" width=\"16\" height=\"16\" rx=\"5\" fill=\"#f4b09e\" transform=\"rotate(10 32 -1)\"></rect><rect x=\"-53\" y=\"-26\" width=\"106\" height=\"9\" rx=\"4.5\" fill=\"#c05743\"></rect></g></g><g transform=\"translate(180, 79)\"><path d=\"M -12 -12 Q 0 -19 12 -12\" fill=\"none\" stroke=\"#5f7488\" stroke-width=\"5\" stroke-linecap=\"round\"></path><circle r=\"12.5\" fill=\"#7d93ab\" stroke=\"#5f7488\" stroke-width=\"1.2\"></circle><circle r=\"8\" fill=\"#93a8bf\" opacity=\"0.6\"></circle></g><g transform=\"translate(180, 104)\"><rect x=\"-50\" y=\"-6\" width=\"100\" height=\"60\" rx=\"7\" fill=\"#e2b97f\" stroke=\"#b98a4c\" stroke-width=\"1.5\"></rect><line x1=\"-46\" y1=\"14\" x2=\"46\" y2=\"14\" stroke=\"#d3a96c\" stroke-width=\"1\" opacity=\"0.8\"></line><line x1=\"-46\" y1=\"34\" x2=\"46\" y2=\"34\" stroke=\"#d3a96c\" stroke-width=\"1\" opacity=\"0.8\"></line><rect x=\"-46\" y=\"-3\" width=\"92\" height=\"4\" rx=\"2\" fill=\"#ecc893\" opacity=\"0.7\"></rect><path d=\"M -50 54 L -50 58 Q -50 64 -44 64 L 44 64 Q 50 64 50 58 L 50 54\" fill=\"#b98a4c\"></path><g transform=\"translate(0, 14)\"><rect x=\"-4\" y=\"12\" width=\"8\" height=\"4\" rx=\"1.5\" fill=\"#44403c\"></rect><rect x=\"-9\" y=\"15\" width=\"18\" height=\"3\" rx=\"1.5\" fill=\"#44403c\"></rect><rect x=\"-19\" y=\"-12\" width=\"38\" height=\"25\" rx=\"3\" fill=\"#44403c\"></rect><rect x=\"-16.5\" y=\"-9.5\" width=\"33\" height=\"20\" rx=\"1.5\" fill=\"#64748b\"></rect></g><rect x=\"-15\" y=\"37\" width=\"30\" height=\"11\" rx=\"2.5\" fill=\"#d6d3d1\" stroke=\"#a8a29e\" stroke-width=\"0.7\"></rect><g stroke=\"#a8a29e\" stroke-width=\"0.6\" opacity=\"0.8\"><line x1=\"-11\" y1=\"40\" x2=\"11\" y2=\"40\"></line><line x1=\"-11\" y1=\"43\" x2=\"11\" y2=\"43\"></line></g><g transform=\"translate(32, 42)\"><circle r=\"4.5\" fill=\"#dc8a5d\" stroke=\"#b98a4c\" stroke-width=\"0.8\"></circle><circle r=\"2.6\" fill=\"#92400e\"></circle><path d=\"M 4 -2 Q 8 -1 4 2\" fill=\"none\" stroke=\"#dc8a5d\" stroke-width=\"1.4\"></path></g><rect x=\"-40\" y=\"38\" width=\"13\" height=\"10\" rx=\"1.5\" fill=\"#fffbeb\" stroke=\"#d6c9a8\" stroke-width=\"0.6\" transform=\"rotate(-8 -33 43)\"></rect></g><g transform=\"translate(180 80) scale(1.35)\"><g><ellipse cx=\"0\" cy=\"17.5\" rx=\"11.5\" ry=\"3\" fill=\"rgba(0,0,0,0.18)\"></ellipse><g><g><g transform=\"translate(-3.5, 3)\"><g><rect x=\"-2.5\" y=\"-1\" width=\"5\" height=\"7\" rx=\"2.4\" fill=\"#364464\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"0.8\"></rect><rect x=\"-3\" y=\"5\" width=\"6\" height=\"4.5\" rx=\"2\" fill=\"#403847\"></rect></g></g><g transform=\"translate(3.5, 3)\"><g><rect x=\"-2.5\" y=\"-1\" width=\"5\" height=\"7\" rx=\"2.4\" fill=\"#364464\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"0.8\"></rect><rect x=\"-3\" y=\"5\" width=\"6\" height=\"4.5\" rx=\"2\" fill=\"#403847\"></rect></g></g><g style=\"animation:pawn-breathe 3.2s ease-in-out infinite;transform-box:fill-box;transform-origin:center bottom\"><rect x=\"-8\" y=\"-11\" width=\"16\" height=\"15.5\" rx=\"6\" fill=\"#268573\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"1\"></rect><path d=\"M -3 -10.6 L 0 -7.8 L 3 -10.6\" fill=\"none\" stroke=\"rgb(27,93,81)\" stroke-width=\"1.2\" stroke-linecap=\"round\"></path></g><g transform=\"translate(-8.5, -8) rotate(0)\"><g><rect x=\"-2\" y=\"-1\" width=\"4\" height=\"8.5\" rx=\"2\" fill=\"rgb(31,109,94)\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"0.8\"></rect><circle cx=\"0\" cy=\"8.6\" r=\"2.4\" fill=\"#ffcca2\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"0.7\"></circle></g></g><g transform=\"translate(8.5, -8) rotate(0)\"><g><rect x=\"-2\" y=\"-1\" width=\"4\" height=\"8.5\" rx=\"2\" fill=\"rgb(31,109,94)\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"0.8\"></rect><circle cx=\"0\" cy=\"8.6\" r=\"2.4\" fill=\"#ffcca2\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"0.7\"></circle></g></g><g><circle cx=\"0\" cy=\"-19\" r=\"8.5\" fill=\"#ffcca2\" stroke=\"rgba(30, 20, 10, 0.3)\" stroke-width=\"1\"></circle><g fill=\"#493831\"><path d=\"M -8.3 -19.5 Q -8.5 -28.5 -1 -28.5 Q 8.3 -28.5 8.3 -19.5 Q 6.5 -24.5 2 -25 Q -3 -25.5 -8.3 -19.5 Z\"></path><path d=\"M 4 -27.5 Q 8.8 -26 8.5 -21 L 6.2 -23.5 Z\"></path></g><g style=\"animation:pawn-blink 4.2s ease-in-out infinite;transform-box:fill-box;transform-origin:center\"><g><circle cx=\"-3.2\" cy=\"-19.5\" r=\"1.3\" fill=\"#1f2937\"></circle><circle cx=\"3.2\" cy=\"-19.5\" r=\"1.3\" fill=\"#1f2937\"></circle></g></g><path d=\"M -1.8 -14.6 Q 0 -13.2 1.8 -14.6\" fill=\"none\" stroke=\"#7c2d12\" stroke-width=\"1\" stroke-linecap=\"round\"></path></g></g></g></g></g></svg>";
