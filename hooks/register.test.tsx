import { expect, test } from 'claude-code/testing'

const setup = async ($: any, on: any, root: string | null) => {
  const sent: any[] = []
  const tools: string[] = []
  on('tool.register', (_: unknown, e: any) => {
    tools.push(e.name ?? e.tool?.name ?? 'tool')
    return { value: { tool: 'mcp__paper-trail__save_document' } }
  })
  on('process.hookEnv', () => ({ value: { CLAUDE_PLUGIN_DATA: '/data', CLAUDE_PROJECT_DIR: '/case' } }))
  on('process.run', (_: unknown, e: any) => {
    const request = JSON.parse(e.stdin ?? e.init?.stdin)
    sent.push(request)
    const answer =
      request.op === 'root' ? { root, folders: root ? ['work'] : [] }
      : request.op === 'stash' ? { found: request.items.map((item: any, i: number) => ({ source: item.path ?? `item-${i}`, what: 'x', name: 'n' })) }
      : request.title === 'bad' ? { error: 'no good' } : { status: 'saved' }
    return { value: { exitCode: 0, stdout: JSON.stringify(answer), stderr: '' } }
  })
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  const got: any[] = []
  on('prompt.submit', (_: unknown, e: any) => {
    got.push(e)
    return { text: e.text, context: e.context }
  })
  await $.session.start({ cwd: '/case', surface: 'terminal', isInteractive: true })
  return { sent, tools, got }
}
const say = ($: any, text: string) =>
  $.prompt.submit({ text, wait: false, origin: { kind: 'composer' } })

test('pastes and dropped files are held and noted', async ($, on) => {
  const { sent, tools, got } = await setup($, on, '/case')
  expect(tools.length).toBe(1)
  const letter = 'Dear Robin, '.repeat(12)
  await say($, `look <pasted_content id="ab">\n${letter}\n</pasted_content id="ab">`)
  expect(sent.at(-1).items[0].text).toBe(letter)
  expect(got.at(-1).context.at(-1).includes('item-0')).toBe(true)
  await say($, "/Users/a/My\\ Letter\\ 1.pdf what is this")
  expect(JSON.stringify(sent.at(-1).items)).toBe('[{"path":"/Users/a/My Letter 1.pdf"}]')
  await say($, "'/Users/a/Other one.PDF'")
  expect(JSON.stringify(sent.at(-1).items)).toBe('[{"path":"/Users/a/Other one.PDF"}]')
  const before = sent.length
  await say($, 'just chatting :3')
  expect(sent.length).toBe(before)
})

test('nothing happens outside a case folder', async ($, on) => {
  const { sent, tools } = await setup($, on, null)
  await say($, '/Users/a/x.pdf')
  expect(tools.length).toBe(0)
  expect(sent.length).toBe(1)
})

test('save passes the answer or the reason back', async ($, on) => {
  await setup($, on, '/case')
  const call = (title: string) =>
    $.tool.call({ tool: 'mcp__paper-trail__save_document', source: 'item-0', folder: 'work', title, about: 'a' } as never) as any
  expect(JSON.stringify(await call('ok')).includes('saved')).toBe(true)
  expect(JSON.stringify(await call('bad')).includes('no good')).toBe(true)
})
