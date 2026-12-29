import { createHash, randomUUID } from 'node:crypto'
import { createReadStream, createWriteStream } from 'node:fs'
import { cp, lstat, mkdir, readdir, readFile, rename, rm, writeFile } from 'node:fs/promises'
import { basename, dirname, join, resolve } from 'node:path'
import { createInterface } from 'node:readline'
import { Transform } from 'node:stream'
import { pipeline } from 'node:stream/promises'

const PROFILE = /^rp-[a-f0-9]{24}$/
const SESSION = /^dsh-[a-f0-9-]{36}$/
const TENANT = /^[A-Za-z0-9._-]{1,128}$/

function profileStorageRoot(storageRoot, tenantId, profileVersion) {
  const isolationKey = `tenant:${tenantId}:profile:${profileVersion}`
  const key = createHash('sha256').update(isolationKey).digest('hex')
  return resolve(storageRoot, key)
}

// Mirrors dsh-session-persistence-jsonl's projectDir naming so migrated
// sessions land where the official persistence layer expects them.
function projectKey(cwd) {
  if (cwd.length === 0) throw new Error('cannot encode an empty project path')
  let readable = ''
  let separatorRun = false
  for (let i = 0; i < cwd.length; i++) {
    const code = cwd.charCodeAt(i)
    const ch = String.fromCharCode(code)
    if (ch === '/' || ch === '\\' || ch === ':') {
      if (!separatorRun) readable += '-'
      separatorRun = true
    } else if (ch !== '~' && /^[A-Za-z0-9._-]$/.test(ch)) {
      readable += ch
      separatorRun = false
    } else {
      readable += '~' + code.toString(16).toUpperCase().padStart(4, '0')
      separatorRun = false
    }
  }
  const slug = readable.replace(/^-+/, '') || 'root'
  return `--${slug.slice(0, 251)}--`
}

async function hashRawFile(file, hash) {
  for await (const chunk of createReadStream(file)) hash.update(chunk)
}

async function hashFileWithoutHeaderCwd(file, hash) {
  const input = createReadStream(file, { encoding: 'utf8' })
  let first = true
  let pending = ''
  try {
    for await (const chunk of input) {
      if (!first) {
        hash.update(chunk)
        continue
      }
      pending += chunk
      const newline = pending.indexOf('\n')
      if (newline === -1) continue
      const line = pending.slice(0, newline)
      let parsed
      try { parsed = JSON.parse(line) } catch { parsed = undefined }
      if (parsed && typeof parsed === 'object' && parsed.type === 'session') {
        delete parsed.cwd
        hash.update(JSON.stringify(parsed) + '\n')
      } else {
        hash.update(line + '\n')
      }
      hash.update(pending.slice(newline + 1))
      pending = ''
      first = false
    }
  } finally {
    input.destroy()
  }
  if (first && pending.length > 0) hash.update(pending)
}

async function sessionJournalState(directory, { ignoreHeaderCwd = false } = {}) {
  const names = (await readdir(directory)).filter(name => /^session(?:\.v\d+)?\.jsonl$/.test(name))
  const entries = await Promise.all(names.map(async name => {
    const hash = createHash('sha256')
    const file = join(directory, name)
    if (ignoreHeaderCwd) await hashFileWithoutHeaderCwd(file, hash)
    else await hashRawFile(file, hash)
    return `${name}:${hash.digest('hex')}`
  }))
  return entries.sort().join('|')
}

function logVersion(name) {
  const match = /\.v(\d+)\.jsonl$/.exec(name)
  return match ? Number(match[1]) : 0
}

async function inspectSessionLog(directory) {
  let names
  try {
    names = (await readdir(directory)).filter(name => /^session(?:\.v\d+)?\.jsonl$/.test(name))
  } catch (error) {
    if (error.code === 'ENOENT') return undefined
    throw error
  }
  if (names.length === 0) return undefined
  names.sort((a, b) => logVersion(b) - logVersion(a))
  const logName = names[0]
  const input = createReadStream(join(directory, logName), { encoding: 'utf8' })
  const lines = createInterface({ input, crlfDelay: Infinity })
  let header
  let derivedCwd
  try {
    for await (const line of lines) {
      if (!line.trim()) continue
      let parsed
      try { parsed = JSON.parse(line) } catch { return undefined }
      if (header === undefined) {
        if (parsed?.type !== 'session') return undefined
        header = parsed
        continue
      }
      if ((parsed?.type === 'workspace-root/change' || parsed?.type === 'working-directory/change') &&
          typeof parsed?.data?.cwd === 'string' && parsed.data.cwd.length > 0) {
        derivedCwd = parsed.data.cwd
        break
      }
    }
  } finally {
    lines.close()
    input.destroy()
  }
  if (header === undefined) return undefined
  const headerCwd = typeof header.cwd === 'string' && header.cwd.length > 0 ? header.cwd : undefined
  return { logName, headerCwd, derivedCwd, cwd: headerCwd ?? derivedCwd }
}

