const PHONE = '(434) 278-6393';
const SITE = 'https://arcadeassistant.com';

function baseHtml(content) {
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>G&amp;G Arcade</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f4f4f4; font-family: Arial, Helvetica, sans-serif;">
  <table align="center" width="100%" style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border-collapse: collapse; box-shadow: 0 2px 8px rgba(0,0,0,0.05);">
    <!-- Dark Header -->
    <tr>
      <td style="background-color: #1a1a2e; padding: 24px; text-align: center;">
        <h1 style="color: #f5c518; margin: 0; font-size: 26px; font-weight: bold; letter-spacing: 1px;">G&amp;G ARCADE</h1>
      </td>
    </tr>
    <!-- White Body Content -->
    <tr>
      <td style="padding: 32px 24px; color: #333333; font-size: 16px; line-height: 1.6;">
        ${content}
      </td>
    </tr>
    <!-- Footer with PHONE and SITE in the body -->
    <tr>
      <td style="padding: 20px 24px; background-color: #f9f9f9; font-size: 14px; color: #555555; text-align: center; border-top: 1px solid #eeeeee;">
        Questions? Call us at <strong>${PHONE}</strong> or visit <a href="${SITE}" style="color: #1a1a2e; text-decoration: none;">${SITE}</a>
      </td>
    </tr>
    <!-- Gray footer row with SITE link -->
    <tr>
      <td style="background-color: #e8e8e8; padding: 12px; text-align: center; font-size: 12px; color: #666666;">
        <a href="${SITE}" style="color: #666666; text-decoration: none;">${SITE}</a>
      </td>
    </tr>
  </table>
</body>
</html>`;
}

function buildDemoFollowupEmail({ name, customMessage = '' }) {
  const firstName = name?.split(' ')[0] || 'there';

  const subject = `It was great meeting you, ${firstName}!`;

  const inner = `
    <p>Hi ${firstName},</p>
    <p>Thank you so much for stopping by and checking out a demo with us. It was a pleasure chatting with you about your arcade ideas!</p>
    ${customMessage ? `<p>${customMessage}</p>` : ''}
    <p>We'd love to help turn your vision into a real custom cabinet.</p>
    <p style="text-align: center; margin: 28px 0;">
      <a href="${SITE}" style="background-color: #f5c518; color: #1a1a2e; padding: 12px 28px; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">Visit ArcadeAssistant.com</a>
    </p>
    <p>Looking forward to hearing from you,<br>The G&amp;G Arcade Team</p>
  `;

  const html = baseHtml(inner);

  const text = `Hi ${firstName},

Thank you so much for stopping by and checking out a demo with us. It was a pleasure chatting with you about your arcade ideas!

${customMessage}

We'd love to help turn your vision into a real custom cabinet.

Visit us: ${SITE}

Looking forward to hearing from you,
The G&G Arcade Team

Phone: ${PHONE}
${SITE}`;

  return { subject, html, text };
}

function buildPricingEmail({ name, customMessage = '' }) {
  const firstName = name?.split(' ')[0] || 'there';

  const subject = `G&G Arcade Pricing Options, ${firstName}`;

  const inner = `
    <p>Hi ${firstName},</p>
    <p>Here are our current cabinet pricing options:</p>

    <table style="width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 15px;">
      <tr style="background-color: #f5f5f5;">
        <th style="padding: 10px; border: 1px solid #dddddd; text-align: left;">Model</th>
        <th style="padding: 10px; border: 1px solid #dddddd; text-align: right;">Price</th>
      </tr>
      <tr>
        <td style="padding: 10px; border: 1px solid #dddddd;">Single Player</td>
        <td style="padding: 10px; border: 1px solid #dddddd; text-align: right;">$2,500</td>
      </tr>
      <tr>
        <td style="padding: 10px; border: 1px solid #dddddd;">2-Player</td>
        <td style="padding: 10px; border: 1px solid #dddddd; text-align: right;">$3,200</td>
      </tr>
      <tr>
        <td style="padding: 10px; border: 1px solid #dddddd;">Cocktail</td>
        <td style="padding: 10px; border: 1px solid #dddddd; text-align: right;">$3,800</td>
      </tr>
      <tr>
        <td style="padding: 10px; border: 1px solid #dddddd;">Full Custom+AI</td>
        <td style="padding: 10px; border: 1px solid #dddddd; text-align: right;">$4,500+</td>
      </tr>
    </table>

    <p>Typical build time: <strong>4-6 weeks</strong>.</p>
    ${customMessage ? `<p>${customMessage}</p>` : ''}
    <p>Let us know if you'd like a custom quote or have any questions.</p>
    <p>Best regards,<br>The G&amp;G Arcade Team</p>
  `;

  const html = baseHtml(inner);

  const text = `Hi ${firstName},

Here are our current cabinet pricing options:

Single Player: $2,500
2-Player: $3,200
Cocktail: $3,800
Full Custom+AI: $4,500+

Typical build time: 4-6 weeks.

${customMessage}

Let us know if you'd like a custom quote or have any questions.

Best regards,
The G&G Arcade Team

Phone: ${PHONE}
${SITE}`;

  return { subject, html, text };
}

function buildGeneralEmail({ name, customMessage = '' }) {
  const firstName = name?.split(' ')[0] || 'there';

  const subject = `Hello from G&G Arcade, ${firstName}`;

  const inner = `
    <p>Hi ${firstName},</p>
    ${customMessage ? `<p>${customMessage}</p>` : '<p>We wanted to reach out with a quick note.</p>'}
    <p>Feel free to reply to this email or give us a call anytime.</p>
    <p>Best regards,<br>The G&amp;G Arcade Team</p>
  `;

  const html = baseHtml(inner);

  const text = `Hi ${firstName},

${customMessage || 'We wanted to reach out with a quick note.'}

Feel free to reply to this email or give us a call anytime.

Best regards,
The G&G Arcade Team

Phone: ${PHONE}
${SITE}`;

  return { subject, html, text };
}

export function buildEmail(template, params = {}) {
  if (template === 'demo_followup') {
    return buildDemoFollowupEmail(params);
  }
  if (template === 'pricing') {
    return buildPricingEmail(params);
  }
  if (template === 'general') {
    return buildGeneralEmail(params);
  }

  throw new Error(`Unknown email template: ${template}`);
}

export { buildDemoFollowupEmail, buildPricingEmail, buildGeneralEmail };
