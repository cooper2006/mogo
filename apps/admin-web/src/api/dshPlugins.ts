/**
 * Barrel：让双端逐字节的共享组件统一写 `@/api/dshPlugins`。
 * admin 端真实 API 模块是 ./dsh-plugins（kebab），此处只做再导出；
 * 用户端该路径即真实模块 apps/user-web/src/api/dshPlugins.ts。
 */
export * from './dsh-plugins'
