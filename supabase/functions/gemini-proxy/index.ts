// Arcade Assistant - Gemini AI Proxy Edge Function
// Proxies AI requests to Google's Gemini API via Vertex AI (credit-covered) or AI Studio (fallback)
// Supports function calling (tools) for LoRa and other agents
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { authenticateRequest, isRateLimited, unauthorizedResponse, rateLimitResponse } from "../_shared/auth.ts";
import { importPKCS8, SignJWT } from "npm:jose@5";

// --- Vertex AI Service Account Auth ---
// Cache token to avoid re-signing JWT on every request
let _cachedToken: { token: string; expiry: number } | null = null;

async function getVertexAccessToken(saJson: string): Promise<string> {
    // Return cached token if still valid (with 60s buffer)
    if (_cachedToken && Date.now() < _cachedToken.expiry - 60_000) {
        return _cachedToken.token;
    }

    const sa = JSON.parse(saJson);
    const now = Math.floor(Date.now() / 1000);
    const tokenUri = sa.token_uri || "https://oauth2.googleapis.com/token";

    const jwt = await new SignJWT({
        scope: "https://www.googleapis.com/auth/cloud-platform",
    })
        .setProtectedHeader({ alg: "RS256", typ: "JWT" })
        .setIssuer(sa.client_email)
        .setAudience(tokenUri)
        .setIssuedAt(now)
        .setExpirationTime(now + 3600)
        .sign(await importPKCS8(sa.private_key, "RS256"));

    const resp = await fetch(tokenUri, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
            grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer",
            assertion: jwt,
        }),
    });

    if (!resp.ok) {
        const errText = await resp.text();
        console.error(`[Gemini Proxy] Token exchange failed (${resp.status}):`, errText);
        throw new Error(`Token exchange failed (${resp.status})`);
    }

    const data = await resp.json();
    _cachedToken = {
        token: data.access_token,
        expiry: Date.now() + (data.expires_in || 3600) * 1000,
    };
    console.log(`[Gemini Proxy] Vertex AI token acquired, expires in ${data.expires_in}s`);
    return _cachedToken.token;
}

// CORS headers — restricted to known Arcade Assistant origins
const corsHeaders = {
    'Access-Control-Allow-Origin': '*',  // TODO: restrict to cabinet origins once fleet DNS is established
    'Access-Control-Allow-Headers': 'authorization, x-client-info, apikey, content-type, x-scope, x-device-id',
};

interface ClaudeTool {
    name: string;
    description?: string;
    input_schema?: {
        type: string;
        properties?: Record<string, unknown>;
        required?: string[];
    };
}

interface GeminiRequest {
    messages: Array<{
        role: string;
        content: string | Array<{
            type: string;
            text?: string;
            id?: string;  // tool_use id
            tool_use_id?: string;
            name?: string;
            input?: unknown;
            content?: string | unknown;  // tool_result content
        }>
    }>;
    max_tokens?: number;
    temperature?: number;
    model?: string;
    system?: string;
    tools?: ClaudeTool[];
    enable_search?: boolean;  // Enables Google Search grounding for web-aware queries
    grounding?: boolean;      // W: drive hybrid route sends this instead of enable_search
    response_mime_type?: string; // Force output format: "application/json" or "text/plain"
    use_data_store?: boolean; // Route through Agent Builder data store for credit-covered grounded generation
}

interface GeminiContent {
    role: string;
    parts: Array<{ text?: string; functionCall?: { name: string; args: Record<string, unknown> }; functionResponse?: { name: string; response: { content: unknown } } }>;
}

interface GeminiFunctionDeclaration {
    name: string;
    description?: string;
    parameters?: {
        type: string;
        properties?: Record<string, unknown>;
        required?: string[];
    };
}

/**
 * Convert Claude tool format to Gemini functionDeclarations
 */
function convertToolsToGemini(claudeTools: ClaudeTool[]): GeminiFunctionDeclaration[] {
    return claudeTools.map(tool => ({
        name: tool.name,
        description: tool.description || `Execute ${tool.name}`,
        parameters: tool.input_schema ? {
            type: tool.input_schema.type || 'object',
            properties: tool.input_schema.properties || {},
            required: tool.input_schema.required || []
        } : { type: 'object', properties: {} }
    }));
}

