#!/usr/bin/env python3
"""
LeadGenius → Salesforce Import
================================
Exports leads from a LeadGenius CSV and imports them into Salesforce,
creating custom LG_ fields and deploying FLS permissions automatically.

Usage:
    python3 scripts/lg_to_sf.py --csv leads.csv --campaign "My Campaign"
    python3 scripts/lg_to_sf.py --csv leads.csv --campaign "Q1 Leads" --clear

Requirements:
    pip3 install requests python-dotenv

Environment:
    Create a .env file with your Salesforce credentials (see .env.example)
"""
import requests, os, csv, time, base64, zipfile, io, argparse, sys
import xml.etree.ElementTree as ET
from dotenv import load_dotenv

load_dotenv()

# ============= CONFIG =============
parser = argparse.ArgumentParser(description='LeadGenius → Salesforce Import')
parser.add_argument('--csv', required=True, help='Path to LeadGenius CSV export')
parser.add_argument('--campaign', default='LeadGenius Import', help='Lead Source / campaign name')
parser.add_argument('--clear', action='store_true', help='Delete ALL existing leads first')
args = parser.parse_args()

if not os.path.exists(args.csv):
    print(f"❌ File not found: {args.csv}")
    sys.exit(1)

# ============= AUTH =============
def authenticate():
    """Authenticate to Salesforce via OAuth2 Password Grant."""
    required = ['SALESFORCE_CONSUMER_KEY', 'SALESFORCE_CONSUMER_SECRET',
                'SALESFORCE_USERNAME', 'SALESFORCE_PASSWORD', 'SALESFORCE_SECURITY_TOKEN']
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        print(f"❌ Missing .env variables: {', '.join(missing)}")
        print("   See .env.example for the required format.")
        sys.exit(1)

    data = {
        'grant_type': 'password',
        'client_id': os.getenv('SALESFORCE_CONSUMER_KEY'),
        'client_secret': os.getenv('SALESFORCE_CONSUMER_SECRET'),
        'username': os.getenv('SALESFORCE_USERNAME'),
        'password': os.getenv('SALESFORCE_PASSWORD') + os.getenv('SALESFORCE_SECURITY_TOKEN'),
    }
    r = requests.post('https://login.salesforce.com/services/oauth2/token', data=data)
    result = r.json()
    if 'access_token' not in result:
        print(f"❌ Auth failed: {result.get('error_description', result)}")
        sys.exit(1)
    return result['access_token'], result['instance_url']

print("=" * 60)
print("  LeadGenius → Salesforce Import")
print("=" * 60)

token, url = authenticate()
h = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
API = f'{url}/services/data/v62.0'
TOOLING = f'{url}/services/data/v62.0/tooling'
META = f'{url}/services/Soap/m/62.0'
print(f"✅ Connected to {url}\n")

# ============= HELPERS =============
def s(val, mx=255):
    """Clean string value for Salesforce."""
    if not val or str(val).strip() in ('N/A', '(empty)', 'None', ''):
        return None
    return str(val).strip()[:mx] or None

def sl(val, mx=32000):
    """Clean long text value for Salesforce."""
    if not val or str(val).strip() in ('N/A', '(empty)', 'None', ''):
        return None
    return str(val).strip()[:mx] or None

def n(val):
    """Clean numeric value for Salesforce."""
    if not val or str(val).strip() in ('N/A', '(empty)', 'None', ''):
        return None
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None

def extract_deploy_id(text):
    """Extract the 18-char deploy ID from a SOAP response."""
    for elem in ET.fromstring(text).iter():
        if 'id' in elem.tag.lower() and elem.text and len(elem.text) == 18:
            return elem.text
    return None

def poll_deploy(deploy_id):
    """Poll until deploy completes. Returns True on success."""
    for att in range(20):
        time.sleep(3)
        soap = f'''<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
               xmlns:met="http://soap.sforce.com/2006/04/metadata">
    <soap:Header><met:SessionHeader>
        <met:sessionId>{token}</met:sessionId>
    </met:SessionHeader></soap:Header>
    <soap:Body><met:checkDeployStatus>
        <met:asyncProcessId>{deploy_id}</met:asyncProcessId>
        <met:includeDetails>true</met:includeDetails>
    </met:checkDeployStatus></soap:Body>
</soap:Envelope>'''
        r = requests.post(META, data=soap.encode(),
            headers={'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': 'checkDeployStatus'})
        done = ok = False
        for elem in ET.fromstring(r.text).iter():
            tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag == 'done' and elem.text == 'true':
                done = True
            if tag == 'success' and elem.text == 'true':
                ok = True
        if done:
            return ok
        print(f"  ⏳ Deploy pending (attempt {att + 1})...")
    return False

