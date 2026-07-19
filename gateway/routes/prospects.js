import express from 'express';
import { sendEmail, isSmtpConfigured } from '../services/emailService.js';
import { buildEmail } from '../services/emailTemplates.js';

const router = express.Router();

const SUPABASE_URL = process.env.SUPABASE_URL;
const SERVICE_KEY = process.env.SUPABASE_SERVICE_ROLE_KEY || process.env.SUPABASE_SERVICE_KEY;

function getHeaders(prefer = 'return=representation') {
  const h = {
    'apikey': SERVICE_KEY,
    'Authorization': `Bearer ${SERVICE_KEY}`,
    'Content-Type': 'application/json'
  };
  if (prefer) h['Prefer'] = prefer;
  return h;
}

function getSelectHeaders() {
  return {
    'apikey': SERVICE_KEY,
    'Authorization': `Bearer ${SERVICE_KEY}`
  };
}

// POST /send-email MUST be before any /:id routes
router.post('/send-email', async (req, res) => {
  try {
    const { to, name, template = 'demo_followup', custom_message } = req.body || {};
    if (!to) {
      return res.status(400).json({ error: 'to is required' });
    }
    if (!isSmtpConfigured()) {
      return res.status(501).json({ error: 'SMTP not configured. Add SMTP_USER and SMTP_PASS to .env' });
    }

    const { subject, html, text } = buildEmail(template, { name, customMessage: custom_message });
    const messageId = await sendEmail({ to, toName: name, subject, html, text });

    res.json({ success: true, messageId, to, template });
  } catch (err) {
    console.error('[Prospects] /send-email error:', err);
    res.status(500).json({ error: 'send_failed', message: err.message });
  }
});

// 1. POST / - Save a new prospect
router.post('/', async (req, res) => {
  try {
    const { name, email, phone, notes, cabinet_interest, budget_range, source } = req.body || {};
    if (!name || !email) {
      return res.status(400).json({ error: 'name and email are required' });
    }

    const prospect = {
      name: name.trim(),
      email: email.trim().toLowerCase(),
      phone: phone || null,
      notes: notes || null,
      cabinet_interest: cabinet_interest || null,
      budget_range: budget_range || null,
      source: source || 'field_demo'
    };

    const resp = await fetch(`${SUPABASE_URL}/rest/v1/prospects`, {
      method: 'POST',
      headers: getHeaders('return=representation'),
      body: JSON.stringify(prospect)
    });

    if (!resp.ok) {
      const errText = await resp.text();
      console.error('[Prospects] Save failed:', errText);
      return res.status(500).json({ error: 'failed_to_save_prospect', detail: errText });
    }

    const [created] = await resp.json();
    console.log(`[Prospects] Saved: ${name} <${email}>`);
    res.status(201).json(created);
  } catch (err) {
    console.error('[Prospects] POST / error:', err);
    res.status(500).json({ error: 'internal_error', message: err.message });
  }
});

// 2. GET / - List prospects
router.get('/', async (req, res) => {
  try {
    const url = `${SUPABASE_URL}/rest/v1/prospects?select=*&order=created_at.desc&limit=100`;
    const resp = await fetch(url, {
      headers: getSelectHeaders()
    });

    if (!resp.ok) {
      const errText = await resp.text();
      return res.status(502).json({ error: 'failed_to_fetch_prospects', detail: errText });
    }

    const data = await resp.json();
    res.json(data);
  } catch (err) {
    console.error('[Prospects] GET / error:', err);
    res.status(500).json({ error: 'internal_error', message: err.message });
  }
});

// 3. PATCH /:id - Update a prospect
router.patch('/:id', async (req, res) => {
  try {
    const { id } = req.params;
    if (!id) {
      return res.status(400).json({ error: 'id is required' });
    }

    const resp = await fetch(`${SUPABASE_URL}/rest/v1/prospects?id=eq.${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: getHeaders('return=representation'),
      body: JSON.stringify(req.body || {})
    });

    if (!resp.ok) {
      const errText = await resp.text();
      return res.status(resp.status).json({ error: 'update_failed', detail: errText });
    }

    const [updated] = await resp.json();
    res.json(updated || {});
  } catch (err) {
    console.error('[Prospects] PATCH /:id error:', err);
    res.status(500).json({ error: 'internal_error', message: err.message });
  }
});

// 4. POST /:id/email - Send email to prospect by ID
router.post('/:id/email', async (req, res) => {
  try {
    const { id } = req.params;
    const { template = 'demo_followup', custom_message } = req.body || {};

    if (!isSmtpConfigured()) {
      return res.status(501).json({ error: 'SMTP not configured. Add SMTP_USER and SMTP_PASS to .env' });
    }

    // Fetch prospect
    const getUrl = `${SUPABASE_URL}/rest/v1/prospects?id=eq.${encodeURIComponent(id)}&select=*`;
    const pResp = await fetch(getUrl, {
      headers: getSelectHeaders()
    });

    if (!pResp.ok) {
      return res.status(502).json({ error: 'failed_to_fetch_prospect' });
    }

    const prospects = await pResp.json();
    const prospect = prospects[0];
    if (!prospect) {
      return res.status(404).json({ error: 'prospect_not_found' });
    }

    const { subject, html, text } = buildEmail(template, {
      name: prospect.name,
      customMessage: custom_message
    });

    const messageId = await sendEmail({
      to: prospect.email,
      toName: prospect.name,
      subject,
      html,
      text
    });

    // Log to prospect_emails
    const logPayload = {
      prospect_id: id,
      email_type: template,
      subject,
      message_id: messageId,
      sent_at: new Date().toISOString(),
      status: 'sent'
    };

    await fetch(`${SUPABASE_URL}/rest/v1/prospect_emails`, {
      method: 'POST',
      headers: getHeaders('return=minimal'),
      body: JSON.stringify(logPayload)
    });

    // If new, update status to contacted
    if (prospect.status === 'new') {
      await fetch(`${SUPABASE_URL}/rest/v1/prospects?id=eq.${encodeURIComponent(id)}`, {
        method: 'PATCH',
        headers: {
          'apikey': SERVICE_KEY,
          'Authorization': `Bearer ${SERVICE_KEY}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ status: 'contacted' })
      });
    }

    res.json({
      success: true,
      messageId,
      to: prospect.email,
      template
    });
  } catch (err) {
    console.error('[Prospects] /:id/email error:', err);
    res.status(500).json({ error: 'email_send_failed', message: err.message });
  }
});

export default router;
