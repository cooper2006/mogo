import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import path from 'node:path';

const productExtensionEnv = process.env.MOGO_ADMIN_PRODUCT_UI_EXTENSION?.trim();
const productExtensionPath = productExtensionEnv
  ? path.resolve(productExtensionEnv)
  : path.resolve(__dirname, './src/product/community.ts');

export default defineConfig(({ command }) => ({
  // The production admin app is always mounted below /admin by the gateway.
  // Keep the build safe even when a Docker/build environment omits the variable.
  base: process.env.VITE_BASE_PATH || (command === 'build' ? '/admin/' : '/'),
  plugins: [vue()],
  build: {
    // Disable sourcemap in production to prevent source code leakage (QF-009).
    sourcemap: false,
    // 026 T035: 生产构建优化 —— 显式报告 gzip 体积、CSS 代码分割、静态资源内联阈值、
    // 模块预加载 polyfill、带 hash 的 chunk 文件名（便于 CDN 长缓存）。
    // 实际 gzip/brotli 传输压缩由 nginx/CDN 层完成（见 deploy/nginx/static-assets-cdn.conf）。
    reportCompressedSize: true,
    cssCodeSplit: true,
    assetsInlineLimit: 4096,
    modulePreload: { polyfill: true },
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        // 产物目录名必须与 SPA 路由路径错开。
        //
        // 网关 `location /admin/` 会把 `/admin/<path>` 重写为 `/<path>` 再交给本
        // 容器的 nginx。若产物目录叫 `assets/`，SPA 路由 `/admin/assets`（资产中心）
        // 重写后就是 `/assets` —— nginx 的 `try_files $uri $uri/` 会把它当成静态
        // 目录并 301 到 `/assets/`，而这个 301 由**容器内** nginx 生成，Location
        // 用的是容器 listen 端口（80）而不是网关端口，浏览器跟随后直接连 80 端口
        // 被拒。改用 `static/` 后产物 URL 变为 `/admin/static/<file>`，与任何路由
        // 路径都不冲突，SPA 路由直接 fallback 到 index.html。
        chunkFileNames: 'static/[name]-[hash].js',
        // 入口 chunk 默认走 `assets/`（Vite 的 entryFileNames 默认值），
        // 必须一起改，否则入口 JS 仍落在 assets/ 目录，SPA 路由 /admin/assets
        // 会再次被 nginx 当成静态目录 301。
        entryFileNames: 'static/[name]-[hash].js',
        assetFileNames: 'static/[name]-[hash][extname]',
        manualChunks: {
          'vendor-vue': ['vue', 'vue-router', 'pinia'],
          'vendor-ui': ['naive-ui'],
          'vendor-editor': ['codemirror', '@codemirror/commands', '@codemirror/lang-python', '@codemirror/state', '@codemirror/view'],
          'vendor-pdf': ['pdfjs-dist'],
          'vendor-http': ['axios'],
        },
      },
    },
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      '@mogo-admin-product-extension': productExtensionPath,
      '@mogo-admin-web': path.resolve(__dirname, './src'),
      // 双端共享源码：packages/shared-ui 为唯一数据源，改这里两端同时生效。
      '@mogo/shared-ui': path.resolve(__dirname, '../../packages/shared-ui/src'),
      'vue': path.resolve(__dirname, './node_modules/vue'),
      // 共享组件从 packages/ 引入的编辑器依赖：显式指向本 app 的 node_modules
      // （从 packages/ 目录向上找不到 apps/*/node_modules）。
      'codemirror': path.resolve(__dirname, './node_modules/codemirror'),
      '@codemirror/state': path.resolve(__dirname, './node_modules/@codemirror/state'),
      '@codemirror/commands': path.resolve(__dirname, './node_modules/@codemirror/commands'),
      '@codemirror/view': path.resolve(__dirname, './node_modules/@codemirror/view'),
      '@codemirror/lang-python': path.resolve(__dirname, './node_modules/@codemirror/lang-python'),
      'naive-ui': path.resolve(__dirname, './node_modules/naive-ui'),
      'axios': path.resolve(__dirname, './node_modules/axios'),
    },
  },
  server: {
    host: '0.0.0.0',
    port: 3100,
    proxy: {
      '/admin-api': {
        target: process.env.VITE_ADMIN_API_TARGET || 'http://127.0.0.1:8100',
        changeOrigin: true,
        rewrite: (sourcePath) => sourcePath.replace(/^\/admin-api/, ''),
      },
      '/askai-api': {
        target: process.env.VITE_CHAT_API_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (sourcePath) => sourcePath.replace(/^\/askai-api/, ''),
      },
    },
  },
}));
