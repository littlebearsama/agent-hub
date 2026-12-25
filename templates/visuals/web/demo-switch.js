(() => {
  if (document.querySelector('demo-selector')) return;
  const flat = location.port==='47501';
  const el = document.createElement('demo-selector');
  const box = el.attachShadow({mode:'open'});
  box.innerHTML = `<style>
  :host{all:initial;position:fixed;${flat?'top:55px':'bottom:10px'};left:50%;transform:translateX(-50%);z-index:2147483646;white-space:nowrap;font:12px/1.5 system-ui,sans-serif}
  nav{display:flex;align-items:center;gap:5px;background:#142437ef;color:#fff;border:1px solid #ffffff44;border-radius:30px;padding:4px 6px;box-shadow:0 3px 16px #06132226}
  a,button{text-decoration:none;color:white;font:inherit;background:none;border:0;cursor:pointer;padding:4px 8px;border-radius:25px}
  a:first-child{color:#a9f3ce}a:hover,button:hover{background:#ffffff28}
  a:last-child{background:#ddf8ec;color:#0d3225;font-weight:bold}
  output{position:absolute;${flat?'top':'bottom'}:calc(100% + 6px);left:50%;transform:translateX(-50%);background:#122437;color:white;border-radius:9px;padding:9px;white-space:normal;width:245px}
  </style><nav><a href="http://127.0.0.1:47500/">模拟 · ${flat?'2D':'3D'}</a><button>测流畅度</button><a href="http://127.0.0.1:${flat?'47502':'47501'}/">切到 ${flat?'3D':'2D'} ↗</a></nav><output hidden></output>`;
  document.body.append(el);
  const btn = box.querySelector('button'), out = box.querySelector('output');
  btn.onclick=()=>{
    if(!out.hidden){out.hidden=true;btn.textContent='测流畅度';return}
    btn.disabled=true;btn.textContent='采样中…';
    let start=performance.now(),last=start,n=0,slow=0;
    function tick(){
      const t=performance.now();if(t-last>50)slow++;last=t;n++;
      if(t-start<5000 && !document.hidden)return requestAnimationFrame(tick);
      btn.disabled=false;btn.textContent='收起';out.hidden=false;
      const size=performance.getEntriesByType('resource').reduce((sum,r)=>sum+r.encodedBodySize,0);
      out.textContent=document.hidden||t-start>6500?'请保持前台再测一次':`浏览器回调 ${(1000*n/(t-start)).toFixed(0)} 次/秒 · 间隔超过 50 ms 共 ${slow} 次。已记录资源 ${(size/1048576).toFixed(1)} MiB（含缓存）。不代表模型速度或 3D 实际帧率。`;
    }
    requestAnimationFrame(tick)
  };
})();