# ============= FIELD DEFINITIONS =============
FIELDS = [
    # AI Scores
    {"FullName": "Lead.LG_AI_Score__c", "Metadata": {
        "label": "LG AI Score", "type": "Number", "precision": 5, "scale": 0}},
    {"FullName": "Lead.LG_Lead_Score__c", "Metadata": {
        "label": "LG Lead Score", "type": "Number", "precision": 5, "scale": 0}},
    # AI Text Analysis
    {"FullName": "Lead.LG_Qualification__c", "Metadata": {
        "label": "LG Qualification", "type": "Text", "length": 255}},
    {"FullName": "Lead.LG_Justification__c", "Metadata": {
        "label": "LG Justification", "type": "LongTextArea", "length": 32000, "visibleLines": 5}},
    {"FullName": "Lead.LG_Next_Action__c", "Metadata": {
        "label": "LG Next Action", "type": "LongTextArea", "length": 32000, "visibleLines": 3}},
    {"FullName": "Lead.LG_Cold_Email__c", "Metadata": {
        "label": "LG Cold Email", "type": "LongTextArea", "length": 32000, "visibleLines": 5}},
    {"FullName": "Lead.LG_LinkedIn_Connect__c", "Metadata": {
        "label": "LG LinkedIn Connect", "type": "LongTextArea", "length": 32000, "visibleLines": 3}},
    {"FullName": "Lead.LG_Decision_Role__c", "Metadata": {
        "label": "LG Decision Maker Role", "type": "Text", "length": 255}},
    {"FullName": "Lead.LG_Likely_Engage__c", "Metadata": {
        "label": "LG Likely to Engage", "type": "Text", "length": 10}},
    # LinkedIn / Enrichment
    {"FullName": "Lead.LG_LinkedIn_URL__c", "Metadata": {
        "label": "LG LinkedIn URL", "type": "Url"}},
    {"FullName": "Lead.LG_Company_LinkedIn__c", "Metadata": {
        "label": "LG Company LinkedIn", "type": "Url"}},
    {"FullName": "Lead.LG_Seniority__c", "Metadata": {
        "label": "LG Seniority", "type": "Text", "length": 100}},
    {"FullName": "Lead.LG_Departments__c", "Metadata": {
        "label": "LG Departments", "type": "Text", "length": 255}},
    {"FullName": "Lead.LG_Engagement_Rate__c", "Metadata": {
        "label": "LG Engagement Rate", "type": "Number", "precision": 10, "scale": 1}},
    {"FullName": "Lead.LG_Total_Engagements__c", "Metadata": {
        "label": "LG Total Engagements", "type": "Number", "precision": 10, "scale": 0}},
    # Tracking
    {"FullName": "Lead.LG_Lead_ID__c", "Metadata": {
        "label": "LG Lead ID", "type": "Text", "length": 255,
        "unique": True, "externalId": True}},
    {"FullName": "Lead.LG_Enrichment_Source__c", "Metadata": {
        "label": "LG Enrichment Source", "type": "Text", "length": 255}},
]

LG_FIELD_NAMES = [fd['FullName'].split('.')[1] for fd in FIELDS]

# ============= STEP 1: OPTIONAL CLEAR =============
if args.clear:
    print("STEP 1: CLEARING EXISTING LEADS")
    total = 0
    while True:
        r = requests.get(f'{API}/query',
            params={'q': 'SELECT Id FROM Lead LIMIT 200'}, headers=h)
        recs = r.json().get('records', [])
        if not recs:
            break
        ids = ','.join([x['Id'] for x in recs])
        requests.delete(f'{API}/composite/sobjects?ids={ids}&allOrNone=false', headers=h)
        total += len(recs)
        print(f"  Deleted {total} leads...")
    print(f"  ✅ Cleared {total} leads\n")
else:
    print("STEP 1: SKIP (no --clear flag)\n")

# ============= STEP 2: CREATE FIELDS =============
print("STEP 2: CREATING 17 CUSTOM FIELDS")
created = skipped = 0
for fd in FIELDS:
    fname = fd['FullName'].split('.')[1]
    r = requests.post(f'{TOOLING}/sobjects/CustomField', headers=h, json=fd)
    if r.status_code == 201:
        created += 1
        print(f"  ✅ {fname}")
    elif r.status_code == 400 and 'DUPLICATE' in r.text:
        skipped += 1
        print(f"  ⏭️  {fname} (exists)")
    else:
        print(f"  ❌ {fname}: {r.text[:100]}")
    time.sleep(0.5)