Deno.serve(async (req) => {
    // Handle CORS preflight
    if (req.method === 'OPTIONS') {
        return new Response('ok', { headers: corsHeaders });
    }

    // --- AUTH GATE: Verify caller identity ---
    const auth = await authenticateRequest(req);
    if (!auth.authenticated) {
        console.warn(`[Gemini Proxy] AUTH REJECTED: ${auth.error}`);
        return unauthorizedResponse(corsHeaders, auth.error || undefined);
    }

    // --- RATE LIMIT: 100 req/min per caller ---
    const callerId = auth.deviceId || auth.userId || 'unknown';
    if (isRateLimited(callerId)) {
        console.warn(`[Gemini Proxy] RATE LIMITED: ${callerId}`);
        return rateLimitResponse(corsHeaders);
    }

    console.log(`[Gemini Proxy] Authenticated caller: device=${auth.deviceId}, user=${auth.userId}`);

    try {
        // Vertex AI (credit-covered) if service account exists, else AI Studio API key fallback
        const GCP_SA_JSON = Deno.env.get("GCP_SERVICE_ACCOUNT_JSON");
        const GOOGLE_API_KEY = Deno.env.get("GOOGLE_API_KEY");
        const AGENT_BUILDER_SA_JSON = Deno.env.get("AGENT_BUILDER_SA_JSON"); // ponytail: separate SA for data store queries, merge with GCP_SA if roles consolidated
        const USE_VERTEX = !!GCP_SA_JSON;

        if (!GCP_SA_JSON && (!GOOGLE_API_KEY || GOOGLE_API_KEY === 'placeholder-boot-only')) {
            return new Response(
                JSON.stringify({
                    error: "Neither GCP_SERVICE_ACCOUNT_JSON nor GOOGLE_API_KEY configured",
                    code: "NOT_CONFIGURED"
                }),
                {
                    status: 501,
                    headers: { ...corsHeaders, 'Content-Type': 'application/json' }
                }
            );
        }

        // Parse request body
        let body: GeminiRequest;
        try {
            body = await req.json() as GeminiRequest;
        } catch (parseErr) {
            console.error(`[Gemini Proxy] Failed to parse request body:`, parseErr);
            return new Response(
                JSON.stringify({ error: "Invalid JSON in request body", detail: String(parseErr) }),
                { status: 400, headers: { ...corsHeaders, 'Content-Type': 'application/json' } }
            );
        }

        // Validate required fields
        if (!body?.messages || !Array.isArray(body.messages) || body.messages.length === 0) {
            return new Response(
                JSON.stringify({
                    error: "Missing required field: messages (array)"
                }),
                {
                    status: 400,
                    headers: { ...corsHeaders, 'Content-Type': 'application/json' }
                }
            );
        }

        // Convert messages to Gemini format
        // Gemini uses "user" and "model" roles, with content as parts array
        const contents: GeminiContent[] = [];
        let systemInstruction: string | undefined;

        // Track tool_use blocks to map tool_use_id -> function name
        // This is critical: Gemini's functionResponse needs the actual function name,
        // but Claude's tool_result only provides tool_use_id
        const toolUseIdToName: Record<string, string> = {};

        for (const msg of body.messages) {
            if (msg.role === 'system') {
                // Gemini handles system prompts via systemInstruction
                if (typeof msg.content === 'string') {
                    systemInstruction = msg.content;
                }
            } else if (msg.role === 'tool') {
                // Tool result - convert to Gemini functionResponse format
                // Claude sends: { role: 'user', content: [{ type: 'tool_result', tool_use_id, content }] }
                // We need to handle this in the next message parsing
                continue;
            } else {
                const parts: GeminiContent['parts'] = [];

                // Handle both string content and Claude's content array format
                if (typeof msg.content === 'string') {
                    // Simple string message
                    parts.push({ text: msg.content });
                } else if (Array.isArray(msg.content)) {
                    // Claude's content blocks format
                    for (const block of msg.content) {
                        if (block.type === 'text' && block.text) {
                            parts.push({ text: block.text });
                        } else if (block.type === 'tool_use') {
                            // Claude tool_use block - convert to Gemini functionCall
                            // Also track the mapping from id -> name for tool_result resolution
                            const funcName = block.name || '';
                            const toolId = block.id || '';
                            if (toolId && funcName) {
                                toolUseIdToName[toolId] = funcName;
                            }
                            parts.push({
                                functionCall: {
                                    name: funcName,
                                    args: (block.input as Record<string, unknown>) || {}
                                }
                            });
                        } else if (block.type === 'tool_result') {
                            // Claude tool_result - convert to Gemini functionResponse
                            // CRITICAL FIX: Use the tracked function name, not tool_use_id
                            const toolId = block.tool_use_id || '';
                            const funcName = toolUseIdToName[toolId] || block.name || toolId || 'unknown';

                            // Parse content - it may be stringified JSON
                            let responseContent = block.content || block.text || '';
                            if (typeof responseContent === 'string') {
                                try {
                                    responseContent = JSON.parse(responseContent);
                                } catch {
                                    // Keep as string if not valid JSON
                                }
                            }

                            parts.push({
                                functionResponse: {
                                    name: funcName,
                                    response: { content: responseContent }
                                }
                            });
                        }
                    }
                }

                if (parts.length > 0) {
                    // Skip messages with empty or meaningless parts (causes 400 Bad Request)
                    // A part is meaningful if it has: text with content, or a function call/response
                    const hasMeaningfulContent = parts.some(p =>
                        (p.text && p.text.trim().length > 0) ||
                        p.functionCall ||
                        p.functionResponse
                    );

                    if (!hasMeaningfulContent) {
                        continue;  // Skip this message entirely
                    }

                    // Gemini requires function responses to be from 'user' role (confusingly)
                    // but functionCall parts should be from 'model' role
                    const hasFunctionResponse = parts.some(p => p.functionResponse);
                    const hasFunctionCall = parts.some(p => p.functionCall);

                    let role: string;
                    if (hasFunctionCall) {
                        role = 'model';  // Assistant made the function call
                    } else if (hasFunctionResponse) {
                        role = 'user';   // User provides function results (Gemini's convention)
                    } else {
                        role = msg.role === 'assistant' ? 'model' : 'user';
                    }

                    contents.push({ role, parts });
                }
            }
        }

        // Use system from body if provided (takes precedence)
        if (body.system) {
            systemInstruction = body.system;
        }

        // Prepare Gemini API request
        // Use consistent model name (not -exp which may be deprecated)
        const model = body.model || "gemini-2.5-flash";
        const geminiRequest: Record<string, unknown> = {
            contents,
            generationConfig: {
                maxOutputTokens: body.max_tokens || 1024,
                temperature: body.temperature ?? 0.7,
                ...(body.response_mime_type ? { responseMimeType: body.response_mime_type } : {}),
            }
        };

        // Add system instruction if provided
        if (systemInstruction) {
            geminiRequest.systemInstruction = {
                parts: [{ text: systemInstruction }]
            };
        }

        // Add function declarations if tools are provided
        if (body.tools && Array.isArray(body.tools) && body.tools.length > 0) {
            const functionDeclarations = convertToolsToGemini(body.tools);
            geminiRequest.tools = [{
                functionDeclarations
            }];
            // Enable automatic function calling mode
            geminiRequest.toolConfig = {
                functionCallingConfig: {
                    mode: "AUTO"
                }
            };
            console.log(`[Gemini Proxy] Added ${functionDeclarations.length} function declarations`);
        }

        // Add Google Search grounding if requested by the caller
        // This enables Gemini to natively search the web for real-time information
        // Used by Dewey for modern games and topics not in the local retro library
        if (body.enable_search || body.grounding) {
            const existingTools = (geminiRequest.tools as unknown[]) || [];
            existingTools.push({ google_search: {} });
            geminiRequest.tools = existingTools;
            console.log(`[Gemini Proxy] Google Search grounding ENABLED`);
        }

        console.log(`[Gemini Proxy] Forwarding request with ${contents.length} messages to ${model}`);

        // --- AGENT BUILDER ROUTE: Grounded generation via Discovery Engine (credit-covered) ---
        // When use_data_store is true, route through the Agent Builder answer endpoint.
        // This grounds responses in the aa-knowledge data store and charges hit the
        // vertex-genai-offer-2025 credit pool ($1,000 credit).
        if (body.use_data_store && AGENT_BUILDER_SA_JSON) {
            console.log(`[Gemini Proxy] Using AGENT BUILDER (data store grounded, credit-covered)`);
            const abToken = await getVertexAccessToken(AGENT_BUILDER_SA_JSON);
            const lastUserMsg = contents.filter(c => c.role === 'user').pop();
            const queryText = lastUserMsg?.parts?.find((p: { text?: string }) => p.text)?.text || '';

            const abBody = {
                query: { text: queryText },
                answerGenerationSpec: {
                    ...(systemInstruction ? { promptSpec: { preamble: systemInstruction } } : {}),
                },
            };

            const abUrl = `https://discoveryengine.googleapis.com/v1/projects/gandg-arcade-reborn/locations/global/collections/default_collection/engines/aa-search/servingConfigs/default_search:answer`;
            const abResp = await fetch(abUrl, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${abToken}`,
                    'Content-Type': 'application/json',
                    'x-goog-user-project': 'gandg-arcade-reborn',
                },
                body: JSON.stringify(abBody),
            });

            if (!abResp.ok) {
                const errText = await abResp.text();
                console.error(`[Gemini Proxy] Agent Builder error (${abResp.status}):`, errText);
                // Fallback to normal Gemini path on Agent Builder failure
                console.log(`[Gemini Proxy] Falling back to standard Gemini path`);
            } else {
                const abData = await abResp.json();
                const answerText = abData.answer?.answerText || '';
                const references = abData.answer?.references || [];

                console.log(`[Gemini Proxy] Agent Builder success — ${references.length} references, answer length: ${answerText.length}`);

                return new Response(
                    JSON.stringify({
                        id: `agentbuilder-${Date.now()}`,
                        type: 'message',
                        role: 'assistant',
                        provider: 'agent-builder',
                        model: 'discovery-engine',
                        content: [{ type: 'text', text: answerText }],
                        stop_reason: 'end_turn',
                        stop_sequence: null,
                        usage: { input_tokens: 0, output_tokens: 0 },
                        grounding_metadata: {
                            data_store_references: references,
                            grounded: true,
                        },
                    }),
                    { status: 200, headers: { ...corsHeaders, 'Content-Type': 'application/json' } }
                );
            }
        }

        // Call Gemini API — Vertex AI (credit-covered) or AI Studio (API key fallback)
        let geminiUrl: string;
        let fetchHeaders: Record<string, string>;

        if (USE_VERTEX) {
            let sa: Record<string, string>;
            try {
                sa = JSON.parse(GCP_SA_JSON!);
            } catch (saErr) {
                console.error(`[Gemini Proxy] Failed to parse GCP_SERVICE_ACCOUNT_JSON:`, saErr);
                return new Response(
                    JSON.stringify({ error: "Invalid GCP service account JSON", detail: String(saErr) }),
                    { status: 500, headers: { ...corsHeaders, 'Content-Type': 'application/json' } }
                );
            }
            const projectId = sa.project_id;
            const location = "us-central1";
            const accessToken = await getVertexAccessToken(GCP_SA_JSON!);
            geminiUrl = `https://${location}-aiplatform.googleapis.com/v1/projects/${projectId}/locations/${location}/publishers/google/models/${model}:generateContent`;
            fetchHeaders = {
                "Authorization": `Bearer ${accessToken}`,
                "Content-Type": "application/json",
            };
            console.log(`[Gemini Proxy] Using VERTEX AI (credit-covered) → ${location}`);
        } else {
            geminiUrl = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${GOOGLE_API_KEY}`;
            fetchHeaders = {
                "Content-Type": "application/json",
            };
            console.log(`[Gemini Proxy] Using AI Studio (API key fallback)`);
        }

        const geminiResponse = await fetch(geminiUrl, {
            method: "POST",
            headers: fetchHeaders,
            body: JSON.stringify(geminiRequest)
        });

        if (!geminiResponse.ok) {
            const errorText = await geminiResponse.text();
            console.error(`[Gemini Proxy] API error (${geminiResponse.status}):`, errorText);

            return new Response(
                JSON.stringify({
                    error: `Gemini API error: ${geminiResponse.status}`,
                    detail: errorText
                }),
                {
                    status: geminiResponse.status,
                    headers: { ...corsHeaders, 'Content-Type': 'application/json' }
                }
            );
        }

        const geminiData = await geminiResponse.json();

        // Extract content from Gemini response
        const candidate = geminiData.candidates?.[0];
        const responseParts = candidate?.content?.parts || [];
        const finishReason = candidate?.finishReason || 'STOP';

        // Convert Gemini response to Claude-compatible format
        // This allows the Gateway's executeToolCallingLoop to work unchanged
        const claudeContent: Array<{ type: string; text?: string; id?: string; name?: string; input?: unknown }> = [];
        let hasToolUse = false;

        for (const part of responseParts) {
            if (part.text) {
                claudeContent.push({ type: 'text', text: part.text });
            } else if (part.functionCall) {
                hasToolUse = true;
                claudeContent.push({
                    type: 'tool_use',
                    id: `toolu_${Date.now()}_${Math.random().toString(36).slice(2)}`,
                    name: part.functionCall.name,
                    input: part.functionCall.args || {}
                });
            }
        }

        // If no content, add empty text
        if (claudeContent.length === 0) {
            claudeContent.push({ type: 'text', text: '' });
        }

        // Determine stop_reason in Claude format
        let stopReason = 'end_turn';
        if (hasToolUse) {
            stopReason = 'tool_use';
        } else if (finishReason === 'MAX_TOKENS') {
            stopReason = 'max_tokens';
        } else if (finishReason === 'SAFETY') {
            stopReason = 'stop_sequence';
        }

        // WHY(DEWEY-HYBRID): When Google Search grounding is used, the response
        // includes groundingMetadata with search citations. Pass these through
        // so the frontend or caller can attribute sources.
        const groundingMetadata = candidate?.groundingMetadata || null;

        // Build Claude-compatible response
        const unifiedResponse: Record<string, unknown> = {
            id: `gemini-${Date.now()}`,
            type: 'message',
            role: 'assistant',
            provider: 'gemini',
            model: model,
            content: claudeContent,
            stop_reason: stopReason,
            stop_sequence: null,
            usage: {
                input_tokens: geminiData.usageMetadata?.promptTokenCount || 0,
                output_tokens: geminiData.usageMetadata?.candidatesTokenCount || 0,
            }
        };

        // Include grounding metadata when search was used
        if (groundingMetadata) {
            unifiedResponse.grounding_metadata = {
                search_queries: groundingMetadata.webSearchQueries || [],
                grounding_chunks: groundingMetadata.groundingChunks || [],
                search_entry_point: groundingMetadata.searchEntryPoint?.renderedContent || null,
            };
        }

        console.log(`[Gemini Proxy] Success - ${unifiedResponse.usage.input_tokens} + ${unifiedResponse.usage.output_tokens} tokens, stop_reason: ${stopReason}`);

        return new Response(
            JSON.stringify(unifiedResponse),
            {
                status: 200,
                headers: { ...corsHeaders, 'Content-Type': 'application/json' }
            }
        );

    } catch (error) {
        console.error("[Gemini Proxy] Error:", error);

        return new Response(
            JSON.stringify({
                error: error instanceof Error ? error.message : "Internal server error"
            }),
            {
                status: 500,
                headers: { ...corsHeaders, 'Content-Type': 'application/json' }
            }
        );
    }
});
