# Retention Policy Update (synthetic, intentionally conflicting)

This document is written to demonstrate conflict detection.

## Support ticket retention

Support tickets are retained for 180 days after closure. This replaces the
earlier 365-day rule for support tickets only.

## Document retention

Customer documents are retained for 365 days after upload.

## Audit retention

Audit events are retained for 730 days.

## Backups

Backups are kept for 14 days. This replaces the earlier 35-day backup window.

## Note for the demonstration

A correct answer should notice that the support FAQ and security policy describe
a 365-day ticket rule while this update says 180 days for tickets. The agent
research workflow should report the conflict instead of choosing silently.
