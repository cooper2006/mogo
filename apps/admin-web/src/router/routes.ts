import type { RouteRecordRaw } from 'vue-router';
import { AccountGroupsIcon } from '@/icons/AccountGroupsIcon';
import { DashboardBarsIcon } from '@/icons/DashboardBarsIcon';
import { ModelsCenterIcon } from '@/icons/ModelsCenterIcon';
import { KnowledgeDocumentsIcon } from '@/icons/KnowledgeDocumentsIcon';
import { TokenStatsIcon } from '@/icons/TokenStatsIcon';
import { TrafficAllocationIcon } from '@/icons/TrafficAllocationIcon';
import { UserManagementIcon } from '@/icons/UserManagementIcon';
import { ToolsMcpIcon } from '@/icons/ToolsMcpIcon';
import { DshPluginsIcon } from '@/icons/DshPluginsIcon';
import { SkillsManagerIcon } from '@/icons/SkillsManagerIcon';
import { SettingsIcon } from '@/icons/SettingsIcon';
import { PositionRolesIcon } from '@/icons/PositionRolesIcon';
import { SystemAuditIcon } from '@/icons/SystemAuditIcon';
import { HookRulesIcon } from '@/icons/HookRulesIcon';
import { OntologyIcon } from '@/icons/OntologyIcon';
import { ResourceCenterIcon } from '@/icons/ResourceCenterIcon';
import { ArchiveOutline, BookOutline, GitNetworkOutline, LinkOutline, PulseOutline, SpeedometerOutline } from '@vicons/ionicons5';
import adminProductUiExtension from '@mogo-admin-product-extension';

const productRoutes = adminProductUiExtension.routes ?? [];