print(f"  Created: {created} | Already existed: {skipped}\n")

# ============= STEP 3: DEPLOY FLS =============
print("STEP 3: DEPLOYING FIELD-LEVEL SECURITY")
perms = ''.join([f'''
    <fieldPermissions>
        <field>Lead.{f}</field>
        <editable>true</editable>
        <readable>true</readable>
    </fieldPermissions>''' for f in LG_FIELD_NAMES])

profile_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<Profile xmlns="http://soap.sforce.com/2006/04/metadata">{perms}
</Profile>'''

package_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<Package xmlns="http://soap.sforce.com/2006/04/metadata">
    <types><members>Admin</members><name>Profile</name></types>
    <version>62.0</version>
</Package>'''

buf = io.BytesIO()
with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
    zf.writestr('package.xml', package_xml)
    zf.writestr('profiles/Admin.profile', profile_xml)
zip_data = base64.b64encode(buf.getvalue()).decode()

soap = f'''<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
               xmlns:met="http://soap.sforce.com/2006/04/metadata">
    <soap:Header><met:SessionHeader>
        <met:sessionId>{token}</met:sessionId>
    </met:SessionHeader></soap:Header>
    <soap:Body><met:deploy>
        <met:ZipFile>{zip_data}</met:ZipFile>
        <met:DeployOptions>
            <met:checkOnly>false</met:checkOnly>
            <met:ignoreWarnings>true</met:ignoreWarnings>
            <met:rollbackOnError>false</met:rollbackOnError>
            <met:singlePackage>true</met:singlePackage>
        </met:DeployOptions>
    </met:deploy></soap:Body>
</soap:Envelope>'''

r = requests.post(META, data=soap.encode(),
    headers={'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': 'deploy'})
deploy_id = extract_deploy_id(r.text)
if deploy_id:
    fls_ok = poll_deploy(deploy_id)
    print(f"  {'✅ FLS deployed successfully' if fls_ok else '❌ FLS deployment failed'}\n")
else:
    print("  ❌ Could not extract deploy ID\n")
    fls_ok = False

# ============= STEP 4: VERIFY FIELDS =============
print("STEP 4: VERIFYING FIELD VISIBILITY")
time.sleep(5)
r = requests.get(f'{API}/sobjects/Lead/describe', headers=h)
avail = [f['name'] for f in r.json()['fields']]
lg_visible = sorted([f for f in avail if f.startswith('LG_')])
print(f"  LG fields visible: {len(lg_visible)}/17")
for f in lg_visible:
    print(f"    ✅ {f}")
if len(lg_visible) == 0:
    print("  ⚠️  No LG fields visible — FLS may not have propagated yet")
    print("  ⚠️  Data will be imported without custom fields (can update later)")
print()

# ============= STEP 5: IMPORT LEADS =============
print(f"STEP 5: IMPORTING LEADS FROM {args.csv}")
with open(args.csv, 'r', encoding='utf-8-sig') as f:
    rows = list(csv.DictReader(f))
print(f"  {len(rows)} leads to import\n")

