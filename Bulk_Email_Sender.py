import streamlit as st
import pandas as pd
import smtplib
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import parseaddr

st.set_page_config(page_title= "Email Automation", page_icon="📧" , layout="centered")
st.title("Email Automation")
st.caption("small descriptive text")
def is_valid_email(addr):
    # If the address is in format: Name <email>, extract only inside <>
    if "<" in addr and ">" in addr:
        start = addr.find("<") + 1
        end = addr.find(">")
        email = addr[start:end].strip()
    else:
        email = addr.strip()

    # Basic validation: must contain @ and a dot after @
    if "@" in email and "." in email.split("@")[-1]:
        return True
    return False
def smtp_settings(provider: str):
    mapping = {
        "Gmail": ("smtp.gmail.com", 587),
        "Outlook / Office365 / Hotmail": ("smtp.office365.com", 587),
        "Yahoo": ("smtp.mail.yahoo.com", 587),
        "Zoho": ("smtp.zoho.com", 587),
    }
    return mapping.get(provider, ("", 587))
def smtp_settings(provider: str):
    mapping = {
        "Gmail": ("smtp.gmail.com",587),
        "Outlook /Office365 / Hotmail":("smtp.office365.com",587),
        "Yahoo":("smtp.mail.yahoo.com",587),

    }
    return mapping.get(provider,("",587))
def connect_smtp(host: str, port: int, sender: str, password: str):
    server = smtplib.SMTP(host, port, timeout=60)
    server.ehlo()
    server.starttls()
    server.login(sender, password)
    return server
def personalize(text, row):
    """Replace {ColumnName} placeholders with row values safely."""
    try:
        # Build a safe dictionary (replace NaN with empty string)
        safe_dict = {}
        for k, v in row.items():
            if pd.isna(v):
                safe_dict[str(k)] = ""
            else:
                safe_dict[str(k)] = str(v)

        # Use format_map with default handling
        class SafeDict(dict):
            def __missing__(self, key):
                return "{" + key + "}"

        return text.format_map(SafeDict(**safe_dict))
    except Exception:
        return text
st.sidebar.header("SMTP Settings")
provider = st.sidebar.selectbox(
    "Email Provider",
    ["Gmail", "Outlook / Office365 / Hotmail", "Yahoo", "Zoho", "Custom"]
)
default_host, default_port = smtp_settings(provider) if provider != "Custom" else ("", 587)

host = st.sidebar.text_input("SMTP Host", value=default_host, placeholder="e.g., smtp.gmail.com")
port = st.sidebar.number_input("SMTP Port", value=default_port, min_value=1, max_value=65535, step=1)

sender = st.sidebar.text_input("Sender Email (the account you'll send from)", placeholder="you@example.com")
password = st.sidebar.text_input(
    "App Password (or SMTP password)",
    type="password",
    help="For Gmail/Outlook/Yahoo, create an App Password in your account's security settings."
)

st.sidebar.divider()
throttle_ms = st.sidebar.slider("Delay between emails (ms)", 0, 5000, 500, help="Helps avoid provider rate limits.")
test_mode = st.sidebar.checkbox("Test mode (send to first N only)", value=True)
test_n = st.sidebar.number_input("If Test mode is ON, number of emails to send", min_value=1, value=3, step=1)
st.subheader("1) Upload CSV")
st.write("Your CSV must contain at least an **Email** column. Optional columns can be referenced in your message using `{ColumnName}` placeholders (e.g., `Hello {Name}`).")

sample = pd.DataFrame({"Email": ["alice@example.com", "bob@example.com"], "Name": ["Alice", "Bob"]})
st.download_button(
    "Download CSV template",
    sample.to_csv(index=False).encode("utf-8"),
    file_name="emails_sample.csv",
    mime="text/csv"
)

uploaded = st.file_uploader("Upload your CSV file", type=["csv"])
st.subheader("2) Compose Email")
col1, col2 = st.columns(2)
with col1:
    subject = st.text_input("Subject", placeholder="Welcome to our newsletter!")
