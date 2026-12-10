"""The integration hub: the eighteen data sources of the product brief.

Product names are used only to say which system a connector is for; the cards show lettermark tiles, not logos.
"""

from __future__ import annotations

from .base import Connector, ConnectorSpec

_OAUTH_MS = ("A Microsoft Entra app registration (client id and secret) with Microsoft Graph permissions",
             "An administrator's consent for the tenant", "The OAuth redirect URL of this deployment")
_OAUTH_GOOGLE = ("A Google Cloud OAuth client (client id and secret)", "The Drive/Gmail/Sheets API enabled",
                 "The OAuth redirect URL of this deployment")

SPECS: list[ConnectorSpec] = [
    # ------------------------------------------------------------------ documents
    ConnectorSpec("google_drive", "Google Drive", "documents", "Folders and files from shared drives.", "GD",
                  "#2563eb", ("Documents", "Spreadsheets", "Presentations"), "stub", "oauth", _OAUTH_GOOGLE,
                  "Drive API changes feed, with each file's sharing settings mapped to document access."),
    ConnectorSpec("onedrive", "OneDrive", "documents", "Personal and team files.", "OD", "#0ea5e9",
                  ("Documents", "Spreadsheets"), "stub", "oauth", _OAUTH_MS,
                  "Microsoft Graph delta queries per drive, with item permissions mapped to document access."),
    ConnectorSpec("sharepoint", "SharePoint", "documents", "Site libraries and policy documents.", "SP", "#0f766e",
                  ("Documents", "Policies", "Site pages"), "stub", "oauth", _OAUTH_MS,
                  "Microsoft Graph site and list delta queries; site groups mapped to departments."),
    ConnectorSpec("dropbox", "Dropbox", "documents", "Team folders.", "DB", "#1d4ed8", ("Documents",), "stub",
                  "oauth", ("A Dropbox app key and secret", "Team admin approval",
                            "The OAuth redirect URL of this deployment"),
                  "Dropbox list_folder/continue cursor per team folder."),
    # ------------------------------------------------------------------ communication
    ConnectorSpec("outlook", "Outlook", "communication", "Mail from shared mailboxes.", "OL", "#1e40af",
                  ("E-mail threads", "Attachments"), "stub", "oauth", _OAUTH_MS,
                  "Microsoft Graph mail delta per shared mailbox; mailbox membership mapped to access."),
    ConnectorSpec("gmail", "Gmail", "communication", "Mail from shared inboxes.", "GM", "#b91c1c",
                  ("E-mail threads", "Attachments"), "stub", "oauth", _OAUTH_GOOGLE,
                  "Gmail history API per delegated inbox."),
    ConnectorSpec("microsoft_teams", "Microsoft Teams", "communication", "Channel conversations and meeting notes.",
                  "MT", "#6d28d9", ("Channel messages", "Meeting notes"), "stub", "oauth", _OAUTH_MS,
                  "Microsoft Graph channel message export; team membership mapped to access."),
    ConnectorSpec("slack", "Slack", "communication", "Public channel history.", "SL", "#7e22ce",
                  ("Channel messages",), "stub", "oauth",
                  ("A Slack app with channels:history and users:read scopes", "Workspace admin approval",
                   "The OAuth redirect URL of this deployment"),
                  "Slack conversations.history with channel membership mapped to access."),
    # ------------------------------------------------------------------ business systems
    ConnectorSpec("sap", "SAP", "business_systems", "Purchase orders, suppliers and goods receipts.", "SA",
                  "#0369a1", ("Purchase orders", "Supplier master data"), "stub", "credentials",
                  ("An SAP OData service endpoint", "A technical user with read authorisation",
                   "Network access from this deployment to the SAP gateway"),
                  "OData services for purchasing documents and business partners, read-only."),
    ConnectorSpec("salesforce", "Salesforce", "business_systems", "Accounts, opportunities and renewals.", "SF",
                  "#0284c7", ("Accounts", "Opportunities"), "stub", "oauth",
                  ("A Salesforce connected app (consumer key and secret)", "API access for the integration user",
                   "The OAuth redirect URL of this deployment"),
                  "REST and Bulk API with field-level security respected through the integration user."),
    ConnectorSpec("workday", "Workday", "business_systems", "Organisation and headcount reports.", "WD", "#c2410c",
                  ("Organisation data", "Headcount reports"), "stub", "credentials",
                  ("A Workday integration system user", "A report-as-a-service endpoint",
                   "Approval from the HR data owner"),
                  "Report-as-a-service for organisation data only; no individual HR records."),
    ConnectorSpec("microsoft_dynamics", "Microsoft Dynamics", "business_systems", "Invoices and customer accounts.",
                  "MD", "#4338ca", ("Invoices", "Customer accounts"), "stub", "oauth", _OAUTH_MS,
                  "Dataverse Web API with change tracking."),
    # ------------------------------------------------------------------ data
    ConnectorSpec("microsoft_excel", "Microsoft Excel", "data", "Workbooks kept in Microsoft 365.", "XL", "#15803d",
                  ("Workbooks",), "stub", "oauth", _OAUTH_MS,
                  "Microsoft Graph workbook API. Uploading an .xlsx file in Documents already works today."),
    ConnectorSpec("google_sheets", "Google Sheets", "data", "Shared spreadsheets.", "GS", "#16a34a",
                  ("Spreadsheets",), "stub", "oauth", _OAUTH_GOOGLE, "Sheets API values.get per shared sheet."),
    ConnectorSpec("postgresql", "PostgreSQL", "data", "Tables and views from a reporting database.", "PG", "#1e3a8a",
                  ("Tables", "Views"), "stub", "credentials",
                  ("The psycopg driver installed in this environment", "Host, port, database and a read-only user",
                   "Network access to the database"),
                  "Read-only role, one query per configured view, row-level security respected."),
    ConnectorSpec("mysql", "MySQL", "data", "Tables and views from an operational database.", "MY", "#0e7490",
                  ("Tables", "Views"), "stub", "credentials",
                  ("A MySQL driver installed in this environment", "Host, port, database and a read-only user",
                   "Network access to the database"),
                  "Read-only user, one query per configured view."),
    ConnectorSpec("csv", "CSV", "data", "Import suppliers, customers, projects or people from a CSV file with "
                  "column mapping.", "CS", "#475569", ("Suppliers", "Customers", "Projects", "People"), "built_in",
                  "none", (), "Implemented: upload, map columns, import. Runs on demand."),
    ConnectorSpec("rest_api", "REST APIs", "data", "Pull JSON from an HTTP endpoint into documents or records.",
                  "RA", "#7c3aed", ("JSON records", "Documents"), "real", "none", (),
                  "Implemented: a real GET with a timeout and a size limit. Authentication headers and paging are "
                  "the next step."),
]
SPEC_BY_KEY = {spec.key: spec for spec in SPECS}


def connector_for(key: str) -> Connector:
    """The connector object for ``key`` (stubs for every system without a live implementation)."""
    return Connector(SPEC_BY_KEY[key])
