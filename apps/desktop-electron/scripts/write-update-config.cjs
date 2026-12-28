const { writeFile, rm } = require('node:fs/promises')
const { join } = require('node:path')
const { Arch } = require('builder-util')
const { ensureCuaHelperPermissions } = require('./sign-cua-helper.cjs')
const { normalizeUpdateBaseUrl } = require('./update-base-url.cjs')


/**
 * electron-builder does not create app-update.yml for a directory-only build.
 * MOGO signs and notarizes that directory before packaging it with
 * --prepackaged, so the updater configuration must be present before signing.
 */
module.exports = async function writeUpdateConfig(context) {
  const platform = context.electronPlatformName
  const arch = Arch[context.arch]
  if (!platform || !arch) {
    throw new Error(`Cannot determine update target (platform=${platform}, arch=${context.arch})`)
  }

  const baseUrl = normalizeUpdateBaseUrl(process.env.MOGO_UPDATE_BASE_URL)
  const resourcesDir = context.packager.getResourcesDir(context.appOutDir)
  if (platform === 'darwin') {
    ensureCuaHelperPermissions(resourcesDir)
  }
  const configPath = join(resourcesDir, 'app-update.yml')
  if (!baseUrl) {
    await rm(configPath, { force: true })
    return
  }
  const content = [
    'provider: generic',
    `url: ${JSON.stringify(`${baseUrl}/${platform}/${arch}`)}`,
    `updaterCacheDirName: ${JSON.stringify(context.packager.appInfo.updaterCacheDirName)}`,
  ]
  if (platform === 'win32') {
    // electron-updater skips Authenticode verification when publisherName is absent.
    // Require the full certificate subject DN so NSIS updates cannot be downgraded.
    const publisherName = (process.env.MOGO_UPDATE_PUBLISHER_NAME || '').trim()
    if (!publisherName || !publisherName.includes('CN=') || !/^[^=]+=[^,]+(?:,[^=]+=[^,]+)+$/.test(publisherName)) {
      throw new Error('MOGO_UPDATE_PUBLISHER_NAME must contain the full Windows code-signing certificate subject (CN=...)')
    }
    content.push(`publisherName: ${JSON.stringify(publisherName)}`)
  }
  content.push('')

  await writeFile(configPath, content.join('\n'), 'utf8')
}