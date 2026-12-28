// Optional fresh inference. See README.md for the pinned local dependencies.
import { execFileSync } from 'node:child_process'
import { copyFile, lstat, mkdir, mkdtemp, readFile } from 'node:fs/promises'
import path from 'node:path'
import { createInterface } from 'node:readline/promises'
import { SparkACEHarness } from '../.runtime/harness/packages/core/src/index.js'

const root = path.resolve(import.meta.dirname, '..')
const build = path.join(root, 'build')
const tickets = path.join(root, 'data', 'tickets.csv')
const text = await readFile(path.join(import.meta.dirname, 'task-prompt.txt'), 'utf8')
await mkdir(build, { recursive: true })
const workspace = await mkdtemp(path.join(build, 'run-'))
await copyFile(tickets, path.join(workspace, 'tickets.csv'))
console.log('Run directory', path.relative(root, workspace))

const engine = await SparkACEHarness.open({
  dataDir: path.join(root, '.runtime', 'state'),
  resourcesDir: path.join(root, '.runtime', 'harness', 'resources'),
})
const terminal = createInterface({ input: process.stdin, output: process.stdout })
try {
  await engine.updateSettings({
    workspace,
    toolMode: 'confirm',
    disabledSkills: [],
    model: {
      source: 'custom',
      baseUrl: 'http://127.0.0.1:8080/v1',
      modelId: 'spark-x2.6-1.7b',
      contextWindow: 32768,
      outputTokenLimit: 8192,
      sampling: { temperature: 0.6, topP: 0.95, topK: 20, presencePenalty: 1.5 },
    },
  })
  const { id } = await engine.createConversation({ workspace })
  let finished = false
  for await (const event of engine.send({ conversationId: id, text })) {
    if (event.type === 'interaction.requested') {
      const request = event.interaction
      if (request.kind === 'permission') {
        console.log(request.title, request.details)
        const answer = await terminal.question('Allow this operation? [y/N] ')
        engine.respond(request.id, answer.trim().toLowerCase() === 'y' ? 'allow' : 'deny')
      } else {
        // Skip optional questions to keep the original task prompt fixed.
        engine.respond(request.id, null)
      }
    }
    if (event.type === 'run.finished') {
      if (event.error) throw new Error(event.error)
      finished = true
    }
  }
  if (!finished) throw new Error('Harness stopped before run.finished')
} finally {
  terminal.close()
  await engine.close()
}

const csv = path.join(workspace, 'triage.csv')
const xlsx = path.join(workspace, 'triage.xlsx')
for (const file of [csv, xlsx]) {
  const info = await lstat(file)
  if (!info.isFile() || !info.size) throw new Error('Expected a non-empty file at ' + file)
}
execFileSync('python3', [
  path.join(import.meta.dirname, 'verify_v2.py'), tickets, csv, xlsx,
  path.join(workspace, 'v2'),
], { stdio: 'inherit' })
