"""Reusable branded email templates for Jhaak (SCRUM-43)."""

from html import escape

from app.services.email_service import send_email


THEMES = {
    "success": ("#DCFCE7", "#166534"),
    "danger": ("#FEE2E2", "#991B1B"),
    "warning": ("#FEF3C7", "#92400E"),
    "info": ("#EEF2FF", "#4338CA"),
}


def send_branded_email(
    recipient_email,
    subject,
    title,
    message,
    status,
    details,
    tone="info",
):
    """Build a branded HTML email with a plain-text alternative."""

    details = list(details)
    badge_bg, badge_color = THEMES.get(tone, THEMES["info"])

    rows = "".join(
        f"""
        <tr>
          <td style="padding:14px 0;border-bottom:1px solid #e5e7eb;
                     color:#64748b;font-size:14px;">
            {escape(str(label))}
          </td>
          <td style="padding:14px 0;border-bottom:1px solid #e5e7eb;
                     text-align:right;font-weight:600;color:#0f172a;
                     font-size:14px;">
            {escape(str(value))}
          </td>
        </tr>
        """
        for label, value in details
    )

    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <body style="margin:0;padding:24px 12px;background:#f1f5f9;
                 font-family:Arial,sans-serif;color:#0f172a;">

      <table role="presentation" width="100%" cellspacing="0"
             cellpadding="0">
        <tr>
          <td align="center">

            <table role="presentation" width="100%" cellspacing="0"
                   cellpadding="0"
                   style="max-width:600px;background:#ffffff;
                          border-radius:16px;overflow:hidden;
                          border:1px solid #e2e8f0;">

              <tr>
                <td style="padding:30px;background:#4f46e5;
                           color:#ffffff;">
                  <div style="font-size:28px;font-weight:700;">Jhaak</div>
                  <div style="font-size:14px;margin-top:6px;
                              color:#e0e7ff;">
                    Buy together. Pay less.
                  </div>
                </td>
              </tr>

              <tr>
                <td style="padding:30px;">

                  <span style="display:inline-block;
                               background:{badge_bg};
                               color:{badge_color};
                               padding:8px 14px;border-radius:20px;
                               font-size:12px;font-weight:700;">
                    {escape(str(status))}
                  </span>

                  <h1 style="font-size:26px;margin:22px 0 12px;">
                    {escape(str(title))}
                  </h1>

                  <p style="font-size:15px;line-height:1.7;
                            color:#475569;">
                    {escape(str(message))}
                  </p>

                  <table width="100%" cellspacing="0" cellpadding="0"
                         style="margin-top:20px;
                                border-top:1px solid #e5e7eb;">
                    {rows}
                  </table>

                  <p style="margin-top:26px;font-size:14px;
                            color:#475569;">
                    Thank you for shopping with Jhaak.
                  </p>

                </td>
              </tr>

              <tr>
                <td style="padding:22px;background:#f8fafc;
                           text-align:center;color:#64748b;
                           font-size:12px;line-height:1.6;">
                  This is an automated notification from Jhaak.<br>
                  Jhaak &middot; Group Buying Platform
                </td>
              </tr>

            </table>

          </td>
        </tr>
      </table>

    </body>
    </html>
    """

    plain_text = "\n".join(
        [
            title,
            status,
            "",
            message,
            "",
            *[f"{label}: {value}" for label, value in details],
            "",
            "Thank you for shopping with Jhaak.",
        ]
    )

    return send_email(
        recipient_email,
        subject,
        plain_text,
        html_content,
    )