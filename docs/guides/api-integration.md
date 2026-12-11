# API integration

The frontend uses `src/lib/api/client.ts` as the only data layer.
It sends bearer tokens and the selected workspace id.
It retries one time after a 401 using the refresh token.
All responses are unwrapped from the backend envelope.
```
