import os
import json
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests

connection_settings = None


def get_access_token():
    global connection_settings
    
    if connection_settings:
        expires_at = connection_settings.get('settings', {}).get('expires_at')
        if expires_at:
            from datetime import datetime
            if datetime.fromisoformat(expires_at.replace('Z', '+00:00')) > datetime.now().astimezone():
                return connection_settings['settings'].get('access_token')
    
    hostname = os.environ.get('REPLIT_CONNECTORS_HOSTNAME')
    repl_identity = os.environ.get('REPL_IDENTITY')
    web_repl_renewal = os.environ.get('WEB_REPL_RENEWAL')
    
    if repl_identity:
        x_replit_token = f'repl {repl_identity}'
    elif web_repl_renewal:
        x_replit_token = f'depl {web_repl_renewal}'
    else:
        raise ValueError('X_REPLIT_TOKEN not found for repl/depl')
    
    response = requests.get(
        f'https://{hostname}/api/v2/connection?include_secrets=true&connector_names=google-mail',
        headers={
            'Accept': 'application/json',
            'X_REPLIT_TOKEN': x_replit_token
        }
    )
    
    data = response.json()
    connection_settings = data.get('items', [{}])[0] if data.get('items') else None
    
    if not connection_settings:
        raise ValueError('Gmail not connected')
    
    access_token = connection_settings.get('settings', {}).get('access_token')
    if not access_token:
        oauth = connection_settings.get('settings', {}).get('oauth', {})
        access_token = oauth.get('credentials', {}).get('access_token')
    
    if not access_token:
        raise ValueError('Gmail access token not found')
    
    return access_token


def send_email(to_email, subject, body_html, body_text=None):
    try:
        access_token = get_access_token()
        
        message = MIMEMultipart('alternative')
        message['to'] = to_email
        message['subject'] = subject
        
        if body_text:
            part1 = MIMEText(body_text, 'plain')
            message.attach(part1)
        
        part2 = MIMEText(body_html, 'html')
        message.attach(part2)
        
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        
        response = requests.post(
            'https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
            headers={
                'Authorization': f'Bearer {access_token}',
                'Content-Type': 'application/json'
            },
            json={'raw': raw}
        )
        
        if response.status_code == 200:
            return True, response.json()
        else:
            return False, response.text
            
    except Exception as e:
        return False, str(e)


def send_query_link_email(to_email, client_name, query_url, item_count):
    subject = f"Action Required: Transaction Clarification for {client_name}"
    
    body_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: 'Inter', Arial, sans-serif; line-height: 1.6; color: #1e293b; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #4f46e5; color: white; padding: 30px; text-align: center; border-radius: 12px 12px 0 0; }}
            .content {{ background: #ffffff; padding: 30px; border: 1px solid #e2e8f0; border-top: none; border-radius: 0 0 12px 12px; }}
            .button {{ display: inline-block; background: #4f46e5; color: white; padding: 14px 28px; text-decoration: none; border-radius: 8px; font-weight: 600; margin: 20px 0; }}
            .footer {{ text-align: center; color: #64748b; font-size: 12px; margin-top: 20px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1 style="margin: 0;">AutoLedger AI</h1>
            </div>
            <div class="content">
                <p>Hello,</p>
                <p>Your accountant has requested your help to clarify <strong>{item_count} transaction(s)</strong> for <strong>{client_name}</strong>.</p>
                <p>Please click the button below to review and provide additional context for these transactions:</p>
                <p style="text-align: center;">
                    <a href="{query_url}" class="button">Review Transactions</a>
                </p>
                <p style="color: #64748b; font-size: 14px;">This link will expire in 7 days. If you have any questions, please contact your accountant.</p>
            </div>
            <div class="footer">
                <p>&copy; 2026 AutoLedger AI - Internal Accounting Systems</p>
            </div>
        </div>
    </body>
    </html>
    """
    
    body_text = f"""
AutoLedger AI - Transaction Clarification Request

Hello,

Your accountant has requested your help to clarify {item_count} transaction(s) for {client_name}.

Please visit the following link to review and provide additional context:
{query_url}

This link will expire in 7 days.

If you have any questions, please contact your accountant.

---
AutoLedger AI - Internal Accounting Systems
    """
    
    return send_email(to_email, subject, body_html, body_text)
