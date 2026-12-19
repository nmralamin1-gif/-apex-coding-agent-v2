"""Static configuration checks; not a substitute for penetration testing."""
from urllib.parse import urlsplit
import ipaddress

def provider_url_findings(url):
    findings=[]
    try: parsed=urlsplit(url or '')
    except ValueError: return [{'severity':'high','code':'invalid_url'}]
    if parsed.scheme!='https': findings.append({'severity':'high','code':'https_required','message':'Provider URL should use HTTPS.'})
    if not parsed.hostname: findings.append({'severity':'high','code':'missing_hostname'})
    if parsed.username or parsed.password: findings.append({'severity':'high','code':'embedded_credentials'})
    host=(parsed.hostname or '').lower().rstrip('.')
    if host in {'localhost','localhost.localdomain'} or host.endswith('.localhost') or host.endswith('.local'):
        findings.append({'severity':'high','code':'local_hostname'})
    try:
        ip=ipaddress.ip_address(host)
        if not ip.is_global: findings.append({'severity':'critical','code':'non_public_ip'})
    except ValueError: pass
    return findings


def audit_settings(settings):
    findings=[]
    if not settings.api_token:
        findings.append({'severity':'high','code':'api_token_missing','message':'Set APEX_API_TOKEN before exposing API routes.'})
    elif len(settings.api_token)<32:
        findings.append({'severity':'medium','code':'api_token_short','message':'Use a randomly generated token of at least 32 characters.'})
    if settings.host not in {'127.0.0.1','localhost','::1'}:
        findings.append({'severity':'high','code':'non_loopback_bind','message':'API is bound beyond loopback; network exposure needs a separate threat review.'})
    if settings.api_base_url:
        findings.extend(provider_url_findings(settings.api_base_url))
    return findings
