import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'

const communityProductExtension = fileURLToPath(new URL('./src/product/community.ts', import.meta.url))
const configuredProductExtension = process.env.MOGO_PRODUCT_UI_EXTENSION?.trim()
const developmentService = process.env.MOGO_DEV_SERVICE_URL?.trim().replace(/\/+$/, '')

// https://vitejs.dev/config/
export default defineConfig({
    plugins: [vue()],
    resolve: {
        alias: {
            // 与 admin-web 对齐：`@/xxx` 指向 src，供组件内绝对路径引用（045 资产中心门户页使用）。
            '@': fileURLToPath(new URL('./src', import.meta.url)),
            '@mogo-product-extension': configuredProductExtension || communityProductExtension,
            '@movo-product-extension': configuredProductExtension || communityProductExtension,
            '@mogo-user-web': fileURLToPath(new URL('./src', import.meta.url)),
            '@movo-user-web': fileURLToPath(new URL('./src', import.meta.url)),
            // 双端共享源码：packages/shared-ui 为唯一数据源，改这里两端同时生效。
            '@mogo/shared-ui': fileURLToPath(new URL('../../packages/shared-ui/src', import.meta.url)),
            'vue': fileURLToPath(new URL('./node_modules/vue', import.meta.url)),
            // 共享组件从 packages/ 引入的编辑器依赖：显式指向本 app 的 node_modules
            // （从 packages/ 目录向上找不到 apps/*/node_modules）。
            'codemirror': fileURLToPath(new URL('./node_modules/codemirror', import.meta.url)),
            '@codemirror/state': fileURLToPath(new URL('./node_modules/@codemirror/state', import.meta.url)),
            '@codemirror/commands': fileURLToPath(new URL('./node_modules/@codemirror/commands', import.meta.url)),
            '@codemirror/view': fileURLToPath(new URL('./node_modules/@codemirror/view', import.meta.url)),
            '@codemirror/lang-python': fileURLToPath(new URL('./node_modules/@codemirror/lang-python', import.meta.url)),
            'naive-ui': fileURLToPath(new URL('./node_modules/naive-ui', import.meta.url)),
            'axios': fileURLToPath(new URL('./node_modules/axios', import.meta.url)),
        },
    },
    build: {
        target: 'esnext',
        // Disable sourcemap in production to prevent source code leakage (QF-009).
        sourcemap: false,
        // 026 T035: 生产构建优化 —— gzip 体积报告、CSS 代码分割、静态资源内联阈值、
        // 模块预加载 polyfill、带 hash 的 chunk 文件名（CDN 长缓存友好）。
        // 传输层 gzip/brotli 压缩由 nginx/CDN 完成（deploy/nginx/static-assets-cdn.conf）。
        reportCompressedSize: true,
        cssCodeSplit: true,
        assetsInlineLimit: 4096,
        modulePreload: { polyfill: true },
        chunkSizeWarningLimit: 600,
        rollupOptions: {
            output: {
                // 与 admin-web 保持一致：产物目录名不叫 `assets/`。
                //
                // 网关把 `/admin/<path>` 重写为 `/<path>` 后交给容器内 nginx，
                // `try_files $uri $uri/` 会把「与产物目录同名的路径」当成静态目录
                // 并 301 到 `<dir>/`，而该 301 的 Location 由容器内 nginx 生成，
                // 丢失了网关端口（浏览器跳到 80 端口连接被拒）。改用 `static/`
                // 后，任何 SPA 路由都不会再与静态产物目录重名。
                chunkFileNames: 'static/[name]-[hash].js',
                // 入口 chunk 默认走 `assets/`（Vite 的 entryFileNames 默认值），
                // 必须一起改，否则入口 JS 仍落在 assets/ 目录。
                entryFileNames: 'static/[name]-[hash].js',
                assetFileNames: 'static/[name]-[hash][extname]',
                manualChunks: {
                    'vendor-vue': ['vue'],
                    'vendor-ui': ['naive-ui', '@vicons/ionicons5'],
                    'vendor-editor': ['codemirror', '@codemirror/commands', '@codemirror/lang-python', '@codemirror/state', '@codemirror/view'],
                    'vendor-terminal': ['@xterm/xterm', '@xterm/addon-fit'],
                    'vendor-pdf': ['pdfjs-dist'],
                    'vendor-http': ['axios'],
                    'vendor-highlight': ['highlight.js'],
                },
            },
        },
    },
    optimizeDeps: {
        esbuildOptions: {
            target: 'esnext',
        },
    },
    server: {
        host: '0.0.0.0',
        port: 3000,
        proxy: developmentService ? Object.fromEntries(
            ['/api', '/portal-api', '/knowledge-api', '/sso', '/aigc', '/askai-api', '/admin-api']
                .map((prefix) => [prefix, {
                    target: developmentService,
                    changeOrigin: true,
                    ws: prefix === '/askai-api',
                    ...(prefix === '/askai-api' ? { headers: { 'X-Forwarded-Prefix': '/askai-api' } } : {}),
                }]),
        ) : {
            '/api': {
                target: process.env.VITE_LEGACY_API_TARGET || 'http://127.0.0.1:8000',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/api/, ''),
            },
            '/portal-api': {
                target: process.env.VITE_PORTAL_API_TARGET || 'http://127.0.0.1:8100',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/portal-api/, ''),
            },
            '/knowledge-api': {
                target: process.env.VITE_KNOWLEDGE_API_TARGET || 'http://127.0.0.1:8100',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/knowledge-api/, ''),
            },
            '/sso': {
                target: process.env.VITE_SSO_API_TARGET || 'http://127.0.0.1:8100',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/sso/, ''),
            },
            '/aigc': {
                target: process.env.VITE_AIGC_API_TARGET || 'http://127.0.0.1:8000',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/aigc/, ''),
            },
            '/askai-api': {
                target: process.env.VITE_CHAT_API_TARGET || 'http://localhost:8000',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/askai-api/, ''),
                // 与 deploy/nginx/nginx.conf 对齐：chat-api 的旧 /api/* → /api/v1/*
                // 301 会把 X-Forwarded-Prefix 拼回 Location，否则浏览器跟随后落到
                // 本站 /api/v1/*，vite 再 strip /api → chat-api /v1/* → 404。
                headers: { 'X-Forwarded-Prefix': '/askai-api' },
                ws: true,
            },
            '/admin-api': {
                target: process.env.VITE_ADMIN_API_TARGET || 'http://127.0.0.1:8100',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/admin-api/, ''),
            },
        }
    }
})