ok_count = err_count = 0
for i, row in enumerate(rows):
    # Standard fields
    lead = {
        'FirstName': s(row.get('First Name'), 40),
        'LastName': s(row.get('Last Name'), 80) or 'Unknown',
        'Title': s(row.get('Title')),
        'Email': s(row.get('Email')),
        'Phone': s(row.get('Phone Number')),
        'Company': s(row.get('Company Name')) or 'Unknown',
        'Industry': s(row.get('Industry')),
        'NumberOfEmployees': int(n(row.get('Estimated Num Employees')) or 0) or None,
        'Country': s(row.get('Country')),
        'City': s(row.get('City')),
        'LeadSource': args.campaign,
        'Status': 'Open - Not Contacted',
        # ⚠️ NO State field — French regions cause validation errors
    }

    # Custom LG_ fields (only if visible after FLS)
    lg_map = {
        'LG_AI_Score__c': n(row.get('Ai Score Value')),
        'LG_Lead_Score__c': n(row.get('Ai Lead Score Score')),
        'LG_Qualification__c': s(row.get('Ai Qualification')),
        'LG_Justification__c': sl(row.get('Ai Score Justification')),
        'LG_Next_Action__c': sl(row.get('Ai Next Action')),
        'LG_Cold_Email__c': sl(row.get('Ai Cold Email')),
        'LG_LinkedIn_Connect__c': sl(row.get('Ai Linkedin Connect')),
        'LG_Decision_Role__c': s(row.get('Ai Decision Maker Role')),
        'LG_Likely_Engage__c': s(row.get('Is Likely To Engage'), 10),
        'LG_LinkedIn_URL__c': s(row.get('Linkedin Url')),
        'LG_Company_LinkedIn__c': s(row.get('Company Linkedin Url')),
        'LG_Seniority__c': s(row.get('Seniority'), 100),
        'LG_Departments__c': s(row.get('Departments')),
        'LG_Engagement_Rate__c': n(row.get('Enrichment5 Engagement Rate')),
        'LG_Total_Engagements__c': n(row.get('Enrichment5 Total Engagements')),
        'LG_Lead_ID__c': s(row.get('Lead Id')),
        'LG_Enrichment_Source__c': s(row.get('Enrichment Source')),
    }
    for fname, val in lg_map.items():
        if val is not None and fname in avail:
            lead[fname] = val

    # Build Description from AI analysis
    parts = []
    j = sl(row.get('Ai Score Justification'))
    if j:
        parts.append(f"=== AI ANALYSIS ===\n{j}")
    na = sl(row.get('Ai Next Action'))
    if na:
        parts.append(f"=== NEXT ACTION ===\n{na}")
    ce = sl(row.get('Ai Cold Email'))
    if ce:
        parts.append(f"=== COLD EMAIL ===\n{ce}")
    ca = sl(row.get('Company Analysis Result'))
    if ca:
        parts.append(f"=== COMPANY ANALYSIS ===\n{ca}")
    vp = sl(row.get('Value Proposition'))
    if vp:
        parts.append(f"=== VALUE PROPOSITION ===\n{vp}")
    if parts:
        lead['Description'] = '\n\n'.join(parts)[:32000]

    # Remove None values
    lead = {k: v for k, v in lead.items() if v is not None}

    # Insert
    r = requests.post(f'{API}/sobjects/Lead', headers=h, json=lead)
    nm = f"{row.get('First Name', '')} {row.get('Last Name', '')}".strip()

    if r.status_code in [200, 201]:
        ok_count += 1
        if ok_count % 25 == 0 or ok_count <= 2:
            sc = row.get('Ai Score Value', '-')
            print(f"  ✅ {ok_count:3d}/{len(rows)} | {nm:30s} | Score: {sc}")
    else:
        err_count += 1
        try:
            err_data = r.json()
            msg = err_data[0]['message'][:80] if isinstance(err_data, list) else str(err_data)[:80]
        except Exception:
            msg = r.text[:80]
        if err_count <= 10:
            print(f"  ❌ {nm}: {msg}")

print(f"\n{'=' * 60}")
print(f"  ✅ Imported: {ok_count}")
print(f"  ❌ Errors:   {err_count}")
print(f"{'=' * 60}")

# ============= STEP 6: VERIFY =============
print(f"\nSTEP 6: VERIFICATION")
r = requests.get(f'{API}/query',
    params={'q': 'SELECT COUNT() FROM Lead'}, headers=h)
print(f"  Total leads in Salesforce: {r.json()['totalSize']}")

try:
    r = requests.get(f'{API}/query',
        params={'q': 'SELECT COUNT() FROM Lead WHERE LG_AI_Score__c > 0'}, headers=h)
    print(f"  Leads with AI Score: {r.json()['totalSize']}")

    r = requests.get(f'{API}/query', params={
        'q': '''SELECT FirstName, LastName, Company,
                LG_AI_Score__c, LG_Seniority__c
                FROM Lead
                WHERE LG_AI_Score__c > 0
                ORDER BY LG_AI_Score__c DESC
                LIMIT 5'''
    }, headers=h)
    print(f"\n🏆 Top 5 by AI Score:")
    for rec in r.json()['records']:
        print(f"  {rec.get('LG_AI_Score__c', 0):5.0f} | "
              f"{rec.get('FirstName', '')} {rec.get('LastName', '')} | "
              f"{rec.get('Company', '')} | "
              f"{rec.get('LG_Seniority__c', '')}")
except Exception:
    print("  (AI Score queries not available — FLS may need more time)")

print(f"\n🔗 Open Salesforce: {url}/lightning/o/Lead/list")
print(f"   Create a list view with filter: Lead Source = '{args.campaign}'")
print(f"\n✅ Done!")
