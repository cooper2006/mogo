# MOGO Desktop

The Electron desktop application is an optional, independent build. Cloning MOGO
includes its source; server installation, Docker builds, and normal deployment
do not install or package the desktop application.

Enter this directory to work on it (Node.js 24.9+):

```sh
cd apps/desktop-electron
npm ci
npm run dev
```

The development command starts the local user-web UI and Electron with hot reload.
Run the MOGO backend separately. To connect the local UI to another service, set
`MOGO_DEV_SERVICE_URL` to the service origin. No official service is selected by default.
Install the Runtime Host dependencies in `services/chat-api/dsh/runtime-host`
using its documented package manager before running local agent tasks.

See [BUILDING.md](BUILDING.md) for independent packaging and [UPDATES.md](UPDATES.md)
for optional updates. MOGO supplies no signing identity, certificate, account,
notarization credential, or distribution service for user-built packages.

All builds remain subject to the repository [license](../../LICENSE). Do not
remove, obscure, replace, or modify the MOGO logo, application icons, MOGO
copyright notices, or the MOGO name in the Agents and desktop application.
Choosing your own packaging or signing method does not waive these obligations.