async function locateSession(root, sessionId) {
  let entries
  try {
    entries = await readdir(root, { withFileTypes: true })
  } catch (error) {
    if (error.code === 'ENOENT') return undefined
    throw error
  }
  const candidates = []
  for (const entry of entries) {
    if (!entry.isDirectory() || (entry.name !== '_no-cwd' && !entry.name.startsWith('--'))) continue
    const directory = join(root, entry.name, sessionId)
    const info = await lstat(directory).catch(error => {
      if (error.code === 'ENOENT') return undefined
      throw error
    })
    if (!info?.isDirectory()) continue
    const log = await inspectSessionLog(directory)
    const expectedProject = log?.cwd === undefined ? '_no-cwd' : projectKey(log.cwd)
    candidates.push({ directory, project: entry.name, log, canonical: entry.name === expectedProject })
  }
  return candidates.find(candidate => candidate.canonical) ?? candidates[0]
}

async function readJournal(directory, logName) {
  const file = join(directory, logName)
  const text = await readFile(file, 'utf8')
  const lines = text.split('\n')
  if (lines.length > 0 && lines[lines.length - 1] === '') lines.pop()
  if (lines.length === 0) return undefined
  return { file, headerLine: lines[0], body: lines.slice(1) }
}

function eventSequence(line) {
  try {
    const parsed = JSON.parse(line)
    return typeof parsed?.seq === 'number' ? parsed.seq : undefined
  } catch {
    return undefined
  }
}

function tailIsContinuation(body, extension) {
  if (extension.length === 0) return false
  let lastSequence
  for (const line of body) {
    const seq = eventSequence(line)
    if (seq !== undefined) lastSequence = seq
  }
  for (const line of extension) {
    const seq = eventSequence(line)
    if (seq === undefined) return false
    if (lastSequence !== undefined && seq <= lastSequence) return false
    lastSequence = seq
  }
  return true
}

async function mergeJournalTail(canonical, other) {
  if (other.body.length <= canonical.body.length) return false
  for (let index = 0; index < canonical.body.length; index++) {
    if (canonical.body[index] !== other.body[index]) return false
  }
  const extension = other.body.slice(canonical.body.length)
  if (!tailIsContinuation(canonical.body, extension)) return false
  const temporary = `${canonical.file}.merge-${randomUUID()}`
  try {
    await writeFile(temporary, `${canonical.headerLine}\n${[...canonical.body, ...extension].join('\n')}\n`, { mode: 0o600 })
    await rename(temporary, canonical.file)
  } catch (error) {
    await rm(temporary, { force: true })
    throw error
  }
  return true
}

async function deduplicateProfileRoot(root, storageRoot) {
  let projectEntries
  try {
    projectEntries = await readdir(root, { withFileTypes: true })
  } catch (error) {
    if (error.code === 'ENOENT') return 0
    throw error
  }
  const bySession = new Map()
  for (const projectEntry of projectEntries) {
    if (!projectEntry.isDirectory() || (projectEntry.name !== '_no-cwd' && !projectEntry.name.startsWith('--'))) continue
    const projectDir = join(root, projectEntry.name)
    let sessionEntries
    try {
      sessionEntries = await readdir(projectDir, { withFileTypes: true })
    } catch (error) {
      if (error.code === 'ENOENT') continue
      throw error
    }
    for (const sessionEntry of sessionEntries) {
      if (!sessionEntry.isDirectory() || !SESSION.test(sessionEntry.name)) continue
      const candidates = bySession.get(sessionEntry.name) ?? []
      candidates.push({ project: projectEntry.name, directory: join(projectDir, sessionEntry.name) })
      bySession.set(sessionEntry.name, candidates)
    }
  }
  let quarantined = 0
  for (const [sessionId, candidates] of bySession) {
    if (candidates.length < 2) continue
    const enriched = await Promise.all(candidates.map(async candidate => ({
      ...candidate, log: await inspectSessionLog(candidate.directory),
    })))
    const canonicalCandidates = enriched.filter(candidate => {
      const expected = candidate.log?.cwd === undefined ? '_no-cwd' : projectKey(candidate.log.cwd)
      return candidate.project === expected
    })
    const keep = canonicalCandidates[0] ?? enriched[0]
    if (keep.log?.headerCwd === undefined && keep.log?.derivedCwd !== undefined) {
      await rewriteSessionHeader(join(keep.directory, keep.log.logName), keep.log.derivedCwd)
      keep.log = { ...keep.log, headerCwd: keep.log.derivedCwd }
    }
    for (const candidate of enriched) {
      if (candidate === keep) continue
      if (keep.log?.logName && candidate.log?.logName) {
        const keepJournal = await readJournal(keep.directory, keep.log.logName)
        const otherJournal = await readJournal(candidate.directory, candidate.log.logName)
        if (keepJournal && otherJournal) await mergeJournalTail(keepJournal, otherJournal)
      }
      const quarantineRoot = join(storageRoot, '.duplicate-sessions', basename(root), candidate.project)
      await mkdir(quarantineRoot, { recursive: true })
      const target = join(quarantineRoot, `${sessionId}-${Date.now()}-${randomUUID().slice(0, 8)}`)
      await rename(candidate.directory, target)
      quarantined++
    }
  }
  return quarantined
}