with col2:
    to_column_name = st.text_input("CSV column name that has recipient emails", value="Email")

body = st.text_area("Message Body", height=220, placeholder="Hi {Name},\n\nThis is a test message.\n\nBest,\nYour Name")
st.markdown("> Tip: Use placeholders like `{Name}` to personalize each message based on CSV columns.")
df = None
if uploaded is not None:
    try:
        df = pd.read_csv(uploaded)
    except Exception as e:
        st.error(f"Unable to read CSV: {e}")

if df is not None:
    if to_column_name not in df.columns:
        st.error(f"Column '{to_column_name}' not found in CSV. Columns available: {list(df.columns)}")
        st.stop()

    invalid = df[~df[to_column_name].astype(str).map(is_valid_email)]
    if len(invalid) > 0:
        st.warning(f"Found {len(invalid)} invalid email(s). They will be skipped. Example: {invalid.iloc[0][to_column_name]}")
    st.write("**Preview of first 3 personalized messages:**")
    preview_rows = df.head(3).to_dict(orient="records")
    for row in preview_rows:
        st.code(personalize(body, row))
st.subheader("3) Send")
send_clicked = st.button(
    "🚀 Send Emails",
    type="primary",
    disabled=uploaded is None or not subject or not body or not sender or not password or not host
)

if send_clicked:
    if df is None:
        st.error("Please upload a CSV first.")
        st.stop()
    if not host:
        st.error("SMTP host is required.")
        st.stop()
    total = len(df)
    if test_mode:
        total = min(int(test_n), total)
        working_df = df.head(total).copy()
    else:
        working_df = df.copy()
    results = []
    progress = st.progress(0)
    status = st.empty()

    # Connect once
    try:
        server = connect_smtp(host, int(port), sender, password)
    except Exception as e:
        st.error(f"Could not connect/login to SMTP: {e}")
        st.stop()

    sent_count = 0
    for idx, row in enumerate(working_df.to_dict(orient="records"), start=1):
        to_addr = str(row.get(to_column_name, "")).strip()
        if not is_valid_email(to_addr):
            results.append({"To": to_addr, "Status": "Invalid email", "Error": ""})
            progress.progress(idx / total)
            continue

        try:
            msg = MIMEMultipart()
            msg["From"] = sender
            msg["To"] = to_addr
            msg["Subject"] = personalize(subject, row)
            msg.attach(MIMEText(personalize(body, row), "plain"))

            server.sendmail(sender, [to_addr], msg.as_string())
            results.append({"To": to_addr, "Status": "Sent", "Error": ""})
            sent_count += 1
            status.info(f"Sent to {to_addr} ({sent_count}/{total})")
            time.sleep(throttle_ms / 1000.0)  # throttle in seconds
        except Exception as e:
            results.append({"To": to_addr, "Status": "Failed", "Error": str(e)})
            status.error(f"Failed to {to_addr}: {e}")
            time.sleep(0.5)

        progress.progress(idx / total)

    try:
        server.quit()
    except Exception:
        pass
    res_df = pd.DataFrame(results)
    st.success(
        f"Done! Sent: {(res_df['Status']=='Sent').sum()} | Failed: {(res_df['Status']=='Failed').sum()} | Skipped invalid: {(res_df['Status']=='Invalid email').sum()}"
    )
    st.dataframe(res_df, use_container_width=True)
    st.download_button(
        "Download Results CSV",
        res_df.to_csv(index=False).encode("utf-8"),
        "send_results.csv",
        "text/csv"
    )
st.divider()
with st.expander("ℹ️ Notes & Limits"):
    st.markdown(
        """
        - Gmail/Outlook/Yahoo require an App Password when 2-Step Verification is ON. Create it in your account's security settings.
        - Typical limits: Gmail ~500/day, Outlook varies; send responsibly to avoid spam flags.
        - This app does not store your password or emails; data stays in memory for your session.
        - CSV must have an `Email` column (or specify the column name you use).
        - You can personalize with placeholders like `{Name}` using any CSV column.
        """
    )


