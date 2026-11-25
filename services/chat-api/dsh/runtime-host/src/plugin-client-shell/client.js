window.__ModuleLoader__.load({
  id: 'movo-plugin-client-shell',
  factory(require) {
    const React = require('react')
    const { Service } = require('@deepseek-ai/cordis')
    const conversation = require('movo-plugin-conversation-shell')
    return {
      inject: ['slots', 'sessions'],
      apply(ctx) {
        const conversationMode = new URLSearchParams(window.location.search).get('surface') === 'conversation'
        class PluginWorkspaceNavigation extends Service {
          constructor() { super(ctx, 'uiWorkspace') }
          openSession(sessionId) {
            if (typeof sessionId !== 'string' || !sessionId) return
            window.dispatchEvent(new CustomEvent('movo:plugin-open-session', { detail: { sessionId } }))
            if (window.parent !== window) {
              window.parent.postMessage({ type: 'movo:plugin-open-session', sessionId }, '*')
            }
          }
        }
        new PluginWorkspaceNavigation()
        // 官方 ui-layout 已在 boot 阶段从面板图剔除（见 plugin-client-boot.mjs）；
// 这里仍以低优先级注册 root，避免将来官方布局回到图里时同优先级冲突。
        ctx.slots.register({
          name: 'root',
          priority: -1,
          children: conversationMode
            ? { 'conversation.view': { kind: 'list', scope: 'session' } }
            : { main: { kind: 'keyed', scope: 'root' },
                'sidebar.panellist': { kind: 'list', scope: 'root' },
                // 插件用该座位判断宿主是否新布局：命中则把页面挂到 main，
                // 否则退化为 sidebar.footer.action 入口。面板页没有会话菜单，
                // 声明它只是让插件的座位探针成立，本身不参与渲染。
                'sidebar.workspaces.session.menu.item': { kind: 'list', scope: 'root' } },
        }, ({ renderSlot, SessionProvider }) => {
          if (conversationMode) {
            return conversation.render(ctx, SessionProvider, renderSlot)
          }
          React.useSyncExternalStore(
            React.useCallback(notify => ctx.slots.subscribe('main', notify), []),
            React.useCallback(() => ctx.slots.getVersion('main'), []),
          )
          const entries = ctx.slots.entries('main')
          const initial = new URLSearchParams(window.location.search).get('panel')
          const [active, setActive] = React.useState(initial)
          // 面板图里只剩插件自己的 main 条目（官方布局/侧栏已在 boot 阶段剔除），
          // 这里按注册顺序渲染，不再用 registrant 归属过滤：loader 的 fiber 名
          // 是打包后的短名，和插件包名对不上。
          const keys = entries.map(entry => entry.options.key).filter(Boolean)
          const key = keys.includes(active) ? active : keys[0]
          return React.createElement('main', {
            style: { width: '100%', height: '100vh', overflow: 'hidden', background: '#fff' },
          },
          keys.length > 1 ? React.createElement('nav', {
            style: { display: 'flex', gap: 8, padding: 12, borderBottom: '1px solid #e5e7eb' },
          }, keys.map(panel => React.createElement('button', {
            key: panel,
            type: 'button',
            onClick: () => setActive(panel),
            'aria-current': panel === key ? 'page' : undefined,
            style: { border: 0, padding: '8px 12px', cursor: 'pointer', background: panel === key ? '#eaf1ff' : 'transparent' },
          }, panel))) : null,
          key ? renderSlot('main', {}, { entryKey: key }) : null)
        })
      },
    }
  },
})
