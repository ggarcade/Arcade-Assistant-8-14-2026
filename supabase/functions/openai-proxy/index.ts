// Arcade Assistant — OpenAI AI Proxy Edge Function (v10)
// JWT now enabled. Input/output normalized to Claude-compatible.
// Whisper transcription and streaming are NOT supported in this version.
// Those are separate concerns tracked for a future transcription-specific function.

import 'jsr:@supabase/functions-js/edge-runtime.d.ts';
import {
  corsHeaders,
  jsonResponse,
  errorResponse,
  validateAndResolveRequest,
  writeAIUsage,
} from '../_shared/panel_config.ts';

interface OpenAIMessage {
  role: 'system' | 'user' | 'assistant' | 'tool';
  content: string | null;
  tool_calls?: Array<{ id: string; type: 'function'; function: { name: string; arguments: string } }>;
  tool_call_id?: string;
  name?: string;
}

Deno.serve(async (req) => {
  if (req.method === 'OPTIONS') {
    return new Response('ok', { headers: corsHeaders });
  }

  const t0 = Date.now();

  try {
    const OPENAI_API_KEY = Deno.env.get('OPENAI_API_KEY');
    if (!OPENAI_API_KEY || OPENAI_API_KEY === 'placeholder-boot-only') {
      return errorResponse(
        'OpenAI API key not configured in Supabase secrets',
        501,
        'NOT_CONFIGURED',
      );
    }

    const resolved = await validateAndResolveRequest(req, 'openai');
    if (!resolved.ok) return resolved.response;
    const { body, config } = resolved;

    const openaiMessages: OpenAIMessage[] = [];

    const systemText = body.system ||
      body.messages.find((m) => m.role === 'system' && typeof m.content === 'string')?.content as string | undefined;
    if (systemText) openaiMessages.push({ role: 'system', content: systemText });

    const toolUseIdToName: Record<string, string> = {};
    for (const msg of body.messages) {
      if (msg.role === 'system') continue;
      if (typeof msg.content === 'string') {
        openaiMessages.push({
          role: msg.role === 'assistant' ? 'assistant' : 'user',
          content: msg.content,
        });
      } else if (Array.isArray(msg.content)) {
        const textParts: string[] = [];
        const toolCalls: Array<{ id: string; type: 'function'; function: { name: string; arguments: string } }> = [];
        const toolResults: Array<{ tool_call_id: string; content: string }> = [];
        for (const block of msg.content as Array<Record<string, unknown>>) {
          if (block.type === 'text' && block.text) textParts.push(block.text as string);
          else if (block.type === 'tool_use') {
            const id = (block.id as string) || '';
            const name = (block.name as string) || '';
            if (id && name) toolUseIdToName[id] = name;
            toolCalls.push({
              id,
              type: 'function',
              function: { name, arguments: JSON.stringify(block.input || {}) },
            });
          } else if (block.type === 'tool_result') {
            const id = (block.tool_use_id as string) || '';
            const content = typeof block.content === 'string'
              ? block.content
              : JSON.stringify(block.content);
            toolResults.push({ tool_call_id: id, content });
          }
        }

        if (msg.role === 'assistant') {
          openaiMessages.push({
            role: 'assistant',
            content: textParts.length > 0 ? textParts.join('\n') : null,
            ...(toolCalls.length > 0 ? { tool_calls: toolCalls } : {}),
          });
        } else {
          for (const tr of toolResults) {
            openaiMessages.push({
              role: 'tool',
              tool_call_id: tr.tool_call_id,
              content: tr.content,
            });
          }
          if (textParts.length > 0) {
            openaiMessages.push({ role: 'user', content: textParts.join('\n') });
          }
        }
      }
    }

    const openaiTools = body.tools
      ? (body.tools as Array<Record<string, unknown>>).map((t) => ({
          type: 'function' as const,
          function: {
            name: t.name as string,
            description: (t.description as string) || `Execute ${t.name}`,
            parameters: t.input_schema || { type: 'object', properties: {} },
          },
        }))
      : undefined;

    const effectiveModel = config.model;
    const effectiveMaxTokens = body.max_tokens ?? config.max_tokens ?? 1024;
    const effectiveTemperature = body.temperature ?? config.temperature ?? 0.7;

    const openaiRequest: Record<string, unknown> = {
      model: effectiveModel,
      messages: openaiMessages,
      max_tokens: effectiveMaxTokens,
      temperature: effectiveTemperature,
    };
    if (openaiTools && openaiTools.length > 0) openaiRequest.tools = openaiTools;

    console.log(
      `[openai-proxy] panel=${body.panel} cabinet=${body.cabinet_id} model=${effectiveModel} messages=${openaiMessages.length}`,
    );

    const upstream = await fetch('https://api.openai.com/v1/chat/completions', {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${OPENAI_API_KEY}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(openaiRequest),
    });

    if (!upstream.ok) {
      const errorText = await upstream.text();
      console.error(`[openai-proxy] upstream ${upstream.status}:`, errorText);
      return errorResponse(
        `OpenAI API error: ${upstream.status}`,
        upstream.status,
        undefined,
        errorText,
      );
    }

    const upstreamData = await upstream.json();
    const choice = upstreamData.choices?.[0];
    const message = choice?.message;
    const finishReason = choice?.finish_reason || 'stop';

    const claudeContent: Array<Record<string, unknown>> = [];
    if (message?.content) claudeContent.push({ type: 'text', text: message.content });
    if (message?.tool_calls) {
      for (const tc of message.tool_calls) {
        let parsedInput: unknown = {};
        try {
          parsedInput = JSON.parse(tc.function?.arguments || '{}');
        } catch {
          parsedInput = { _raw: tc.function?.arguments };
        }
        claudeContent.push({
          type: 'tool_use',
          id: tc.id,
          name: tc.function?.name,
          input: parsedInput,
        });
      }
    }
    if (claudeContent.length === 0) claudeContent.push({ type: 'text', text: '' });

    const stopReason = finishReason === 'tool_calls'
      ? 'tool_use'
      : finishReason === 'length'
      ? 'max_tokens'
      : finishReason === 'content_filter'
      ? 'stop_sequence'
      : 'end_turn';

    const tokensIn = upstreamData.usage?.prompt_tokens || 0;
    const tokensOut = upstreamData.usage?.completion_tokens || 0;
    const latencyMs = Date.now() - t0;

    await writeAIUsage({
      cabinet_id: body.cabinet_id,
      panel: body.panel,
      provider: 'openai',
      model: effectiveModel,
      tokens_in: tokensIn,
      tokens_out: tokensOut,
      latency_ms: latencyMs,
    });

    return jsonResponse({
      id: `openai-${Date.now()}`,
      type: 'message',
      role: 'assistant',
      provider: 'openai',
      model: effectiveModel,
      content: claudeContent,
      stop_reason: stopReason,
      stop_sequence: null,
      usage: { input_tokens: tokensIn, output_tokens: tokensOut },
    });
  } catch (err) {
    console.error('[openai-proxy] error:', err);
    return errorResponse(err instanceof Error ? err.message : 'Internal server error', 500);
  }
});
