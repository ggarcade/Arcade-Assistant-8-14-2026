import nodemailer from 'nodemailer';

let _transport = null;

function getTransport() {
  if (_transport) {
    return _transport;
  }

  const host = process.env.SMTP_HOST || 'smtp.hostinger.com';
  const port = Number(process.env.SMTP_PORT || 465);
  const secure = process.env.SMTP_SECURE !== 'false';

  _transport = nodemailer.createTransport({
    host,
    port,
    secure,
    auth: {
      user: process.env.SMTP_USER || '',
      pass: process.env.SMTP_PASS || '',
    },
  });

  return _transport;
}

export function isSmtpConfigured() {
  const user = process.env.SMTP_USER;
  const pass = process.env.SMTP_PASS;
  return !!(user && pass);
}

export async function verifySmtp() {
  if (!isSmtpConfigured()) {
    throw new Error('SMTP not configured. Add SMTP_USER and SMTP_PASS to .env');
  }

  try {
    const transport = getTransport();
    await transport.verify();
    return true;
  } catch (err) {
    return false;
  }
}

export async function sendEmail({ to, toName, subject, html, text }) {
  if (!isSmtpConfigured()) {
    throw new Error('SMTP not configured. Add SMTP_USER and SMTP_PASS to .env');
  }

  const transport = getTransport();
  const from = process.env.EMAIL_FROM || 'G&G Arcade <greg@arcadeassistant.com>';

  const toField = toName ? `${toName} <${to}>` : to;

  const info = await transport.sendMail({
    from,
    to: toField,
    subject,
    html,
    text,
  });

  const messageId = info.messageId;
  console.log(`[Email] Sent "${subject}" to ${to} [${messageId}]`);

  return messageId;
}
