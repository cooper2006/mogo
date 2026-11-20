# ⚠️ 仅开发用（vite dev server，端口 3000）。
# compose 的正式构建走同目录 `Dockerfile.prod`（pnpm + 离线 store bundle）。
# 不要把这个文件的 `npm install` 当作项目包管理器的证据 —— 依赖解析用的是 pnpm-lock.yaml。

FROM node:24-bookworm-slim

WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm install

# Copy source
COPY . .

# Expose port
EXPOSE 3000

# Start dev server
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "3000"]
