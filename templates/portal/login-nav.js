// Re-export the pinned Authelia entry so its lazy modules retain their imports.
// Navigation lives outside the application root and survives SPA transitions.
export * from './index.CH9gMMud.js?native=1';

const style = document.createElement('link');
style.rel = 'stylesheet';
style.href = '/login-nav.css';
document.head.append(style);

const nav = document.createElement('nav');
nav.id = 'agenthub-login-nav';
nav.setAttribute('aria-label', 'AgentHub 登录方式');
function link(label, href, separate = false) {
  const item = document.createElement('a');
  item.href = href;
  item.textContent = label;
  if (separate) {
    item.target = '_blank';
    item.rel = 'noopener noreferrer';
  }
  nav.append(item);
  return item;
}
link('← 返回登录选择', '/login');
link('Authelia', '/login/local').setAttribute('aria-current', 'page');
link('Google ↗', '/login/google', true);
const local = link('本机入口 ↗', 'http://127.0.0.1:47444/', true);
local.title = '仅限部署 AgentHub 的 Ubuntu 主机';
document.body.prepend(nav);
