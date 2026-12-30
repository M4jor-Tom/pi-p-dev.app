import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import type { ExtensionAPI } from '@earendil-works/pi-coding-agent';

export default function probe(pi: ExtensionAPI) {
  // Capture Pi's expanded input after all context hooks, without any inference.
  pi.registerProvider('fixture', {
    baseUrl: 'http://127.0.0.1:1', api: 'fixture-probe', apiKey: 'fixture',
    models: [{ id: 'probe', name: 'probe', reasoning: false, input: ['text'],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
      contextWindow: 128000, maxTokens: 1024 }],
  });
  pi.on('context_with_system', (event, ctx) => {
    ctx.abort();
    writeFileSync(process.env.PROBE_PATH!, JSON.stringify({
      tools: pi.getAllTools().map(tool => tool.name), prompt: ctx.getSystemPrompt(),
      messages: event.messages,
    }));
  });
}

// Called separately by Node against the materialized files, without an inference.
export async function testBootstrap() {
  const root = process.env.PI_CODING_AGENT_DIR!;
  const handlers: Record<string, (event?: unknown) => Promise<any>> = {};
  const api = { on: (name: string, fn: typeof handlers[string]) => handlers[name] = fn, registerCommand() {} };
  const ponytail = await import(`${root}/extensions/ponytail/pi-extension/index.js`);
  ponytail.default(api);
  await handlers.session_start();
  const sections: Record<string, string> = {};
  await handlers.before_agent_start({ systemPromptOptions: { sections } });
  assert.match(sections.ponytail, /# Ponytail/); // not the shorter fallback
  await handlers.agent_end();
}
