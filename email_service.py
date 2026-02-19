import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email_config import EMAIL_SETTINGS


def send_email(receiver_email, subject, body):
    try:
        print("Connecting to Gmail SMTP...")

        server = smtplib.SMTP(
            EMAIL_SETTINGS['smtp_server'],
            EMAIL_SETTINGS['smtp_port']
        )

        server.starttls()

        print("Logging in...")
        server.login(
            EMAIL_SETTINGS['sender_email'],
            EMAIL_SETTINGS['email_password']
        )

        print("Login successful!")

        msg = MIMEMultipart()
        msg['From'] = EMAIL_SETTINGS['sender_email']
        msg['To'] = receiver_email
        msg['Subject'] = subject

        msg.attach(MIMEText(body, 'plain'))

        server.send_message(msg)
        server.quit()

        print("Email sent successfully!")

    except Exception as e:
        print("EMAIL ERROR:", str(e))