export const appRoutes: RouteRecordRaw[] = [
  {
    path: '/setup',
    name: 'Setup',
    component: () => import('@/views/auth/SetupPage.vue'),
    meta: {
      title: '系统初始化',
      hideInMenu: true,
      public: true,
    },
  },
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/auth/LoginPage.vue'),
    meta: {
      title: '登录',
      hideInMenu: true,
    },
  },
  {
    path: '/platform/login',
    name: 'PlatformLogin',
    component: () => import('@/views/auth/PlatformLoginPage.vue'),
    meta: {
      title: '平台管理员登录',
      hideInMenu: true,
      public: true,
    },
  },
  {
    path: '/invite/accept',
    name: 'InviteAccept',
    component: () => import('@/views/auth/InviteAcceptPage.vue'),
    meta: {
      title: '接受邀请',
      hideInMenu: true,
      public: true,
    },
  },
  {
    path: '/',
    component: () => import('@/layouts/BasicLayout.vue'),
    children: [
      {
        path: '',
        redirect: '/dashboard',
      },
      {
        path: '/dashboard',
        name: 'Dashboard',
        component: () => import('@/views/dashboard/DashboardPage.vue'),
        meta: { title: '工作台', icon: DashboardBarsIcon },
      },
      {
        path: '/profile',
        name: 'Profile',
        component: () => import('@/views/profile/ProfilePage.vue'),
        meta: { title: '个人中心', hideInMenu: true },
      },
      {
        // 技能列表已归入「资产中心」二级菜单（见下方 /assets children）；
        // 详情页继续保留 /skills/:id/... 的既有 URL。
        path: '/skills/:id/config',
        name: 'SkillConfig',
        component: () => import('@/views/skills/SkillConfigPage.vue'),
        meta: { title: 'Skill配置', hideInMenu: true },
      },
      {
        path: '/skills/:id/canary',
        name: 'SkillCanaryConfig',
        component: () => import('@/views/skills/SkillCanaryConfigPage.vue'),
        meta: { title: '灰度发布', hideInMenu: true },
      },
      // 045: 资产评级已并入「资产中心」的二级菜单，旧路径保留重定向（书签兼容）
      {
        path: '/trust-ratings',
        redirect: '/assets/ratings',
        meta: { hideInMenu: true },
      },
      {
        path: '/dsh-plugins',
        redirect: '/resources/dsh-plugins',
        meta: { hideInMenu: true },
      },
      // 「工具与 MCP」「连接器市场」已归入「资产中心」二级菜单（见下方 /assets children）；
      // 工具编辑页继续保留 /tools/new、/tools/:id/edit 的既有 URL。
      {
        // 054: 资源中心 —— 插件/记忆/模型/知识/本体 的统一一级入口
        // 父路由不设 component，子页面直接渲染到 BasicLayout 的 router-view；
        // 资源中心没有独立概览页，一级菜单点击时跳到「模型中心」。
        path: '/resources',
        redirect: '/resources/models',
        meta: { title: '资源中心', icon: ResourceCenterIcon },
        children: [
          {
            path: 'dsh-plugins',
            name: 'ResourceDshPlugins',
            component: () => import('@/views/dsh-plugins/DshPluginsPage.vue'),
            meta: { title: 'dshPlugins.title', icon: DshPluginsIcon },
          },
          {
            path: 'memories',
            name: 'ResourceMemories',
            component: () => import('@/views/memories/MemoriesPage.vue'),
            meta: { title: '记忆管理', icon: SkillsManagerIcon },
          },
          {
            path: 'models',
            name: 'ResourceModels',
            component: () => import('@/views/models/ModelsPage.vue'),
            meta: { title: '模型中心', icon: ModelsCenterIcon },
          },
          // 知识文档已迁移到「知识库」分组菜单（见下方 /knowledge/documents）。
          {
            path: 'ontologies',
            name: 'ResourceOntologies',
            component: () => import('@/views/ontologies/OntologyCatalogPage.vue'),
            meta: { title: '本体授权', icon: OntologyIcon },
          },
          {
            // 009: 钩子规则归入「资源中心」二级菜单，绝对路径保留 /hooks/rules 既有 URL
            path: '/hooks/rules',
            name: 'HookRules',
            component: () => import('@/views/hooks/HookRulesPage.vue'),
            meta: { title: '钩子规则', icon: HookRulesIcon },
          },
          // 053: 模板管理已归入「资产中心」二级菜单（见下方 /assets children）。
        ],
      },
      {
        path: '/memories',
        redirect: '/resources/memories',
        meta: { hideInMenu: true },
      },
      {
        path: '/tools/new',
        name: 'ToolCreate',
        component: () => import('@/views/tools/ToolEditPage.vue'),
        meta: { title: '新增工具连接', hideInMenu: true },
      },
      {
        path: '/tools/:id/edit',
        name: 'ToolEdit',
        component: () => import('@/views/tools/ToolEditPage.vue'),
        meta: { title: '编辑工具连接', hideInMenu: true },
      },
      // 051 决策 #2：数字员工归入「资产中心」二级菜单，旧路径保留重定向（书签兼容）
      {
        path: '/employees',
        redirect: '/assets/employees',
        meta: { hideInMenu: true },
      },
      {
        path: '/models',
        redirect: '/resources/models',
        meta: { hideInMenu: true },
      },
      {
        // 知识文档归入「知识库」分组菜单（原资源中心），规范路径回到 /knowledge/documents，
        // 与 /knowledge/wiki、/knowledge/graph 同前缀；页面内既有链接可直达，无需再走重定向。
        path: '/knowledge/documents',
        name: 'KnowledgeDocuments',
        component: () => import('@/views/knowledge/KnowledgeDocumentsPage.vue'),
        meta: { title: '知识文档', icon: KnowledgeDocumentsIcon, menuGroup: 'knowledge' },
      },
      {
        path: '/knowledge/wiki',
        name: 'KnowledgeWiki',
        component: () => import('@/views/knowledge/KnowledgeWikiPage.vue'),
        meta: { title: 'wiki.title', icon: BookOutline, menuGroup: 'knowledge', menuOrder: 20 },
      },
      {
        path: '/knowledge/graph',
        name: 'KnowledgeGraph',
        component: () => import('@/views/knowledge/KnowledgeGraphPage.vue'),
        meta: { title: 'graph.title', icon: GitNetworkOutline, menuGroup: 'knowledge', menuOrder: 30 },
      },
      {
        path: '/knowledge/documents/:id',
        name: 'KnowledgeDocumentDetail',
        component: () => import('@/views/knowledge/KnowledgeDocumentPreviewPage.vue'),
        meta: { title: '文档详情', hideInMenu: true },
      },
      // 资源中心下的旧路径保留重定向（书签兼容）；用函数显式透传 :id 与 query/hash：
      // Vue Router 4 的字符串重定向不会替换 :id 占位符，会把字面量 ":id" 当作文档 id。
      {
        path: '/resources/knowledge/documents',
        redirect: '/knowledge/documents',
        meta: { hideInMenu: true },
      },
      {
        path: '/resources/knowledge/documents/:id',
        redirect: (to) => ({ name: 'KnowledgeDocumentDetail', params: to.params, query: to.query, hash: to.hash }),
        meta: { hideInMenu: true },
      },
      {
        path: '/capability-stats',
        name: 'CapabilityStats',
        component: () => import('@/views/capability-stats/CapabilityStatsPage.vue'),
        meta: { title: 'capStats.menuTitle', icon: SpeedometerOutline },
      },
      {
        path: '/analytics',
        redirect: '/token-stats',
        meta: { hideInMenu: true },
      },
      {
        path: '/platform/tenants',
        name: 'PlatformTenants',
        component: () => import('@/views/platform/TenantsPage.vue'),
        meta: { title: '平台控制台', icon: SettingsIcon, platformOnly: true },
      },
      {
        path: '/platform/system-health',
        name: 'PlatformSystemHealth',
        component: () => import('@/views/platform/SystemHealthPage.vue'),
        meta: { title: '服务健康', hideInMenu: true, platformOnly: true },
      },
      {
        path: '/organizations/accounts',
        name: 'OrganizationAccounts',
        component: () => import('@/views/organizations/OrganizationAccountsPage.vue'),
        meta: { title: '账号组与账号', icon: AccountGroupsIcon, menuGroup: 'organizations' },
      },
      {
        path: '/organizations/users',
        name: 'OrganizationUsers',
        component: () => import('@/views/organizations/OrganizationUsersPage.vue'),
        meta: { title: '用户管理', icon: UserManagementIcon, menuGroup: 'organizations' },
      },
      {
        path: '/organizations/position-roles',
        name: 'PositionRoles',
        component: () => import('@/views/position-roles/PositionRolesPage.vue'),
        meta: { title: '用户岗位角色', icon: PositionRolesIcon, menuGroup: 'organizations' },
      },
      {
        path: '/organizations/traffic',
        name: 'TrafficAllocations',
        component: () => import('@/views/organizations/TrafficAllocationsPage.vue'),
        meta: { title: '流量分配', icon: TrafficAllocationIcon, menuGroup: 'organizations' },
      },
      {
        // 064: 项目额度并入流量分配「部门额度」弹窗的项目 tab（原独立菜单已移除）。
        // 旧路径仅保留重定向（书签 / 概览页额度层跳转兼容），query 原样透传；
        // 菜单节点已删除，menuIgnore 让它也不出现在「菜单管理」的只读路由清单里（063 同口径）。
        path: '/projects',
        name: 'Projects',
        redirect: (to) => ({ path: '/organizations/traffic', query: { ...to.query, open: 'quota' } }),
        meta: { title: '项目管理', hideInMenu: true, menuIgnore: true },
      },
      {
        path: '/organizations',
        redirect: '/organizations/users',
        meta: { hideInMenu: true },
      },
      {
        path: '/organizations/connectors',
        redirect: '/governance/connectors',
        meta: { title: '渠道连接器', hideInMenu: true, menuIgnore: true },
      },
      {
        path: '/governance/connectors',
        name: 'OrganizationConnectors',
        component: () => import('@/views/organizations/connectors/OrganizationConnectorsPage.vue'),
        meta: { title: 'connectors.menuTitle', icon: LinkOutline, menuGroup: 'integrations', menuOrder: 10 },
      },
      ...productRoutes,
      {
        path: '/ontologies',
        redirect: '/resources/ontologies',
        meta: { hideInMenu: true },
      },
      {
        // 045: 资产中心 —— 资产相关页面的统一入口（一级菜单 + 二级子页）
        // 父路由不设 component，二级页面直接渲染到 BasicLayout 的 router-view；
        // path '' 的子路由是「资产中心」自身的概览页。
        // 技能 / 工具与 MCP / 连接器市场三类一等资产的管理页作为二级菜单归入此处，
        // 子路由用绝对路径，保留 /skills、/tools、/connectors 的既有 URL 与书签，
        // 只调整菜单层级；详情页（/skills/:id/...、/tools/:id/edit）仍在根层级。
        path: '/assets',
        meta: { title: '资产中心', icon: SkillsManagerIcon },
        children: [
          {
            path: '',
            name: 'Assets',
            component: () => import('@/views/AssetsPage.vue'),
            meta: { title: '资产中心', hideInMenu: true },
          },
          {
            path: '/skills',
            name: 'Skills',
            component: () => import('@/views/skills/SkillsPage.vue'),
            meta: { title: '技能管理', icon: SkillsManagerIcon },
          },
          {
            path: '/tools',
            name: 'Tools',
            component: () => import('@/views/tools/ToolsPage.vue'),
            meta: { title: '工具与 MCP', icon: ToolsMcpIcon },
          },
          {
            path: '/connectors',
            name: 'ConnectorMarket',
            component: () => import('@/views/connectors/ConnectorMarketPage.vue'),
            meta: { title: '连接器市场', icon: ToolsMcpIcon },
          },
          {
            // 036: L1–L4 评级与变更管理
            path: 'ratings',
            name: 'AssetRatings',
            component: () => import('@/views/trust-ratings/TrustRatingPage.vue'),
            meta: { title: '资产评级' },
          },
          {
            // 037: 上架 / 下架（即时生效，下架不撤销存量授权）
            path: 'listings',
            name: 'AssetListings',
            component: () => import('@/views/portal/PortalListingPage.vue'),
            meta: { title: '资产上架' },
          },
          {
            // 063: 申领审批功能并入统一审批中心（/approvals-center「申领审批」视图），
            // 旧路径仅保留重定向（书签 / 045 互链兼容），query（asset_type/asset_key）原样透传。
            // 菜单节点已删除，menuIgnore 让它也不出现在「菜单管理」的只读路由清单里。
            path: 'approvals',
            redirect: (to) => ({ path: '/approvals-center', query: { ...to.query, tab: 'portal' } }),
            meta: { title: '资产审批', hideInMenu: true, menuIgnore: true },
          },
          {
            // 051: 数字员工归入资产中心（原独立一级菜单，现并入资产中心二级）
            // 路径用**相对**写法（与同级 ratings / listings / approvals 一致）：
            // Vue Router 4 中以 `/` 开头的绝对路径会忽略父路由前缀，
            // 实际 URL 仍是 /employees，与页面内 push 的 /assets/employees 不匹配。
            path: 'employees',
            name: 'Employees',
            component: () => import('@/views/employees/EmployeeManagePage.vue'),
            meta: { title: '数字员工', icon: SkillsManagerIcon },
          },
          {
            path: 'employees/create',
            name: 'EmployeeCreate',
            component: () => import('@/views/employees/EmployeeEditPage.vue'),
            meta: { title: '新建数字员工', hideInMenu: true },
          },
          {
            path: 'employees/edit/:id',
            name: 'EmployeeEdit',
            component: () => import('@/views/employees/EmployeeEditPage.vue'),
            meta: { title: '编辑数字员工', hideInMenu: true },
          },
          {
            // 053: 模板管理归入「资产中心」二级菜单（原在资源中心）。
            // 相对路径在 /assets 父路由下得到 /assets/templates——URL、书签与
            // 055 菜单配置里的节点 key 均不变，只调整菜单层级。
            path: 'templates',
            name: 'AssetTemplates',
            component: () => import('@/views/templates/TemplateManagePage.vue'),
            meta: { title: '模板管理' },
          },
        ],
      },
      // 深链兼容：技能 / 工具 / 连接器三个子页在 /assets 的 children 里用绝对路径
      // 注册到根层级（/skills、/tools、/connectors），/assets/skills 等本身无匹配，
      // 手输 URL / 书签 / 外链会落到空壳。这里补重定向到实际注册的绝对路径。
      {
        path: '/assets/skills',
        redirect: '/skills',
        meta: { hideInMenu: true },
      },
      {
        path: '/assets/tools',
        redirect: '/tools',
        meta: { hideInMenu: true },
      },
      {
        path: '/assets/connectors',
        redirect: '/connectors',
        meta: { hideInMenu: true },
      },
      // 037: 门户上架 / 审批已并入「资产中心」二级菜单，旧路径保留重定向（书签兼容）
      {
        path: '/portal/listings',
        redirect: '/assets/listings',
        meta: { hideInMenu: true },
      },
      {
        // 037 → 045 → 063 逐级收敛：旧门户审批路径直接落到审批中心申领审批视图。
        // 与 /assets/approvals 一样只保留重定向，不进菜单管理只读清单。
        path: '/portal/approvals',
        redirect: (to) => ({ path: '/approvals-center', query: { ...to.query, tab: 'portal' } }),
        meta: { hideInMenu: true, menuIgnore: true },
      },
      {
        // 045: 系统审计 —— 审计相关页面统一入口（一级菜单 + 二级子页）
        // 父路由不设 component，二级页面直接渲染到 BasicLayout 的 router-view；
        // path '' 的子路由是「系统审计」自身的概览页。
        path: '/audit',
        meta: { title: '系统审计', icon: SystemAuditIcon },
        children: [
          {
            path: '',
            name: 'SystemAudit',
            component: () => import('@/views/system-audit/SystemAuditPage.vue'),
            meta: { title: '系统审计', hideInMenu: true },
          },
          {
            // 038: 出站白名单（platform/tenant/tool 三层并集，默认拒绝）
            path: 'egress-allowlist',
            name: 'EgressAllowlist',
            component: () => import('@/views/egress/EgressAllowlistPage.vue'),
            meta: { title: '出站访问控制' },
          },
          {
            // 038: 出站判定审计（egress.allowed / egress.denied）
            path: 'egress-logs',
            name: 'EgressLogs',
            component: () => import('@/views/egress/EgressLogsPage.vue'),
            meta: { title: '出站审计日志' },
          },
          {
            // ③: Sandbox 执行记录（每步 call 的扁平审计轨迹）
            path: 'sandbox-executions',
            name: 'SandboxExecutions',
            component: () => import('@/views/sandbox/ExecutionRecordsPage.vue'),
            meta: { title: 'Sandbox 执行记录' },
          },
          {
            // Token 统计归入「系统审计」二级菜单，绝对路径保留 /token-stats 既有 URL
            path: '/token-stats',
            name: 'TokenStats',
            component: () => import('@/views/analytics/AnalyticsPage.vue'),
            meta: { title: 'Token 统计', icon: TokenStatsIcon },
          },
        ],
      },
      // 旧路径保留重定向（书签兼容）
      {
        path: '/system-audit',
        redirect: '/audit',
        meta: { hideInMenu: true },
      },
      {
        // 部署状态与诊断：服务 / 镜像 / Sandbox 镜像 / 源码版本 + 复制诊断内容
        path: '/system/status',
        name: 'DeploymentStatus',
        component: () => import('@/views/deployment-status/DeploymentStatusPage.vue'),
        meta: { title: '部署状态', icon: PulseOutline, menuGroup: 'operations' },
      },
      {
        // 离线包与 Sandbox 镜像的导入导出管理（仅系统运维可见）
        path: '/system/offline-packages',
        name: 'OfflinePackages',
        component: () => import('@/views/offline-packages/OfflinePackagesPage.vue'),
        meta: { title: '离线包管理', icon: ArchiveOutline, menuGroup: 'operations', systemOperatorOnly: true },
      },
      {
        path: '/egress/allowlist',
        redirect: '/audit/egress-allowlist',
        meta: { hideInMenu: true },
      },
      {
        path: '/egress/logs',
        redirect: '/audit/egress-logs',
        meta: { hideInMenu: true },
      },
      {
        // 056: 统一审批中心（tool/portal/sop 三来源待办聚合视图）
        path: '/approvals-center',
        name: 'ApprovalCenter',
        component: () => import('@/views/approvals/ApprovalCenterPage.vue'),
        meta: { title: '审批中心', icon: SystemAuditIcon },
      },
      {
        path: '/settings',
        name: 'Settings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '设置', icon: SettingsIcon },
      },
      {
        // 055: 菜单管理归入「权限中心」分组（硬编码分组由 menuGroup 合并），
        // 页面本身仍用 /settings/menus 路径，与设置类页面保持一致的 URL 命名空间。
        path: '/settings/menus',
        name: 'MenuManagement',
        component: () => import('@/views/settings/MenuManagePage.vue'),
        meta: { title: '菜单管理', icon: SettingsIcon, menuGroup: 'organizations' },
      },
      {
        path: '/settings/shortcuts',
        name: 'ShortcutSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '快捷入口', hideInMenu: true },
      },
      {
        path: '/settings/shortcuts/default',
        name: 'ShortcutDefaultSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '默认快捷入口', hideInMenu: true },
      },
      {
        path: '/settings/presentation',
        name: 'PresentationSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: 'PPT 生成设置', hideInMenu: true },
      },
      {
        path: '/settings/external-search',
        name: 'ExternalSearchSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '外部搜索', hideInMenu: true },
      },
      {
        path: '/settings/knowledge',
        name: 'KnowledgeSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '知识库设置', hideInMenu: true },
      },
      {
        path: '/settings/page-collection',
        name: 'PageCollectionSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '页面采集设置', hideInMenu: true },
      },
      {
        path: '/settings/topic-admission',
        name: 'TopicAdmissionSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '任务准入', hideInMenu: true },
      },
      {
        path: '/settings/sandbox',
        name: 'SandboxSettings',
        component: () => import('@/views/settings/ExternalSearchSettingsPage.vue'),
        meta: { title: '沙箱设置', hideInMenu: true },
      },
    ],
  },
  ...productRoutes,
];