async function rewriteSessionHeader(file, cwd) {
  const temporary = `${file}.header-${randomUUID()}`
  let pending = ''
  let rewritten = false
  const transform = new Transform({
    transform(chunk, _encoding, callback) {
      try {
        if (rewritten) {
          callback(null, chunk)
          return
        }
        pending += chunk
        const newline = pending.indexOf('\n')
        if (newline === -1) {
          callback()
          return
        }
        const header = JSON.parse(pending.slice(0, newline))
        const rest = pending.slice(newline + 1)
        pending = ''
        rewritten = true
        callback(null, `${JSON.stringify({ ...header, cwd })}\n${rest}`)
      } catch (error) {
        callback(error)
      }
    },
    flush(callback) {
      try {
        if (rewritten) {
          callback()
          return
        }
        const header = JSON.parse(pending)
        callback(null, JSON.stringify({ ...header, cwd }))
      } catch (error) {
        callback(error)
      }
    },
  })
  try {
    await pipeline(
      createReadStream(file, { encoding: 'utf8' }),
      transform,
      createWriteStream(temporary, { mode: 0o600 }),
    )
    await rename(temporary, file)
  } catch (error) {
    await rm(temporary, { force: true })
    throw error
  }
}

export class PluginHistoryMaterializer {
  constructor(storageRoot) { this.storageRoot = resolve(storageRoot) }

  async hydrate({ tenantId, targetProfileVersion, sessions }, { beforeReplace } = {}) {
    if (!TENANT.test(tenantId) || !PROFILE.test(targetProfileVersion) ||
        !Array.isArray(sessions) || sessions.length > 100 ||
        sessions.some(item => !PROFILE.test(item?.profileVersion) || !SESSION.test(item?.sessionId))) {
      throw new TypeError('invalid plugin history request')
    }
    const destinationRoot = profileStorageRoot(this.storageRoot, tenantId, targetProfileVersion)
    await mkdir(destinationRoot, { recursive: true })
    let copied = 0
    let refreshed = 0
    let unavailable = 0
    const availableSessionIds = []
    for (const { profileVersion, sessionId } of sessions) {
      const sourceRoot = profileStorageRoot(this.storageRoot, tenantId, profileVersion)
      const sourceEntry = await locateSession(sourceRoot, sessionId)
      if (!sourceEntry) { unavailable++; continue }
      const { directory: source, log } = sourceEntry
      const needsHeaderRewrite = log !== undefined && log.headerCwd === undefined && log.derivedCwd !== undefined
      const project = log?.cwd === undefined ? '_no-cwd' : projectKey(log.cwd)
      const destination = join(destinationRoot, project, sessionId)
      if (profileVersion === targetProfileVersion && source === destination && !needsHeaderRewrite) {
        availableSessionIds.push(sessionId)
        continue
      }
      const existing = await lstat(destination).catch(error => {
        if (error.code === 'ENOENT') return undefined
        throw error
      })
      const sameJournal = existing?.isDirectory() && !(source === destination && needsHeaderRewrite) &&
        await sessionJournalState(source, { ignoreHeaderCwd: needsHeaderRewrite }) ===
        await sessionJournalState(destination, { ignoreHeaderCwd: needsHeaderRewrite })
      if (sameJournal) {
        availableSessionIds.push(sessionId)
        continue
      }
      const staging = `${destination}.migration-${randomUUID()}`
      try {
        await mkdir(dirname(destination), { recursive: true })
        await cp(source, staging, { recursive: true, force: false, errorOnExist: true, preserveTimestamps: true })
        if (needsHeaderRewrite) await rewriteSessionHeader(join(staging, log.logName), log.derivedCwd)
        if (existing) {
          if (beforeReplace) await beforeReplace(sessionId)
          await rm(destination, { recursive: true })
        } else if (profileVersion === targetProfileVersion && source !== destination) {
          if (beforeReplace) await beforeReplace(sessionId)
        }
        await rename(staging, destination)
        if (profileVersion === targetProfileVersion && source !== destination) {
          await rm(source, { recursive: true })
        }
        if (existing) refreshed++
        else copied++
        availableSessionIds.push(sessionId)
      } catch (error) {
        if (error.code !== 'EEXIST' && error.code !== 'ENOTEMPTY') throw error
        availableSessionIds.push(sessionId)
      } finally {
        await rm(staging, { recursive: true, force: true })
      }
    }
    await deduplicateProfileRoot(destinationRoot, this.storageRoot)
    return { copied, refreshed, unavailable, availableSessionIds }
  }
}
