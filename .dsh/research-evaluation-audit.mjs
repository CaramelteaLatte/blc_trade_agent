import { appendFileSync } from 'node:fs';

export const name = 'research-evaluation-audit';
export function apply(ctx) {
  const destination = process.env.EXPERIMENT_AUDIT_LOG;
  const arm = process.env.EXPERIMENT_ARM;
  const allowed = ['mcp__research_eval__query'];
  let requests = 0;
  const write = value => appendFileSync(destination, JSON.stringify(value) + '\n', {mode: 0o600});
  write({type: 'ready', arm});
  ctx.on('llm/stream', (options, next) => {
    const names = (options.tools ?? []).map(t => t.name).sort();
    const request = ++requests;
    if (names.length !== allowed.length || names.some(n => !allowed.includes(n)) || request > 10) {
      write({type: 'blocked_request', request, tools: names});
      throw new Error(request > 10 ? 'EXPERIMENT_LLM_BUDGET_EXCEEDED' : 'EXPERIMENT_TOOL_ISOLATION_FAILED');
    }
    write({type: 'request', request, tools: names, provider: options.provider, model: options.model,
      reasoning: options.reasoningEffort, maxTokens: options.maxTokens});
    return (async function* () {
      for await (const chunk of next()) {
        if (chunk.type === 'usage') write({type: 'usage', request, usage: chunk.usage});
        yield chunk;
      }
    })();
  }, {global: true});
}
