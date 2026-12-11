"""Google Calendar v3 adapter using the installed-app OAuth flow."""

import httplib2
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build

from app.gmail.google import Google

PREFIX = "https://www.googleapis.com/auth/"


class CalendarGoogle(Google):
    folder = "calendar"
    read_scopes = write_scopes = tuple(
        PREFIX + scope for scope in ("calendar.calendarlist.readonly", "calendar.events.owned")
    )

    def session(self, credentials):
        http = AuthorizedHttp(credentials, http=httplib2.Http(timeout=10), refresh_status_codes=())
        return build("calendar", "v3", http=http, cache_discovery=False, static_discovery=True)

    def identify(self, credentials):
        service = self.session(credentials)
        page = service.calendarList().list(
            minAccessRole="owner", maxResults=250, fields="items(id,primary)"
        ).execute()
        return next(item["id"] for item in page.get("items", []) if item.get("primary"))

    def perform(self, owner, resource, method, *, etag=None, **params):
        account, credentials = self.credentials()
        if account != owner:
            raise PermissionError("Calendar account changed")
        with self.session(credentials) as client:
            request = getattr(getattr(client, resource)(), method)(**params)
            if etag:
                request.headers["If-Match"] = etag
            return request.execute(num_retries=0)
